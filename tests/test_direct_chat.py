import asyncio
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bgapi_client.account import BmgAccount
from bgapi_client.config import Config
from bgapi_client.models import DirectMessage, UserProfile
from bgapi_client.rongcloud_listener import (
    RongCloudListener,
    _to_chat_message,
    _to_direct_message,
)
from bgapi_client.rongcloud_transport import (
    RongCloudTransport,
    _direct_publish_frame,
    _publish_frame,
)
from bgapi_client.submodules.direct import DirectAPI
from bgapi_client.transport import DirectMessageResult


def _varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _field(number: int, wire: int, payload: bytes) -> bytes:
    return _varint((number << 3) | wire) + payload


def _string(number: int, value: str) -> bytes:
    encoded = value.encode()
    return _field(number, 2, _varint(len(encoded)) + encoded)


def _int(number: int, value: int) -> bytes:
    return _field(number, 0, _varint(value))


def _utf(value: str) -> bytes:
    encoded = value.encode()
    return len(encoded).to_bytes(2, "big") + encoded


def _downstream(
    *,
    sender: str = "123456789",
    target: str = "123456789",
    text: str = "hello",
    message_uid: str = "D-DIRECT",
    sent_at: int | None = None,
    conversation_type: int = 1,
) -> bytes:
    if sent_at is None:
        sent_at = int(time.time() * 1000)
    content = json.dumps({"content": text}).encode()
    return (
        _string(1, sender)
        + _int(2, conversation_type)
        + _string(3, target)
        + _string(4, "RC:TxtMsg")
        + _field(5, 2, _varint(len(content)) + content)
        + _int(6, sent_at)
        + _int(7, 0)
        + _string(9, message_uid)
    )


def _publish(topic: str, target: str, proto: bytes, message_id: int = 1) -> bytes:
    return (
        bytes([0x33])
        + (1795460000).to_bytes(4, "big")
        + _utf(topic)
        + _utf(target)
        + message_id.to_bytes(2, "big")
        + proto
    )


class FakeWebSocket:
    def __init__(self):
        self.sent = []

    def send_binary(self, data):
        self.sent.append(bytes(data))


class DirectProtocolTests(unittest.TestCase):
    def test_direct_publish_frame_topic_and_target(self):
        frame = _direct_publish_frame("123456789", "hello", 7)
        self.assertEqual(frame[0], 0x32)
        self.assertEqual(frame[1:3], b"\x00\x06")
        self.assertEqual(frame[3:9], b"ppMsgP")
        self.assertIn(b"RC:TxtMsg", frame)
        self.assertIn(b'{"content":"hello"}', frame)

    def test_group_publish_frame_still_uses_group_topic(self):
        frame = _publish_frame("42", "hello", 7)
        self.assertEqual(frame[3:9], b"pgMsgP")

    def test_direct_downstream_parses_peer_sender_and_text(self):
        proto = {
            "from_user_id": "123456789",
            "type": 1,
            "group_id": "123456789",
            "classname": "RC:TxtMsg",
            "content": json.dumps({"content": "hi"}).encode(),
            "data_time": 1796489000000,
            "msg_id": "D-1",
        }
        message = _to_chat_message(proto, "ppMsgP", "7", 0, "7")
        self.assertIsInstance(message, DirectMessage)
        self.assertEqual(message.conversation_id, "123456789")
        self.assertEqual(message.peer_id, "123456789")
        self.assertEqual(message.sender_id, "123456789")
        self.assertEqual(message.text, "hi")
        self.assertFalse(message.is_self)

    def test_group_downstream_still_parses_as_group(self):
        proto = {
            "from_user_id": "7",
            "type": 3,
            "group_id": "42",
            "classname": "RC:TxtMsg",
            "content": json.dumps({"content": "hi"}).encode(),
            "data_time": 1796489000000,
            "msg_id": "G-1",
        }
        message = _to_chat_message(proto, "pgMsgP", "42", 0, "7")
        self.assertEqual(message.group_id, "42")


