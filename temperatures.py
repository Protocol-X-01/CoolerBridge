"""Local settings for the installed system service. No hardware access."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import stat
import tempfile

from policy import DEFAULTS, HOLD, Temperatures

SETTINGS = Path("/etc/coolerbridge.json")


def describe(limits):
    return (f"Boost at CPU ≥ {limits.cpu}°C or GPU ≥ {limits.gpu}°C. "
            f"Release after both stay ≤ {limits.release}°C for {HOLD} seconds.")


def _fields(pairs):
    data = dict(pairs)
    if len(pairs) != 3 or data.keys() != asdict(DEFAULTS).keys():
        raise ValueError("Expected exactly cpu, gpu and release.")
    return data


def load():
    try:
        fd = os.open(SETTINGS, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return DEFAULTS
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
                or info.st_nlink != 1 or not 0 < info.st_size <= 512):
            raise ValueError("Expected a small root-owned settings file without shared write access.")
        raw = os.read(fd, 513)
        if len(raw) != info.st_size:
            raise ValueError("Incomplete settings file.")
        data = json.loads(raw.decode("ascii"), object_pairs_hook=_fields)
        if type(data) is not dict:
            raise ValueError("Expected a settings object.")
        return Temperatures(**data)
    finally:
        os.close(fd)


def save(limits):
    """Write only numeric fields. Readers always see a complete policy."""
    content = json.dumps(asdict(limits), indent=2) + "\n"
    with tempfile.NamedTemporaryFile(dir=SETTINGS.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(content.encode("ascii"))
            tmp.flush()
            os.fchmod(tmp.fileno(), 0o644)
            os.fsync(tmp.fileno())
            os.replace(name, SETTINGS)
        finally:
            name.unlink(missing_ok=True)


def choose(current):
    print("Recommended GF63 defaults")
    print(describe(DEFAULTS))
    print("Use whole degrees Celsius. Press Enter to keep each current value.")
    while True:
        try:
            def ask(label, value):
                answer = input(f"{label} [{value}]  ").strip()
                return int(answer) if answer else value
            return Temperatures(ask("CPU boost", current.cpu), ask("GPU boost", current.gpu),
                                ask("Release below both triggers", current.release))
        except ValueError:
            print("Use whole numbers from 1 to 95. Release must be lower than both triggers.")
