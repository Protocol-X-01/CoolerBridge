"""Read NVIDIA GPU telemetry without elevated privileges.

GF63 edition, 27 December 2026. The GPU reader checks the PCI runtime
state before using NVML. No NVML queries are issued while the GPU is
suspended or its power state is unknown.
"""

import ctypes
import os

PCI_DEVICES = "/sys/bus/pci/devices"

NVIDIA_VENDOR = "0x10de"
DISPLAY_CLASSES = ("0x0300", "0x0302")
NVML_TEMPERATURE_GPU = 0
NVML_LIBRARY = "libnvidia-ml.so.1"
NVML_SUCCESS = 0

# A reading above this is a misread rather than a measurement, and one bad
# sample must not be able to wreck the scale of the chart it feeds. Mirrors
# what cfg.RPM_PEAK_MAX does for the fans.
WATTS_MAX = 400.0


def _read_text(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read().strip()
    except (OSError, UnicodeError):
        return None


def _sane(watts):
    if watts is None or watts < 0 or watts > WATTS_MAX:
        return None
    return watts


class GpuPower:
    """Read the GPU core temperature and board power from the same device."""

    def __init__(self, device_path):
        self.device_path = device_path
        self.bus_id = os.path.basename(device_path)
        self._status_path = os.path.join(device_path, "power", "runtime_status")
        self._nvml = None
        self._handle = None

    @classmethod
    def detect(cls):
        try:
            entries = sorted(os.listdir(PCI_DEVICES))
        except OSError:
            return None
        for entry in entries:
            path = os.path.join(PCI_DEVICES, entry)
            if _read_text(os.path.join(path, "vendor")) != NVIDIA_VENDOR:
                continue
            device_class = _read_text(os.path.join(path, "class")) or ""
            if device_class.startswith(DISPLAY_CLASSES):
                return cls(path)
        return None

    def _open(self):
        nvml = ctypes.CDLL(NVML_LIBRARY)
        ptr = ctypes.c_void_p
        uint_out = ctypes.POINTER(ctypes.c_uint)
        nvml.nvmlInit_v2.argtypes = []
        nvml.nvmlShutdown.argtypes = []
        nvml.nvmlDeviceGetHandleByPciBusId_v2.argtypes = [
            ctypes.c_char_p, ctypes.POINTER(ptr),
        ]
        nvml.nvmlDeviceGetTemperature.argtypes = [ptr, ctypes.c_uint, uint_out]
        nvml.nvmlDeviceGetPowerUsage.argtypes = [ptr, uint_out]
        if nvml.nvmlInit_v2() != NVML_SUCCESS:
            return
        self._nvml = nvml
        handle = ptr()
        status = nvml.nvmlDeviceGetHandleByPciBusId_v2(
            self.bus_id.encode(), ctypes.byref(handle)
        )
        if status != NVML_SUCCESS or not handle.value:
            self.close()
            return
        self._handle = handle

    def sample(self):
        """Return (degrees Celsius, watts), with independent missing values."""
        if _read_text(self._status_path) != "active":
            self.close()
            return None, None
        try:
            if self._handle is None:
                self._open()
            if self._handle is None:
                return None, None
            degrees, milliwatts = ctypes.c_uint(), ctypes.c_uint()
            temp_rc = self._nvml.nvmlDeviceGetTemperature(
                self._handle, NVML_TEMPERATURE_GPU, ctypes.byref(degrees)
            )
            power_rc = self._nvml.nvmlDeviceGetPowerUsage(
                self._handle, ctypes.byref(milliwatts)
            )
        except (OSError, AttributeError, ctypes.ArgumentError):
            self.close()
            return None, None
        if temp_rc != NVML_SUCCESS and power_rc != NVML_SUCCESS:
            # Reacquire after a driver reset or an invalidated handle.
            self.close()
        temp = degrees.value if temp_rc == NVML_SUCCESS and 0 < degrees.value < 128 else None
        watts = _sane(milliwatts.value / 1000.0) if power_rc == NVML_SUCCESS else None
        return temp, watts

    def read(self):
        return self.sample()[1]

    def close(self):
        if self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except (OSError, AttributeError, ctypes.ArgumentError):
                pass
        self._nvml = None
        self._handle = None