class DirectTransportValidationTests(unittest.TestCase):
    def test_direct_validation_happens_before_network(self):
        account = BmgAccount("user", "pass", Config())
        transport = RongCloudTransport(account)
        with self.assertRaises(ValueError):
            transport.send_direct_text("not-a-user", "hello")
        with self.assertRaises(ValueError):
            transport.send_direct_text("123456789", "   ")
        account.close()


class DirectListenerTests(unittest.TestCase):
    def _listener(self):
        account = BmgAccount("user", "pass", Config())
        account._uid = 7
        transport = RongCloudTransport(account)
        listener = RongCloudListener(transport, None)
        listener._start_dispatcher()
        self.addCleanup(listener.stop)
        return account, listener

    @staticmethod
    def _drain(listener):
        listener._callback_queue.join()

    def test_direct_subscription_receives_private_message(self):
        seen = []
        account, listener = self._listener()
        listener.attach_direct(seen.append, user_ids=["123456789"])
        ws = FakeWebSocket()
        listener._handle_publish(
            ws,
            _publish("ppMsgP", "123456789", _downstream()),
        )
        self._drain(listener)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].text, "hello")
        self.assertEqual(seen[0].conversation_id, "123456789")
        self.assertEqual(ws.sent, [b"\x40\x00\x01"])
        account.close()

    def test_direct_filter_and_self_filter(self):
        seen = []
        account, listener = self._listener()
        listener.attach_direct(seen.append, user_ids=["123456789"], include_self=False)
        ws = FakeWebSocket()
        listener._handle_publish(
            ws,
            _publish("ppMsgP", "999", _downstream(target="999")),
        )
        listener._handle_publish(
            ws,
            _publish("ppMsgP", "123456789", _downstream(sender="7", target="123456789")),
        )
        self._drain(listener)
        self.assertEqual(seen, [])
        account.close()

    def test_group_and_direct_share_one_listener(self):
        groups = []
        directs = []
        account, listener = self._listener()
        group_sub = listener.attach_group(groups.append, group_ids=["42"])
        direct_sub = listener.attach_direct(directs.append, user_ids=["123456789"])
        ws = FakeWebSocket()
        listener._handle_publish(ws, _publish("pgMsgP", "42", _downstream(target="42", conversation_type=3, message_uid="G-1")))
        listener._handle_publish(ws, _publish("ppMsgP", "123456789", _downstream()))
        self._drain(listener)
        self.assertEqual([m.group_id for m in groups], ["42"])
        self.assertEqual([m.conversation_id for m in directs], ["123456789"])

        group_sub.stop()
        listener._handle_publish(ws, _publish("ppMsgP", "123456789", _downstream(message_uid="D-2")))
        self._drain(listener)
        self.assertEqual(len(directs), 2)
        direct_sub.stop()
        account.close()

    def test_query_ack_dispatches_private_message(self):
        seen = []
        account, listener = self._listener()
        listener.attach_direct(seen.append)
        ws = FakeWebSocket()
        payload = _field(1, 2, _varint(len(_downstream())) + _downstream())
        data = bytes([0x63]) + b"\x00\x01" + b"\x00" * 6 + payload
        listener._handle_query_ack(ws, data)
        self._drain(listener)
        self.assertEqual([m.text for m in seen], ["hello"])
        account.close()


class FakeDirectTransport:
    def __init__(self):
        self.calls = []
        self.listen_calls = []

    def send_direct_text(self, user_id, text, *, ext_content=None, timeout=10.0):
        self.calls.append((user_id, text, ext_content, timeout))
        return DirectMessageResult(user_id=str(user_id), message_uid="uid")

    async def async_send_direct_text(self, user_id, text, *, ext_content=None, timeout=10.0):
        return self.send_direct_text(user_id, text, ext_content=ext_content, timeout=timeout)

    def listen_direct(self, callback, *, user_ids=None, include_self=True, backlog=False, poll_interval=1.0):
        self.listen_calls.append((callback, user_ids, include_self, backlog, poll_interval))
        return SimpleNamespace(stop=lambda timeout=5.0: None)


