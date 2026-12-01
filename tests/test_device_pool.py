import unittest
from unittest.mock import Mock, patch

from bgapi_client.config import Config
from bgapi_client.device import DevicePool, fetch_devices


class DevicePoolTests(unittest.TestCase):
    def test_configured_pair_skips_the_remote_pool(self):
        pool = DevicePool(
            Config(device_id="configured-device", bm_ddh_id="configured-sign")
        )
        with patch("bgapi_client.device.requests.get") as get:
            devices = pool.fetch()

        get.assert_not_called()
        self.assertEqual(devices, [("configured-device", "", "configured-sign")])
        self.assertEqual(pool.get_random(), ("configured-device", "", "configured-sign"))

    def test_remote_pool_stays_opt_in(self):
        pool = DevicePool(
            Config(
                device_id="configured-device",
                bm_ddh_id="configured-sign",
                use_device_pool=True,
            )
        )
        response = Mock()
        response.text = '{"device": "remote-device", "signature": "remote-sign"}'
        with patch("bgapi_client.device.requests.get", return_value=response) as get:
            devices = pool.fetch()

        get.assert_called_once()
        self.assertEqual(devices, [("remote-device", "remote-sign", "remote-sign")])

    def test_explicit_fetch_still_uses_the_remote_pool(self):
        response = Mock()
        response.text = '{"device": "remote-device", "signature": "remote-sign"}'
        with patch("bgapi_client.device.requests.get", return_value=response) as get:
            devices = fetch_devices(Config())

        get.assert_called_once()
        self.assertEqual(devices, [("remote-device", "remote-sign", "remote-sign")])

    def test_use_device_pool_reads_the_environment(self):
        with patch.dict(
            "os.environ",
            {"BMG_USE_DEVICE_POOL": "true"},
            clear=False,
        ):
            self.assertTrue(Config.from_env().use_device_pool)


if __name__ == "__main__":
    unittest.main()
