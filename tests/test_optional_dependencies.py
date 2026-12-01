import subprocess
import sys
import unittest
from unittest.mock import patch

from bgapi_client.account import BmgAccount
from bgapi_client.config import Config
from bgapi_client.rongcloud_transport import RongCloudTransport, RongCloudTransportError


class OptionalDependencyTests(unittest.TestCase):
    def _run_python(self, code: str) -> str:
        result = subprocess.run(
            [sys.executable, "-c", code],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    def test_core_import_does_not_load_social(self):
        output = self._run_python(
            "import sys, bgapi_client; "
            "print('bgapi_client.social' in sys.modules)"
        )
        self.assertEqual(output, "False")

    def test_social_names_still_import_from_the_package(self):
        output = self._run_python(
            "from bgapi_client import SocialState, SocialUpdate; "
            "print(SocialState.__name__, SocialUpdate.__name__)"
        )
        self.assertEqual(output, "SocialState SocialUpdate")

    def test_async_session_names_the_async_extra(self):
        account = BmgAccount("user", "pass", Config())
        try:
            with patch.dict(sys.modules, {"httpx": None}):
                with self.assertRaises(ImportError) as context:
                    account._get_async_session()
        finally:
            account.close()
        self.assertIn("bgapi-client[async]", str(context.exception))

    def test_group_send_names_the_social_extra_before_network(self):
        account = BmgAccount("user", "pass", Config())
        transport = RongCloudTransport(account)
        try:
            with patch.dict(sys.modules, {"websocket": None}):
                with self.assertRaises(RongCloudTransportError) as context:
                    transport.send_text("123", "hello")
        finally:
            account.close()
        self.assertIn("bgapi-client[social]", str(context.exception))


if __name__ == "__main__":
    unittest.main()