class FakeFriends:
    def __init__(self, friends):
        self.friends = list(friends)

    def list_all_friends(self, *args, **kwargs):
        return list(self.friends)

    async def async_list_all_friends(self, *args, **kwargs):
        return list(self.friends)

    def get_friend(self, user_id, *args, **kwargs):
        return next((f for f in self.friends if f.user_id == int(user_id)), None)

    def find_friend(self, query, *args, **kwargs):
        text = str(query).casefold()
        return next((f for f in self.friends if str(f.user_id) == text or text in f.nick_name.casefold()), None)

    async def async_find_friend(self, query, *args, **kwargs):
        return self.find_friend(query)

    def refresh_friends(self, *args, **kwargs):
        return list(self.friends)


class DirectAPITests(unittest.TestCase):
    def _api(self, friends=None):
        transport = FakeDirectTransport()
        account = SimpleNamespace(
            uid=7,
            group=SimpleNamespace(transport=transport),
            friends=FakeFriends(friends or []),
        )
        return DirectAPI(account), transport

    def test_send_text_uses_direct_transport(self):
        api, transport = self._api()
        result = api.send_text(123456789, "hello")
        self.assertEqual(result.message_uid, "uid")
        self.assertEqual(transport.calls, [("123456789", "hello", None, 10.0)])

    def test_send_to_friend_resolves_name_and_id(self):
        api, transport = self._api([UserProfile(user_id=123456789, nick_name="Alice")])
        api.send_to_friend("Alice", "hi")
        api.send_to_friend("123456789", "hi2")
        self.assertEqual([c[0] for c in transport.calls], ["123456789", "123456789"])

    def test_friend_ids_and_is_friend(self):
        api, _ = self._api([UserProfile(user_id=123456789, nick_name="Alice")])
        self.assertEqual(api.friend_ids(), {123456789})
        self.assertTrue(api.is_friend(123456789))
        self.assertFalse(api.is_friend(999))

    def test_friends_only_wraps_listener_and_tracks_removal(self):
        friend = UserProfile(user_id=123456789, nick_name="Alice")
        api, transport = self._api([friend])
        seen = []
        api.listen(seen.append, friends_only=True)
        callback = transport.listen_calls[0][0]

        def message(uid: str, text: str) -> DirectMessage:
            return DirectMessage(
                conversation_id=uid,
                sender_id=uid,
                target_id=uid,
                object_name="RC:TxtMsg",
                text=text,
            )

        callback(message("123456789", "ok"))
        callback(message("999", "no"))

        # Removing and re-adding the friend is reflected without recreating
        # the listener because is_friend() reads the live FriendsAPI cache.
        api._account.friends.friends = []
        callback(message("123456789", "removed"))
        api._account.friends.friends = [friend]
        callback(message("123456789", "back"))

        self.assertEqual([m.text for m in seen], ["ok", "back"])

    def test_self_dm_is_rejected(self):
        api, _ = self._api()
        with self.assertRaises(ValueError):
            api.send_text(7, "hello")

    def test_account_direct_is_lazy(self):
        account = BmgAccount("user", "pass", Config())
        self.assertIsNone(account._direct)
        direct = account.direct
        self.assertIs(account.direct, direct)
        account.close()


class DirectAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_friends_only_awaits_callback(self):
        friend = UserProfile(user_id=123456789, nick_name="Alice")
        transport = FakeDirectTransport()
        account = SimpleNamespace(
            uid=7,
            group=SimpleNamespace(transport=transport),
            friends=FakeFriends([friend]),
        )
        api = DirectAPI(account)
        seen = []
        captured = {}

        async def callback(message):
            seen.append(message.text)

        def fake_async_listen(direct_api, guarded, **kwargs):
            captured["callback"] = guarded
            return SimpleNamespace(stop=lambda timeout=5.0: None)

        with patch("bgapi_client.submodules.direct.async_listen_direct", fake_async_listen):
            await api.async_listen(callback, friends_only=True)

        await captured["callback"](
            DirectMessage(
                conversation_id="123456789",
                sender_id="123456789",
                target_id="123456789",
                object_name="RC:TxtMsg",
                text="hello",
            )
        )
        await captured["callback"](
            DirectMessage(
                conversation_id="999",
                sender_id="999",
                target_id="999",
                object_name="RC:TxtMsg",
                text="nope",
            )
        )
        self.assertEqual(seen, ["hello"])


if __name__ == "__main__":
    unittest.main()
