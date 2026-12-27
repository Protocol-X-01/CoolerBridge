"""Read-only GF63 temperature sources. Keep each sensor in its own channel."""

from pathlib import Path

from .power import GpuPower, _read_text


EC = Path("/sys/devices/platform/msi-ec")
THERMAL = Path("/sys/class/thermal")
# Do not poll THRM. The GF63 firmware's _TMP method can clear CTSD.
ZONES = {"x86_pkg_temp": "cpu_package", "SEN4": "sen4"}


def _temperature(path, scale=1):
    value = _read_text(path)
    if not value or not value.isdecimal():
        return None
    degrees = int(value) / scale
    # Zero can mean an inactive device. Exclude invalid register sentinels.
    return degrees if 0 < degrees < 128 else None


def _zone_sample():
    # Re-check the type each poll. The kernel can reassign zone numbers.
    values = dict.fromkeys(ZONES.values())
    found = set()
    for zone in THERMAL.glob("thermal_zone*"):
        key = ZONES.get(_read_text(zone / "type"))
        if key is None:
            continue
        # Multiple zones of a requested type would be ambiguous.
        values[key] = None if key in found else _temperature(zone / "temp", 1000)
        found.add(key)
    return values


class Sensors:
    """Provide a fresh sample, including missing values, on every poll."""

    def __init__(self):
        self.gpu = GpuPower.detect()

    @staticmethod
    def boost():
        """Read the live switch independently of GPU and thermal sampling."""
        return {"on": True, "off": False}.get(_read_text(EC / "cooler_boost"))

    def sample(self):
        if self.gpu is None:
            self.gpu = GpuPower.detect()
        gpu_core, gpu_watts = self.gpu.sample() if self.gpu else (None, None)
        return {
            "cpu_ec": _temperature(EC / "cpu/realtime_temperature"),
            "gpu_core": gpu_core,
            "gpu_ec": _temperature(EC / "gpu/realtime_temperature"),
            "gpu_watts": gpu_watts,
            "boost": self.boost(),
            "fan_mode": _read_text(EC / "fan_mode"),
            "cpu_fan_raw": _read_text(EC / "cpu/realtime_fan_speed"),
            "gpu_fan_raw": _read_text(EC / "gpu/realtime_fan_speed"),
            **_zone_sample(),
        }

    def close(self):
        if self.gpu is not None:
            self.gpu.close()
