import json
import unittest

from bgapi_client.rongcloud_transport import RongCloudTransport
from bgapi_client.submodules.clan import ClanAPI
from bgapi_client.submodules.direct import DirectAPI
from bgapi_client.submodules.group import GroupAPI
from bgapi_client.transport import DirectMessageResult, GroupMessageResult


class FakeNotificationTransport:
    def __init__(self):
        self.calls = []

    def send_group_notification(self, group_id, operation, **kwargs):
        self.calls.append((group_id, operation, kwargs))
        return GroupMessageResult(group_id=group_id, message_uid="NOTIFY-ACK")

    def send_direct_text(self, user_id, text, **kwargs):
        return DirectMessageResult(user_id=str(user_id), message_uid="D-TEXT")

    def send_direct_info_notification(self, user_id, message, **kwargs):
        self.calls.append((user_id, message, kwargs))
        return DirectMessageResult(user_id=str(user_id), message_uid="INFO-ACK")

    async def async_send_direct_info_notification(self, user_id, message, **kwargs):
        return self.send_direct_info_notification(user_id, message, **kwargs)


class CapturingTransport(RongCloudTransport):
    def __init__(self):
        self.captured = None

    def _send_target(self, target, message, **kwargs):
        self.captured = (target, message, kwargs)
        if kwargs.get("direct"):
            return DirectMessageResult(user_id=target, message_uid="NOTIFY-ACK")
        return GroupMessageResult(group_id=target, message_uid="NOTIFY-ACK")


class GroupNotificationTests(unittest.TestCase):
    def test_group_api_requires_explicit_forged_flag(self):
        api = GroupAPI(object())
        transport = FakeNotificationTransport()
        api.set_transport(transport)
        with self.assertRaises(ValueError):
            api.send_group_notification("42", "Rename")
        self.assertEqual(transport.calls, [])

    def test_group_api_passes_structured_notification(self):
        api = GroupAPI(object())
        transport = FakeNotificationTransport()
        api.set_transport(transport)
        result = api.send_group_notification(
            "42",
            "Rename",
            data={"operatorNickname": "BGApi", "targetGroupName": "Probe"},
            message="maintenance",
            operator_user_id=7,
            forged=True,
        )
        self.assertEqual(result.message_uid, "NOTIFY-ACK")
        call = transport.calls[0]
        self.assertEqual(call[0], "42")
        self.assertEqual(call[1], "Rename")
        self.assertEqual(
            json.loads(call[2]["data"]),
            {"operatorNickname": "BGApi", "targetGroupName": "Probe"},
        )
        self.assertEqual(call[2]["operator_user_id"], "7")
        self.assertTrue(call[2]["forged"])

    def test_transport_builds_grpntf_object(self):
        transport = CapturingTransport()
        result = transport.send_group_notification(
            "42",
            "Rename",
            data='{"operatorNickname":"BGApi"}',
            message="maintenance",
            operator_user_id="7",
            forged=True,
        )
        self.assertEqual(result.message_uid, "NOTIFY-ACK")
        target, message, kwargs = transport.captured
        self.assertEqual(target, "42")
        self.assertEqual(message, "")
        self.assertEqual(kwargs["object_name"], "RC:GrpNtf")
        self.assertEqual(kwargs["direct"], False)
        self.assertEqual(kwargs["content"]["operatorUserId"], "7")
        self.assertEqual(kwargs["content"]["operation"], "Rename")
        self.assertEqual(kwargs["content"]["data"], '{"operatorNickname":"BGApi"}')

    def test_transport_requires_forged_flag(self):
        transport = CapturingTransport()
        with self.assertRaises(ValueError):
            transport.send_group_notification("42", "Rename")
        self.assertIsNone(transport.captured)

    def test_operator_must_be_numeric(self):
        transport = CapturingTransport()
        with self.assertRaises(ValueError):
            transport.send_group_notification(
                "42",
                "Rename",
                operator_user_id="not-a-user",
                forged=True,
            )


