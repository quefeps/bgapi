import unittest
from unittest.mock import patch

from bgapi_client import BmgAccount
from bgapi_client.config import Config
from bgapi_client.constants import OFFICIAL_3_33_1_APP_HEADERS


class FakeResponse:
    status_code = 200

    def json(self):
        return {"code": 3, "message": "invalid params 2"}


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse()


class FakeAsyncSession:
    def __init__(self):
        self.calls = []

    async def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse()


class FakeDevicePool:
    def ensure_loaded(self):
        return None

    def get_random(self):
        return ("device-1", "device-sign", "ddh-1")


class LoginHeaderTests(unittest.TestCase):
    def _account(self):
        headers = dict(OFFICIAL_3_33_1_APP_HEADERS)
        headers["androidversion"] = "28"
        return BmgAccount(
            "user",
            "pass",
            Config(
                app_headers=headers,
                device_headers={"devicemodel": "Test Device"},
                device_id="device-1",
                bm_ddh_id="ddh-1",
                region="sandbox",
            ),
        )

    def test_login_uses_app_identity_and_empty_region(self):
        account = self._account()
        session = FakeSession()
        with patch.object(BmgAccount, "_sync_time", return_value=None), \
                patch.object(account, "_device_pool", FakeDevicePool()), \
                patch.object(BmgAccount, "_get_session", return_value=session):
            accepted = account.login(tries=1)

        self.assertFalse(accepted)
        self.assertEqual(account.last_login_code, 3)
        self.assertEqual(account.last_login_message, "invalid params 2")
        self.assertEqual(len(session.calls), 1)
        headers = session.calls[0][1]["headers"]
        self.assertEqual(headers["packagename"], "official")
        self.assertEqual(
            headers["packagenamefull"],
            "com.sandboxol.blockymods.channel.official",
        )
        self.assertEqual(headers["appversion"], "5791")
        self.assertEqual(headers["appversionname"], "3.33.1")
        self.assertEqual(headers["androidversion"], "28")
        self.assertEqual(headers["region"], "")
        self.assertEqual(headers["userid"], "0")
        self.assertEqual(headers["access-token"], "")
        self.assertEqual(headers["devicemodel"], "Test Device")
        self.assertEqual(headers["bmg-device-id"], "device-1")
        self.assertEqual(headers["bmg-sign"], "ddh-1")

    def test_default_profile_does_not_send_prelogin_region(self):
        account = BmgAccount("user", "pass", Config(region="sandbox"))
        self.assertNotIn("region", account._app_headers())


class AsyncLoginHeaderTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_login_uses_empty_region(self):
        account = LoginHeaderTests()._account()
        session = FakeAsyncSession()
        with patch.object(BmgAccount, "_sync_time", return_value=None), \
                patch.object(account, "_device_pool", FakeDevicePool()), \
                patch.object(BmgAccount, "_get_async_session", return_value=session):
            accepted = await account.async_login(tries=1)

        self.assertFalse(accepted)
        self.assertEqual(account.last_login_code, 3)
        headers = session.calls[0][1]["headers"]
        self.assertEqual(headers["region"], "")
        self.assertEqual(headers["appversion"], "5791")


if __name__ == "__main__":
    unittest.main()
