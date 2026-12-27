"""Explicit hardware support. No module discovery or user-provided paths."""
import ctypes as c
import json
import os
from pathlib import Path
import stat
from typing import Protocol


class Adapter(Protocol):
    """A backend must be able to verify both identity and switch state."""

    name: str
    switch_path: Path

    def matches(self) -> bool: ...
    def read(self) -> tuple[int | None, int | None]: ...
    def state(self) -> bool | None: ...
    def manual(self) -> bool | None: ...
    def switch(self, enable: bool) -> bool: ...


def text(path: Path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return None


def manual_preference(directory: Path, uid: int) -> bool | None:
    """Read only OFC's boolean. Treat missing or untrusted state as unknown."""
    if not directory.is_absolute() or ".." in directory.parts:
        return None
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    fd = None
    try:
        for part in directory.parts:
            child = os.open(part, flags | os.O_DIRECTORY, dir_fd=fd)
            if fd is not None:
                os.close(fd)
            fd = child
        child = os.open("config.json", flags, dir_fd=fd)
        os.close(fd)
        fd = child
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != uid or st.st_nlink != 1
                or not 0 < st.st_size <= 32768):
            return None
        raw = os.read(fd, 32769)
        if len(raw) != st.st_size:
            return None
        value = json.loads(raw)["cooler_booster"]
        return value if type(value) is bool else None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    finally:
        if fd is not None:
            os.close(fd)


def cpu_package(thermal: Path) -> int | None:
    zones = [p for p in thermal.glob("thermal_zone*") if text(p / "type") == "x86_pkg_temp"]
    if len(zones) != 1:
        return None
    value = text(zones[0] / "temp")
    if value and len(value) <= 6 and value.isdecimal() and 0 < int(value) < 128000:
        return int(value)
    return None


class Nvidia:
    # Trusted distro paths. Never search the working directory or invoke a shell.
    libraries = ("/usr/lib/libnvidia-ml.so.1", "/usr/lib/x86_64-linux-gnu/libnvidia-ml.so.1")

    def __init__(self, pci: Path):
        self.pci = pci
        self.lib = None

    def matches(self):
        return text(self.pci / "vendor") == "0x10de" and text(self.pci / "device") == "0x28a1"

    def load(self):
        for path in self.libraries:
            try:
                lib = c.CDLL(path)
                lib.nvmlInit_v2.argtypes = []
                lib.nvmlShutdown.argtypes = []
                lib.nvmlDeviceGetHandleByPciBusId_v2.argtypes = [c.c_char_p, c.POINTER(c.c_void_p)]
                lib.nvmlDeviceGetTemperature.argtypes = [c.c_void_p, c.c_uint, c.POINTER(c.c_uint)]
                return lib
            except (OSError, AttributeError):
                continue
        return None

    def read(self) -> int | None:
        # Do not request an NVML sample from a sleeping card.
        if text(self.pci / "power/runtime_status") != "active" or not self.matches():
            return None
        try:
            if self.lib is None:
                self.lib = self.load()
            lib = self.lib
            if lib is None or lib.nvmlInit_v2() != 0:
                return None
            try:
                handle, temp = c.c_void_p(), c.c_uint()
                if lib.nvmlDeviceGetHandleByPciBusId_v2(self.pci.name.encode("ascii"), c.byref(handle)):
                    return None
                if handle.value and not lib.nvmlDeviceGetTemperature(handle, 0, c.byref(temp)):
                    if 0 < temp.value < 128:
                        return temp.value * 1000
            finally:
                lib.nvmlShutdown()
        except (OSError, AttributeError, c.ArgumentError):
            self.lib = None
        return None


class GF63:
    """Thin GF63 12VE with the verified MSI-EC firmware and NVIDIA PCI identity."""
    name = "msi-gf63-12ve"
    sys = Path("/sys")
    switch_path = sys / "devices/platform/msi-ec/cooler_boost"

    def __init__(self, ofc: Path, uid: int):
        self.ofc, self.uid = ofc, uid
        self.gpu = Nvidia(self.sys / "bus/pci/devices/0000:01:00.0")

    def matches(self):
        dmi = self.sys / "devices/virtual/dmi/id"
        ec = self.sys / "devices/platform/msi-ec"
        try:
            return (text(dmi / "product_name") == "Thin GF63 12VE"
                    and text(dmi / "board_name") == "MS-16R8"
                    and text(ec / "fw_version") == "16R8IMS1.107"
                    and (ec / "driver").resolve(strict=True) == self.sys / "bus/platform/drivers/msi-ec"
                    and self.switch_path == ec / "cooler_boost"
                    and self.switch_path.resolve(strict=True) == self.switch_path
                    and self.gpu.matches())
        except (OSError, RuntimeError):
            return False

    def read(self):
        return cpu_package(self.sys / "class/thermal"), self.gpu.read()

    def state(self):
        return {"on": True, "off": False}.get(text(self.switch_path))

    def manual(self):
        return manual_preference(self.ofc, self.uid)

    def switch(self, enable):
        if type(enable) is not bool or not self.matches() or self.state() is not (not enable):
            return False
        if not enable and self.manual() is not False:
            return False
        try:
            with self.switch_path.open("w", encoding="ascii") as stream:
                stream.write("on\n" if enable else "off\n")
        except OSError as exc:
            print("Boost write failed", exc.errno, flush=True)
            return False
        if self.state() is not enable:
            print("Boost readback mismatch", flush=True)
            return False
        print("Enabled boost" if enable else "Released automatic boost", flush=True)
        return True


# Each adapter requires its own matching systemd sandbox. Never guess a fallback.
ADAPTERS = (GF63,)


def select(ofc: Path, uid: int) -> Adapter | None:
    found = [device for cls in ADAPTERS if (device := cls(ofc, uid)).matches()]
    return found[0] if len(found) == 1 else None