class DirectInfoNotificationTests(unittest.TestCase):
    def _api(self):
        transport = FakeNotificationTransport()
        account = type("Account", (), {
            "uid": 7,
            "group": type("Group", (), {"transport": transport})(),
            "friends": None,
        })()
        return DirectAPI(account), transport

    def test_direct_api_requires_explicit_forged_flag(self):
        api, transport = self._api()
        with self.assertRaises(ValueError):
            api.send_info_notification(123, "notice")
        self.assertEqual(transport.calls, [])

    def test_direct_api_sends_info_notification(self):
        api, transport = self._api()
        result = api.send_info_notification(123, "notice", extra="x", forged=True)
        self.assertEqual(result.message_uid, "INFO-ACK")
        self.assertEqual(transport.calls[0][0], "123")
        self.assertEqual(transport.calls[0][1], "notice")
        self.assertEqual(transport.calls[0][2]["extra"], "x")
        self.assertTrue(transport.calls[0][2]["forged"])

    def test_transport_builds_info_notification_object(self):
        transport = CapturingTransport()
        result = transport.send_direct_info_notification(
            123,
            "notice",
            forged=True,
        )
        self.assertEqual(result.message_uid, "NOTIFY-ACK")
        target, message, kwargs = transport.captured
        self.assertEqual(target, "123")
        self.assertEqual(message, "")
        self.assertEqual(kwargs["object_name"], "RC:InfoNtf")
        self.assertTrue(kwargs["direct"])
        self.assertEqual(kwargs["content"]["message"], "notice")

    def test_transport_info_notification_requires_forged_flag(self):
        transport = CapturingTransport()
        with self.assertRaises(ValueError):
            transport.send_direct_info_notification(123, "notice")
        self.assertIsNone(transport.captured)


class ClanNotificationTests(unittest.TestCase):
    def _fake_group(self):
        calls = []

        class Group:
            def send_group_notification(self, clan_id, operation, **kwargs):
                calls.append((clan_id, operation, kwargs))
                return GroupMessageResult(group_id=str(clan_id), message_uid="CLAN-ACK")

            async def async_send_group_notification(self, clan_id, operation, **kwargs):
                calls.append((clan_id, operation, kwargs))
                return GroupMessageResult(group_id=str(clan_id), message_uid="CLAN-ACK")

        return Group(), calls

    def test_clan_notification_is_gated(self):
        group, calls = self._fake_group()
        api = ClanAPI(type("Account", (), {"group": group})())
        with self.assertRaises(ValueError):
            api.send_notification(666, "Quit")
        self.assertEqual(calls, [])

    def test_clan_notification_uses_clan_chat_target(self):
        group, calls = self._fake_group()
        api = ClanAPI(type("Account", (), {"group": group})())
        result = api.send_notification(
            666,
            "Quit",
            data={"operatorNickname": "Example"},
            message="probe",
            forged=True,
        )
        self.assertEqual(result.message_uid, "CLAN-ACK")
        self.assertEqual(calls[0][0], 666)
        self.assertEqual(calls[0][1], "Quit")
        self.assertTrue(calls[0][2]["forged"])


class AsyncGroupNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_group_api_uses_transport(self):
        api = GroupAPI(object())
        transport = FakeNotificationTransport()
        api.set_transport(transport)
        result = await api.async_send_group_notification(
            "42",
            "Rename",
            message="maintenance",
            operator_user_id=7,
            forged=True,
        )
        self.assertEqual(result.message_uid, "NOTIFY-ACK")
        self.assertTrue(transport.calls[0][2]["forged"])

    async def test_async_direct_info_notification(self):
        transport = FakeNotificationTransport()
        account = type("Account", (), {
            "uid": 7,
            "group": type("Group", (), {"transport": transport})(),
            "friends": None,
        })()
        api = DirectAPI(account)
        result = await api.async_send_info_notification(123, "notice", forged=True)
        self.assertEqual(result.message_uid, "INFO-ACK")

    async def test_async_clan_notification(self):
        calls = []

        class Group:
            async def async_send_group_notification(self, clan_id, operation, **kwargs):
                calls.append((clan_id, operation, kwargs))
                return GroupMessageResult(group_id=str(clan_id), message_uid="CLAN-ACK")

        api = ClanAPI(type("Account", (), {"group": Group()})())
        result = await api.async_send_notification(666, "Quit", forged=True)
        self.assertEqual(result.message_uid, "CLAN-ACK")
        self.assertTrue(calls[0][2]["forged"])


if __name__ == "__main__":
    unittest.main()
