import unittest

from bgapi_client.submodules.user import UserAPI


class FakeUserAccount:
    uid = 1

    def __init__(self, nick_name="OldName"):
        self.nick_name = nick_name
        self.requests = []

    def request(self, method, path, params=None, body=None, language=None, **kwargs):
        self.requests.append((method, path, dict(params or {}), dict(body or {})))
        if path == "/user/api/v3/user/details/info":
            return {"code": 1, "data": {"userId": 1, "nickName": self.nick_name}}
        if path == "/user/api/v3/user/nickName":
            self.nick_name = (params or {}).get("newName", self.nick_name)
            return {"code": 1, "data": {}}
        return {"code": 1, "data": {}}

    async def async_request(self, method, path, params=None, body=None, language=None, **kwargs):
        return self.request(method, path, params, body, language, **kwargs)


class UserProfileTests(unittest.TestCase):
    def test_set_display_name_fetches_old_name(self):
        account = FakeUserAccount("OldName")
        result = UserAPI(account).set_display_name("NewName")
        self.assertEqual(result["code"], 1)
        self.assertEqual(
            account.requests[-1],
            ("PUT", "/user/api/v3/user/nickName", {"newName": "NewName", "oldName": "OldName"}, {}),
        )

    def test_set_display_name_accepts_explicit_old_name(self):
        account = FakeUserAccount("Current")
        UserAPI(account).set_display_name("NewName", old_name="KnownOld")
        self.assertEqual(account.requests[-1][2]["oldName"], "KnownOld")

    def test_set_display_name_rejects_empty_or_unchanged(self):
        api = UserAPI(FakeUserAccount("Same"))
        with self.assertRaises(ValueError):
            api.set_display_name("   ")
        with self.assertRaises(ValueError):
            api.set_display_name("Same")


class AsyncUserProfileTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_set_display_name(self):
        account = FakeUserAccount("OldName")
        await UserAPI(account).async_set_display_name("NewName")
        self.assertEqual(account.requests[-1][2]["oldName"], "OldName")
        self.assertEqual(account.requests[-1][2]["newName"], "NewName")


if __name__ == "__main__":
    unittest.main()
