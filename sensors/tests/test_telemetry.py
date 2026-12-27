"""Run without MSI hardware, an NVIDIA driver, privileges or sysfs access."""

from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from ofc import power, telemetry


PCI = Path(power.PCI_DEVICES)
GPU = PCI / "0000:01:00.0"
STATUS = GPU / "power/runtime_status"
CPU_EC = telemetry.EC / "cpu/realtime_temperature"
GPU_EC = telemetry.EC / "gpu/realtime_temperature"
BOOST = telemetry.EC / "cooler_boost"
THRM = telemetry.THERMAL / "thermal_zone0"
SEN4 = telemetry.THERMAL / "thermal_zone4"
PACKAGE = telemetry.THERMAL / "thermal_zone6"


def reply(value, status=0):
    """Simulate a C function filling its output parameter and returning status."""
    def write_result(*args):
        args[-1]._obj.value = value
        return status
    return write_result


class TelemetryTests(TestCase):
    def setUp(self):
        self.files = {
            PCI / "0000:00:02.0/vendor": "0x8086",
            PCI / "0000:00:02.0/class": "0x030000",
            PCI / "0000:00:03.0/vendor": "0x10de",
            PCI / "0000:00:03.0/class": "0x040300",
            GPU / "vendor": "0x10de", GPU / "class": "0x030200",
            STATUS: "active", CPU_EC: "56", GPU_EC: "61", BOOST: "off",
            THRM / "type": "acpitz", THRM / "temp": "58000",
            SEN4 / "type": "SEN4", SEN4 / "temp": "61050",
            PACKAGE / "type": "x86_pkg_temp", PACKAGE / "temp": "54000",
        }
        self.zones = [THRM, SEN4, PACKAGE]
        self.pci = ["0000:00:02.0", "0000:00:03.0", GPU.name]
        self.nvml = Mock()
        self.nvml.nvmlInit_v2.return_value = 0
        self.handle = self.nvml.nvmlDeviceGetHandleByPciBusId_v2
        self.handle.side_effect = reply(42)
        self.temp = self.nvml.nvmlDeviceGetTemperature
        self.temp.side_effect = reply(59)
        self.watts = self.nvml.nvmlDeviceGetPowerUsage
        self.watts.side_effect = reply(4036)
        self.library = self.enterContext(patch.object(power.ctypes, "CDLL", return_value=self.nvml))
        self.enterContext(patch.object(power.os, "listdir", return_value=self.pci))
        self.enterContext(patch.object(Path, "glob", return_value=self.zones))
        self.enterContext(patch("builtins.open", self.read_file))
        self.sensors = telemetry.Sensors()
        self.addCleanup(self.sensors.close)

    def read_file(self, path, mode, encoding):
        self.assertEqual(mode, "r")
        if self.files[THRM / "type"] == "acpitz":
            self.assertNotEqual(Path(path), THRM / "temp")
        if Path(path) not in self.files:
            raise FileNotFoundError(path)
        return StringIO(self.files[Path(path)] + "\n")

    def test_sources_are_independent_and_unadjusted(self):
        self.assertEqual(self.sensors.sample(), {
            "cpu_ec": 56, "gpu_core": 59, "gpu_ec": 61, "gpu_watts": 4.036,
            "boost": False, "cpu_package": 54, "sen4": 61.05,
            "fan_mode": None, "cpu_fan_raw": None, "gpu_fan_raw": None,
        })
        self.assertEqual(self.handle.call_args.args[0], GPU.name.encode())
        self.assertEqual(self.temp.call_args.args[1], 0)
        self.assertIs(self.temp.call_args.args[0], self.watts.call_args.args[0])
        self.assertEqual(self.sensors.gpu.read(), 4.036)
        self.handle.assert_called_once()
        self.sensors.close()
        self.sensors.close()
        self.nvml.nvmlShutdown.assert_called_once()

    def test_no_telemetry_queries_when_inactive_or_unknown(self):
        for state in ["suspended", "suspending", "resuming", "unsupported", ""]:
            self.files[STATUS] = state
            value = self.sensors.sample()
            self.assertIsNone(value["gpu_core"])
            self.assertIsNone(value["gpu_watts"])
            self.assertEqual(value["gpu_ec"], 61)
            self.assertEqual(value["sen4"], 61.05)
        self.library.assert_not_called()

    def test_device_disappearance_drops_handle_and_stale_readings(self):
        self.assertEqual(self.sensors.sample()["gpu_core"], 59)
        del self.files[STATUS]
        self.assertIsNone(self.sensors.sample()["gpu_core"])
        self.assertIsNone(self.sensors.sample()["gpu_watts"])
        self.nvml.nvmlShutdown.assert_called_once()
        self.temp.assert_called_once()
        self.watts.assert_called_once()
        self.files[STATUS] = "active"
        self.temp.side_effect = reply(51)
        self.assertEqual(self.sensors.sample()["gpu_core"], 51)
        self.assertEqual(self.handle.call_count, 2)

    def test_no_device_at_startup_then_driver_appears(self):
        self.pci.remove(GPU.name)
        sensors = telemetry.Sensors()
        self.addCleanup(sensors.close)
        self.assertIsNone(sensors.sample()["gpu_core"])
        self.library.assert_not_called()
        self.pci.append(GPU.name)
        self.assertEqual(sensors.sample()["gpu_core"], 59)

    def test_no_driver_or_init_error(self):
        self.library.side_effect = OSError
        self.assertIsNone(self.sensors.sample()["gpu_core"])
        self.library.side_effect = None
        self.nvml.nvmlInit_v2.return_value = 9
        self.assertIsNone(self.sensors.sample()["gpu_core"])
        self.nvml.nvmlShutdown.assert_not_called()
        self.handle.assert_not_called()

    def test_failed_or_null_handle_is_released(self):
        for result in (reply(42, status=1), reply(0)):
            self.handle.side_effect = result
            self.assertIsNone(self.sensors.sample()["gpu_core"])
        self.assertEqual(self.nvml.nvmlShutdown.call_count, 2)
        self.temp.assert_not_called()

    def test_temperature_and_power_can_fail_independently(self):
        self.temp.side_effect = reply(75, status=3)
        self.assertEqual(self.sensors.gpu.sample(), (None, 4.036))
        self.watts.side_effect = reply(10000, status=3)
        self.assertEqual(self.sensors.gpu.sample(), (None, None))
        self.nvml.nvmlShutdown.assert_called_once()
        self.temp.side_effect = reply(55)
        self.assertEqual(self.sensors.gpu.sample(), (55, None))
        self.assertEqual(self.handle.call_count, 2)

    def test_invalid_samples_clear_previous_values(self):
        self.files[BOOST] = "on"
        self.assertTrue(self.sensors.sample()["boost"])
        self.files[BOOST] = "unknown"
        del self.files[CPU_EC]
        self.files[GPU_EC] = "255"
        self.files[PACKAGE / "temp"] = "-273150"
        self.files[THRM / "temp"] = "0"
        self.files[SEN4 / "temp"] = "unknown"
        self.temp.side_effect = reply(255)
        self.watts.side_effect = reply(4294967295)
        self.assertTrue(all(v is None for v in self.sensors.sample().values()))

    def test_zones_are_resolved_by_type_on_every_sample(self):
        self.assertEqual(self.sensors.sample()["sen4"], 61.05)
        self.files[THRM / "type"] = "SEN4"
        self.files[SEN4 / "type"] = "acpitz"
        self.assertEqual(self.sensors.sample()["sen4"], 58)
        self.files[SEN4 / "type"] = "SEN4"
        value = self.sensors.sample()
        self.assertIsNone(value["sen4"])
        self.assertNotIn("thrm", value)
        self.assertEqual(value["cpu_package"], 54)
