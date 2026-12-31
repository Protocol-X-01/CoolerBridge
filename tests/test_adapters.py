import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import adapters
from adapters import GF63, cpu_package, manual_preference, select
from unit import render


class TestHardware(unittest.TestCase):
    def setUp(self):
        sandbox = TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        self.uid = os.getuid()
        self.directory = self.root / "settings"
        self.directory.mkdir()
        self.config = self.directory / "config.json"
        self.config.write_text(json.dumps({"cooler_booster": False}))
        self.switch = self.root / "devices/platform/msi-ec/cooler_boost"
        self.write("devices/platform/msi-ec/cooler_boost", "off")
        self.write("devices/platform/msi-ec/fw_version", "16R8IMS1.107")
        self.write("devices/virtual/dmi/id/board_name", "MS-16R8")
        self.write("devices/virtual/dmi/id/product_name", "Thin GF63 12VE")
        driver = self.root / "bus/platform/drivers/msi-ec"
        driver.mkdir(parents=True)
        (self.switch.parent / "driver").symlink_to(driver)
        self.write("bus/pci/devices/0000:01:00.0/vendor", "0x10de")
        self.write("bus/pci/devices/0000:01:00.0/device", "0x28a1")

        class Simulated(GF63):
            sys = self.root
            switch_path = self.switch

        self.cls = Simulated
        self.device = self.cls(self.directory, self.uid)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text)
        return path

    def test_driver_match_and_switch_readback(self):
        self.assertTrue(self.device.matches())
        self.assertTrue(self.device.switch(True))
        self.assertEqual(self.switch.read_text(), "on\n")
        self.assertFalse(self.device.switch(True))
        self.assertTrue(self.device.switch(False))
        self.assertEqual(self.switch.read_text(), "off\n")

    def test_no_fallback_on_unknown_or_multiple_matches(self):
        for options in ((), (self.cls, self.cls)):
            with patch.object(adapters, "ADAPTERS", options):
                self.assertIsNone(select(self.directory, self.uid))
        with patch.object(adapters, "ADAPTERS", (self.cls,)):
            self.assertIsInstance(select(self.directory, self.uid), self.cls)

    def test_identity_is_rechecked_for_writes(self):
        for path in ("devices/platform/msi-ec/fw_version", "devices/virtual/dmi/id/board_name",
                     "devices/virtual/dmi/id/product_name", "bus/pci/devices/0000:01:00.0/device",
                     "bus/pci/devices/0000:01:00.0/vendor"):
            with self.subTest(path=path):
                file = self.root / path
                old = file.read_text()
                file.write_text("mismatch")
                self.assertFalse(self.device.switch(True))
                self.assertEqual(self.switch.read_text(), "off")
                file.write_text(old)
        (self.switch.parent / "driver").unlink()
        self.assertFalse(self.device.matches())

    def test_switch_symlink_is_rejected(self):
        self.switch.unlink()
        self.switch.symlink_to(self.config)
        self.assertFalse(self.device.matches())

    def test_unknown_switch_and_failed_readback(self):
        self.switch.write_text("unknown")
        self.assertIsNone(self.device.state())
        self.assertFalse(self.device.switch(True))
        with patch.object(self.device, "state", return_value=False):
            self.assertFalse(self.device.switch(True))

    def test_manual_state_rechecked_before_release(self):
        self.assertTrue(self.device.switch(True))
        self.config.write_text('{"cooler_booster":true}')
        self.assertTrue(self.device.manual())
        self.assertFalse(self.device.switch(False))
        self.config.unlink()
        self.assertFalse(self.device.switch(False))
        self.assertTrue(self.device.state())

    def test_unknown_never_becomes_false(self):
        self.assertIsNone(manual_preference(self.directory, self.uid + 1))
        for raw in ("", "{}", "{", "[]", '{"cooler_booster":0}', '{"cooler_booster":"false"}',
                    '{"cooler_booster":false}' + " " * 32768):
            self.config.write_text(raw)
            self.assertIsNone(self.device.manual())

    def test_reject_links_and_pipes(self):
        alternate = self.directory / "other"
        self.config.rename(alternate)
        self.config.symlink_to(alternate)
        self.assertIsNone(self.device.manual())
        self.config.unlink()
        self.config.hardlink_to(alternate)
        self.assertIsNone(self.device.manual())
        self.config.unlink()
        os.mkfifo(self.config)
        self.assertIsNone(self.device.manual())
        self.config.unlink()
        alternate.rename(self.config)
        link = self.root / "link"
        link.symlink_to(self.directory)
        self.assertIsNone(manual_preference(link, self.uid))

    def test_thermal_discovery_and_ambiguity(self):
        zone = self.root / "class/thermal"
        self.assertIsNone(cpu_package(zone))
        self.write("class/thermal/thermal_zone9/type", "x86_pkg_temp")
        temp = self.write("class/thermal/thermal_zone9/temp", "55000")
        self.assertEqual(cpu_package(zone), 55000)
        for raw in ("0", "N/A", "-1", "128000", "8" * 5000):
            temp.write_text(raw)
            self.assertIsNone(cpu_package(zone))
        temp.write_text("98000")
        self.write("class/thermal/thermal_zone1/type", "x86_pkg_temp")
        self.assertIsNone(cpu_package(zone))

    def test_inactive_gpu_never_opens_nvml(self):
        self.write("bus/pci/devices/0000:01:00.0/power/runtime_status", "suspended")
        with patch.object(adapters.c, "CDLL") as loader:
            self.assertIsNone(self.device.gpu.read())
            loader.assert_not_called()

    def test_nvml_arch_and_debian_locations(self):
        for index in (0, 1):
            with patch.object(adapters.c, "CDLL") as loader:
                loader.side_effect = [OSError()] * index + [unittest.mock.MagicMock()]
                self.assertIsNotNone(self.device.gpu.load())
                self.assertEqual(loader.call_args.args[0], self.device.gpu.libraries[index])

    def test_nvml_recovers_when_driver_becomes_ready(self):
        self.write("bus/pci/devices/0000:01:00.0/power/runtime_status", "active")
        gpu = self.device.gpu
        with patch.object(gpu, "load") as load:
            lib = load.return_value
            lib.nvmlInit_v2.side_effect = [1, 0]

            def handle(bus, out):
                self.assertEqual(bus, b"0000:01:00.0")
                adapters.c.cast(out, adapters.c.POINTER(adapters.c.c_void_p))[0] = 1
                return 0

            def temperature(device, sensor, out):
                adapters.c.cast(out, adapters.c.POINTER(adapters.c.c_uint))[0] = 35
                return 0

            lib.nvmlDeviceGetHandleByPciBusId_v2.side_effect = handle
            lib.nvmlDeviceGetTemperature.side_effect = temperature
            self.assertIsNone(gpu.read())
            lib.nvmlShutdown.assert_not_called()
            self.assertEqual(gpu.read(), 35_000)
            lib.nvmlShutdown.assert_called_once_with()

    def test_service_allows_only_the_two_nvidia_devices_before_nodes_exist(self):
        template = (Path(__file__).resolve().parents[1] / "coolerbridge.service.in").read_text()
        unit = render(template, "/home/test-user", 1001)
        rules = [line.strip() for line in unit.splitlines()
                 if line.lstrip().startswith(("DevicePolicy=", "DeviceAllow="))]
        self.assertCountEqual(rules, [
            "DevicePolicy=closed",
            "DeviceAllow=/dev/char/195:0 rw",
            "DeviceAllow=/dev/char/195:255 rw",
        ])

    def test_service_parameters(self):
        template = (Path(__file__).resolve().parents[1] / "coolerbridge.service.in").read_text()
        unit = render(template, "/home/test-user", 1001)
        self.assertIn("--monitor 1001", unit)
        self.assertIn("=/sys/devices/platform/msi-ec/cooler_boost\n", unit)
        self.assertIn("/home/test-user/.config/openfreezecenter", unit)
        for home in ("/root", "/home/..", "/home/a\nExecStart=x", "/home/%s", "/home/a:b"):
            with self.assertRaises(ValueError):
                render(template, home, 1000)
        with self.assertRaises(ValueError):
            render(template, "/home/test", 0)
