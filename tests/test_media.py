import base64
import json
import unittest

from bgapi_client.media import (
    ImageMedia,
    image_content,
    image_media_from_content,
    safe_remote_url,
    voice_content,
    voice_media_from_content,
)
from bgapi_client.models import DirectMessage, GroupMessage
from bgapi_client.rongcloud_listener import _parse_message_content, _to_direct_message, _to_group_message
from bgapi_client.rongcloud_transport import _publish_object_frame
from bgapi_client.submodules.direct import DirectAPI
from bgapi_client.submodules.group import GroupAPI
from bgapi_client.transport import DirectMessageResult, GroupMessageResult, RecallResult


class FakeMediaTransport:
    def __init__(self):
        self.calls = []

    def send_image(self, group_id, image_url, **kwargs):
        self.calls.append(("image", group_id, image_url, kwargs))
        return GroupMessageResult(group_id=group_id, message_uid="IMAGE-ACK")

    def send_voice(self, group_id, voice_url, **kwargs):
        self.calls.append(("voice", group_id, voice_url, kwargs))
        return GroupMessageResult(group_id=group_id, message_uid="VOICE-ACK")

    def recall(self, group_id, message_uid, sent_at, **kwargs):
        self.calls.append(("recall", group_id, message_uid, sent_at, kwargs))
        return RecallResult(
            target_id=group_id,
            target_message_uid=message_uid,
            command_message_uid="RECALL-ACK",
            timestamp=sent_at,
        )

    def send_direct_text(self, user_id, text, **kwargs):
        return DirectMessageResult(user_id=str(user_id), message_uid="D-TEXT")

    def send_direct_image(self, user_id, image_url, **kwargs):
        self.calls.append(("direct-image", user_id, image_url, kwargs))
        return DirectMessageResult(user_id=user_id, message_uid="D-IMAGE-ACK")

    def send_direct_voice(self, user_id, voice_url, **kwargs):
        self.calls.append(("direct-voice", user_id, voice_url, kwargs))
        return DirectMessageResult(user_id=user_id, message_uid="D-VOICE-ACK")

    def recall_direct(self, user_id, message_uid, sent_at, **kwargs):
        self.calls.append(("direct-recall", user_id, message_uid, sent_at, kwargs))
        return RecallResult(
            target_id=user_id,
            target_message_uid=message_uid,
            command_message_uid="D-RECALL-ACK",
            timestamp=sent_at,
        )


