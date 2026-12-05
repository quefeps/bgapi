import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bgapi_client import BmgAccount
from bgapi_client.config import Config


class ConfigTests(unittest.TestCase):
    def test_dotenv_and_from_env(self):
        with tempfile.TemporaryDirectory() as temp:
            env_file = Path(temp) / ".env"
            env_file.write_text(
                "BMG_DEVICE_ID=test-device\n"
                "BMG_BMDDH_ID=test-sign\n"
                "BMG_USERNAME=test-user\n"
                "BMG_PASSWORD=test-pass\n",
                encoding="utf-8",
            )
            previous = os.getcwd()
            os.chdir(temp)
            try:
                with patch.dict(os.environ, {}, clear=True):
                    config = Config.from_env()
                    self.assertEqual(config.device_id, "test-device")
                    self.assertEqual(config.bm_ddh_id, "test-sign")
                    account = BmgAccount.from_env()
                    self.assertEqual(account.username, "test-user")
                    self.assertEqual(account.password, "test-pass")
                    self.assertEqual(account.config.device_id, "test-device")
                    self.assertEqual(account._device_id, "test-device")
                    self.assertEqual(account._device_sign, "test-sign")
            finally:
                os.chdir(previous)

    def test_app_profile_and_header_overrides(self):
        with patch.dict(
            os.environ,
            {
                "BMG_APP_PROFILE": "official-3.33.1",
                "BMG_APP_HEADERS_JSON": '{"androidversion":"28"}',
                "BMG_DEVICE_HEADERS_JSON": '{"devicemodel":"Test Device"}',
            },
            clear=True,
        ), patch("bgapi_client.config._load_dotenv"):
            config = Config.from_env()

        self.assertEqual(config.app_headers["packagename"], "official")
        self.assertEqual(
            config.app_headers["packagenamefull"],
            "com.sandboxol.blockymods.channel.official",
        )
        self.assertEqual(config.app_headers["appversion"], "5791")
        self.assertEqual(config.app_headers["appversionname"], "3.33.1")
        self.assertEqual(config.app_headers["androidversion"], "28")
        self.assertEqual(config.app_headers["channel"], "sandbox")
        self.assertNotIn("region", config.app_headers)
        self.assertEqual(config.device_headers["devicemodel"], "Test Device")

    def test_unknown_app_profile_is_rejected(self):
        with patch.dict(
            os.environ,
            {"BMG_APP_PROFILE": "not-a-real-profile"},
            clear=True,
        ), patch("bgapi_client.config._load_dotenv"):
            with self.assertRaisesRegex(ValueError, "BMG_APP_PROFILE"):
                Config.from_env()

    def test_programmatic_app_profile(self):
        config = Config().with_app_profile(
            "official-3.33.1",
            {"androidversion": "28"},
        )
        self.assertEqual(config.app_headers["packagename"], "official")
        self.assertEqual(config.app_headers["appversion"], "5791")
        self.assertEqual(config.app_headers["androidversion"], "28")

    def test_invalid_header_json_is_rejected(self):
        for env_name in ("BMG_APP_HEADERS_JSON", "BMG_DEVICE_HEADERS_JSON"):
            with self.subTest(env_name=env_name):
                with patch.dict(
                    os.environ,
                    {env_name: "not-json"},
                    clear=True,
                ), patch("bgapi_client.config._load_dotenv"):
                    with self.assertRaisesRegex(ValueError, env_name):
                        Config.from_env()

    def test_header_json_must_be_an_object(self):
        with patch.dict(
            os.environ,
            {"BMG_DEVICE_HEADERS_JSON": '["not", "an", "object"]'},
            clear=True,
        ), patch("bgapi_client.config._load_dotenv"):
            with self.assertRaisesRegex(ValueError, "BMG_DEVICE_HEADERS_JSON"):
                Config.from_env()


if __name__ == "__main__":
    unittest.main()
