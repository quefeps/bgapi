import unittest
from datetime import datetime, timezone

from bgapi_client.models import AccountRegistration
from bgapi_client.submodules.user import UserAPI


class FakeUserAccount:
    def __init__(self, response=None, uid: int | None = 123456789):
        self.uid = uid
        self.response = response or {
            "code": 1,
            "data": {
                "userId": 123456789,
                "registerTime": 1514198998000,
                "name": "ExamplePlayer",
                "region": "sandbox",
                "language": "en",
            },
        }
        self.requests = []

    def request(self, method, path, params=None, body=None, language=None, **kwargs):
        self.requests.append((method, path, dict(params or {})))
        return self.response

    async def async_request(self, method, path, params=None, body=None, language=None, **kwargs):
        return self.request(method, path, params, body, language, **kwargs)


class UserRegistrationTests(unittest.TestCase):
    def test_registration_parses_milliseconds_to_utc_datetime(self):
        account = FakeUserAccount()
        registration = UserAPI(account).get_registration(123456789)
        self.assertIsInstance(registration, AccountRegistration)
        self.assertEqual(registration.user_id, 123456789)
        self.assertEqual(registration.register_time_ms, 1514198998000)
        self.assertEqual(
            registration.registered_at,
            datetime(2017, 12, 25, 10, 49, 58, tzinfo=timezone.utc),
        )
        self.assertEqual(registration.nick_name, "ExamplePlayer")
        self.assertEqual(registration.region, "sandbox")
        self.assertEqual(account.requests[0][2], {"userId": "123456789"})

    def test_own_registration_uses_account_uid(self):
        account = FakeUserAccount()
        registration = UserAPI(account).get_registration()
        self.assertIsNotNone(registration)
        self.assertEqual(account.requests[0][2], {"userId": "123456789"})

    def test_registration_time_convenience(self):
        account = FakeUserAccount()
        joined = UserAPI(account).get_registration_time(123456789)
        self.assertEqual(joined.isoformat(), "2017-12-25T10:49:58+00:00")

    def test_registration_accepts_seconds_and_string_values(self):
        account = FakeUserAccount({
            "code": 1,
            "data": {"userId": "7", "registerTime": "1514198998"},
        })
        registration = UserAPI(account).get_registration(7)
        self.assertEqual(registration.register_time_ms, 1514198998000)
        self.assertEqual(registration.user_id, 7)

    def test_missing_or_error_returns_none(self):
        api = UserAPI(FakeUserAccount({"code": 1, "data": {"userId": 1}}))
        self.assertIsNone(api.get_registration(1))
        self.assertIsNone(api.get_registration_time(1))
        api = UserAPI(FakeUserAccount({"code": 404, "message": "not found"}))
        self.assertIsNone(api.get_registration(1))

    def test_get_simple_info_still_returns_raw_dict(self):
        account = FakeUserAccount()
        raw = UserAPI(account).get_simple_info(123456789)
        self.assertEqual(raw["data"]["registerTime"], 1514198998000)
        self.assertEqual(account.requests[0][2], {"userId": "123456789"})

    def test_get_simple_info_no_arg_uses_own_uid(self):
        account = FakeUserAccount(uid=42)
        raw = UserAPI(account).get_simple_info()
        self.assertEqual(raw["code"], 1)
        self.assertEqual(account.requests[0][2], {"userId": "42"})

    def test_registration_handles_malformed_payloads_without_raising(self):
        for payload in (
            None,
            [],
            "not-an-object",
            {"registerTime": "abc"},
            {"registerTime": 0},
            {"registerTime": 10**20},
            {"registerTime": float("inf")},
            {"registerTime": float("-inf")},
        ):
            with self.subTest(payload=payload):
                self.assertIsNone(AccountRegistration.from_dict(payload))

    def test_registration_ignores_invalid_user_id(self):
        registration = AccountRegistration.from_dict({
            "registerTime": 1514198998000,
            "userId": "not-a-number",
        })
        self.assertIsNotNone(registration)
        self.assertEqual(registration.user_id, 0)

    def test_non_dict_simple_info_response_returns_none(self):
        account = FakeUserAccount()
        account.response = None
        self.assertIsNone(UserAPI(account).get_registration(1))


class AsyncUserRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_registration(self):
        account = FakeUserAccount()
        registration = await UserAPI(account).async_get_registration(123456789)
        self.assertIsNotNone(registration)
        self.assertEqual(registration.registered_at.isoformat(), "2017-12-25T10:49:58+00:00")
        self.assertEqual(account.requests[0][2], {"userId": "123456789"})

    async def test_async_registration_time(self):
        account = FakeUserAccount()
        joined = await UserAPI(account).async_get_registration_time(123456789)
        self.assertEqual(joined.isoformat(), "2017-12-25T10:49:58+00:00")


if __name__ == "__main__":
    unittest.main()