class MediaContentTests(unittest.TestCase):
    def test_image_content_normalizes_preview(self):
        raw = b"\xff\xd8\xff\xd9"
        content = image_content(
            "https://cdn.example/image.jpg",
            preview=raw,
            width=128,
            height=96,
            is_full=True,
            extra="test",
        )
        self.assertEqual(content["imageUri"], "https://cdn.example/image.jpg")
        self.assertEqual(base64.b64decode(content["content"]), raw)
        self.assertEqual(content["thumWidth"], 128)
        self.assertEqual(content["thumHeight"], 96)
        self.assertTrue(content["isFull"])
        self.assertEqual(content["extra"], "test")

    def test_thumbnail_is_a_preview_alias(self):
        content = image_content("https://cdn.example/image.jpg", thumbnail=b"preview")
        self.assertEqual(base64.b64decode(content["content"]), b"preview")
        with self.assertRaises(ValueError):
            image_content("https://cdn.example/image.jpg", preview=b"a", thumbnail=b"b")

    def test_image_content_rejects_non_http_urls(self):
        for value in ("javascript:alert(1)", "file:///tmp/a.jpg", "data:image/png;base64,AA==", ""):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    image_content(value)

    def test_thumbnail_rejects_data_urls_and_invalid_base64(self):
        with self.assertRaises(ValueError):
            image_content("https://cdn.example/x.jpg", thumbnail="data:image/png;base64,AA==")
        with self.assertRaises(ValueError):
            image_content("https://cdn.example/x.jpg", thumbnail="not base64 !!!")

    def test_image_media_preview_decode_is_bounded(self):
        encoded = base64.b64encode(b"x" * 20).decode()
        media = ImageMedia(thumbnail_base64=encoded)
        self.assertEqual(media.preview_base64, encoded)
        self.assertEqual(media.preview_bytes(max_bytes=20), b"x" * 20)
        self.assertEqual(media.thumbnail_bytes(max_bytes=20), b"x" * 20)
        with self.assertRaises(ValueError):
            media.preview_bytes(max_bytes=19)

    def test_image_media_does_not_expose_unsafe_url(self):
        media = image_media_from_content({"imageUri": "javascript:alert(1)"})
        self.assertIsNotNone(media)
        self.assertIsNone(media.url)

    def test_safe_remote_url(self):
        self.assertEqual(safe_remote_url("https://cdn.example/a.jpg"), "https://cdn.example/a.jpg")
        self.assertEqual(safe_remote_url("http://cdn.example/a.jpg"), "http://cdn.example/a.jpg")
        self.assertIsNone(safe_remote_url("file:///tmp/a.jpg"))
        self.assertIsNone(safe_remote_url("https://cdn.example/\nheader"))

    def test_voice_content(self):
        content = voice_content("https://cdn.example/a.aac", duration=3, codec="aac")
        self.assertEqual(content["remoteUrl"], "https://cdn.example/a.aac")
        self.assertEqual(content["duration"], 3)
        self.assertEqual(content["type"], "aac")
        media = voice_media_from_content(content)
        self.assertEqual(media.url, "https://cdn.example/a.aac")
        self.assertEqual(media.duration, 3)

    def test_object_frame(self):
        frame = _publish_object_frame(
            "pgMsgP",
            "42",
            "RC:ImgMsg",
            {"content": "", "imageUri": "https://cdn.example/x.jpg"},
            7,
        )
        self.assertIn(b"RC:ImgMsg", frame)
        self.assertIn(b'"imageUri":"https://cdn.example/x.jpg"', frame)
        self.assertNotIn(b"RC:TxtMsg", frame)

    def test_incoming_image_and_voice_are_parsed(self):
        image = _to_group_message(
            {
                "from_user_id": "7",
                "type": 3,
                "group_id": "42",
                "classname": "RC:ImgMsg",
                "content": json.dumps({
                    "content": base64.b64encode(b"thumb").decode(),
                    "imageUri": "https://cdn.example/image.jpg",
                    "thumWidth": 128,
                    "thumHeight": 128,
                    "isFull": False,
                }).encode(),
                "data_time": 1796489000000,
                "msg_id": "M-IMAGE",
            },
            "pgMsgP",
            "42",
            0,
            "7",
        )
        self.assertIsInstance(image, GroupMessage)
        self.assertEqual(image.image.url, "https://cdn.example/image.jpg")
        self.assertEqual(image.image.thumbnail_bytes(), b"thumb")
        self.assertEqual(image.media, image.image)

        voice = _to_group_message(
            {
                "from_user_id": "7",
                "type": 3,
                "group_id": "42",
                "classname": "RC:HQVCMsg",
                "content": json.dumps({
                    "remoteUrl": "https://cdn.example/a.aac",
                    "duration": 3,
                    "type": "aac",
                }).encode(),
                "data_time": 1796489000000,
                "msg_id": "M-VOICE",
            },
            "pgMsgP",
            "42",
            0,
            "7",
        )
        self.assertEqual(voice.voice.url, "https://cdn.example/a.aac")
        self.assertEqual(voice.voice.duration, 3)

    def test_incoming_direct_voice_is_parsed(self):
        message = _to_direct_message(
            {
                "from_user_id": "8",
                "type": 1,
                "classname": "RC:HQVCMsg",
                "content": json.dumps({
                    "remoteUrl": "https://cdn.example/a.aac",
                    "duration": 3,
                    "type": "aac",
                }).encode(),
                "data_time": 1796489000000,
                "msg_id": "D-VOICE",
            },
            "ppMsgP",
            "7",
            0,
            "7",
        )
        self.assertIsInstance(message, DirectMessage)
        self.assertEqual(message.voice.url, "https://cdn.example/a.aac")
        self.assertEqual(message.voice.duration, 3)
        self.assertIsNone(message.image)

    def test_content_parser_is_bounded_and_type_safe(self):
        self.assertEqual(_parse_message_content(b'{"content":"x"}'), {"content": "x"})
        self.assertIsNone(_parse_message_content(b"[]"))
        self.assertIsNone(_parse_message_content(b"\xff"))
        self.assertIsNone(_parse_message_content(b"{" + b" " * (1024 * 1024) + b"}"))


