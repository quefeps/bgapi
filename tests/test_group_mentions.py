import json
import unittest

from bgapi_client.models import GroupMessage
from bgapi_client.rongcloud_listener import _to_group_message
from bgapi_client.rongcloud_transport import _publish_frame
from bgapi_client.submodules.group import GroupAPI
from bgapi_client.transport import GroupMessageResult


class FakeMentionTransport:
    def __init__(self):
        self.calls = []

    def send_text(self, group_id, text, *, ext_content=None, mentions=None, mention_all=False, mentioned_content=None, timeout=10.0):
        self.calls.append((group_id, text, ext_content, mentions, mention_all, mentioned_content, timeout))
        return GroupMessageResult(group_id=group_id, message_uid="u")

    async def async_send_text(self, group_id, text, *, ext_content=None, mentions=None, mention_all=False, mentioned_content=None, timeout=10.0):
        return self.send_text(group_id, text, ext_content=ext_content, mentions=mentions, mention_all=mention_all, mentioned_content=mentioned_content, timeout=timeout)


class GroupMentionTests(unittest.TestCase):
    def test_publish_frame_contains_mention_metadata(self):
        frame = _publish_frame(
            "42",
            "@Alice hello",
            7,
            mentions=[111, "222", 111],
            mentioned_content="You were mentioned",
        )
        self.assertIn(b'"mentionedInfo"', frame)
        self.assertIn(b'"type":2', frame)
        self.assertIn(b'"userIdList":["111","222"]', frame)
        self.assertIn(b'"mentionedContent":"You were mentioned"', frame)

    def test_publish_frame_mention_all(self):
        frame = _publish_frame("42", "hello everyone", 7, mention_all=True)
        self.assertIn(b'"mentionedInfo"', frame)
        self.assertIn(b'"type":1', frame)

    def test_mentions_and_mention_all_conflict(self):
        with self.assertRaises(ValueError):
            _publish_frame("42", "hello", 7, mentions=[111], mention_all=True)
        with self.assertRaises(ValueError):
            _publish_frame("42", "hello", 7, mentions=["not-an-id"])

    def test_group_send_passes_mentions(self):
        api = GroupAPI(object())
        transport = FakeMentionTransport()
        api.set_transport(transport)
        result = api.send_text(
            "42",
            "@Alice hello",
            mentions=[111],
            mentioned_content="ping",
        )
        self.assertEqual(result.message_uid, "u")
        self.assertEqual(transport.calls[0][3], [111])
        self.assertEqual(transport.calls[0][5], "ping")

    def test_group_send_does_not_send_mention_kwargs_by_default(self):
        api = GroupAPI(object())
        transport = FakeMentionTransport()
        api.set_transport(transport)
        api.send_text("42", "hello")
        self.assertIsNone(transport.calls[0][3])
        self.assertFalse(transport.calls[0][4])

    def test_incoming_group_message_mentions(self):
        proto = {
            "from_user_id": "7",
            "type": 3,
            "group_id": "42",
            "classname": "RC:TxtMsg",
            "content": json.dumps({
                "content": "@Alice hello",
                "mentionedInfo": {"type": 2, "userIdList": ["111", "222"]},
            }).encode(),
            "data_time": 1796489000000,
            "msg_id": "M-1",
        }
        message = _to_group_message(proto, "pgMsgP", "42", 0, "7")
        self.assertIsInstance(message, GroupMessage)
        self.assertEqual(message.mentioned_user_ids, ("111", "222"))
        self.assertFalse(message.mention_all)
        self.assertTrue(message.mentions(111))
        self.assertFalse(message.mentions(333))

    def test_incoming_group_message_mention_all(self):
        proto = {
            "from_user_id": "7",
            "type": 3,
            "group_id": "42",
            "classname": "RC:TxtMsg",
            "content": json.dumps({
                "content": "hello all",
                "mentionedInfo": {"type": 1},
            }).encode(),
            "data_time": 1796489000000,
            "msg_id": "M-2",
        }
        message = _to_group_message(proto, "pgMsgP", "42", 0, "7")
        self.assertTrue(message.mention_all)
        self.assertTrue(message.mentions(999))


if __name__ == "__main__":
    unittest.main()