class MediaAPITests(unittest.TestCase):
    def test_group_media_calls(self):
        api = GroupAPI(object())
        transport = FakeMediaTransport()
        api.set_transport(transport)
        api.send_image(
            "42",
            "https://cdn.example/x.jpg",
            thumbnail=b"thumb",
            width=128,
            height=128,
        )
        api.send_voice("42", "https://cdn.example/a.aac", duration=3)
        self.assertEqual(transport.calls[0][0], "image")
        self.assertEqual(transport.calls[1][0], "voice")

    def test_direct_media_calls(self):
        transport = FakeMediaTransport()
        api = DirectAPI(type("Account", (), {"uid": 7, "group": type("Group", (), {"transport": transport})()})())
        api.send_image(123, "https://cdn.example/x.jpg")
        api.send_voice(123, "https://cdn.example/a.aac", duration=3)
        self.assertEqual(transport.calls[0][0], "direct-image")
        self.assertEqual(transport.calls[1][0], "direct-voice")

    def test_group_recall_own_message(self):
        api = GroupAPI(object())
        transport = FakeMediaTransport()
        api.set_transport(transport)
        message = GroupMessage(
            group_id="42",
            sender_id="7",
            object_name="RC:TxtMsg",
            message_uid="M-1",
            sent_at=1796489000000,
            is_self=True,
        )
        api.recall_message(message)
        self.assertEqual(transport.calls[-1][:4], ("recall", "42", "M-1", 1796489000000))

    def test_group_recall_rejects_other_members(self):
        api = GroupAPI(object())
        api.set_transport(FakeMediaTransport())
        message = GroupMessage(
            group_id="42",
            sender_id="8",
            object_name="RC:TxtMsg",
            message_uid="M-2",
            sent_at=1796489000000,
            is_self=False,
        )
        with self.assertRaises(ValueError):
            api.recall_message(message)

    def test_direct_recall_own_message(self):
        transport = FakeMediaTransport()
        api = DirectAPI(type("Account", (), {"uid": 7, "group": type("Group", (), {"transport": transport})()})())
        message = DirectMessage(
            conversation_id="8",
            sender_id="7",
            target_id="8",
            object_name="RC:TxtMsg",
            message_uid="D-1",
            sent_at=1796489000000,
            is_self=True,
        )
        api.recall_message(message)
        self.assertEqual(transport.calls[-1][:4], ("direct-recall", "8", "D-1", 1796489000000))

    def test_recall_frame_has_camel_case_contract(self):
        frame = _publish_object_frame(
            "pgMsgP",
            "42",
            "RC:RcCmd",
            {
                "messageUId": "M-1",
                "targetId": "42",
                "channelId": "",
                "sentTime": 1796489000000,
                "conversationType": 3,
                "isAdmin": False,
                "isDelete": False,
            },
            7,
        )
        self.assertIn(b"RC:RcCmd", frame)
        self.assertIn(b'"messageUId":"M-1"', frame)
        self.assertIn(b'"conversationType":3', frame)


if __name__ == "__main__":
    unittest.main()
