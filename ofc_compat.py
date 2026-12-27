"""Build a small, auditable compatibility patch for known OpenFreezeCenter 7 sources.

Running this command only stages copies. It never edits the installed application.
"""
from hashlib import sha256
from pathlib import Path
import sys

HASHES = {
    "profiles.py": (
        "33c6ac98ffe283211a3143e7f41543395a05aff044a0c64a0af2ad7d42528ee0",
        "ac54ddcca6df6f9436d8527f34ffed6948842bfac8680240357c42dbb255cba1",
    ),
    "window.py": (
        "4f75d5a136db001592df3c3e07fd7eb44953a3a9d31e1c00ceeab9939bd383c0",
        "bdb8989a9c0d6fe3378ec73a8cbb817d85926950d6929c27a81a1728905ad9cc",
    ),
}

STATUS = '''
def _live_boost():
    try:
        with open("/sys/devices/platform/msi-ec/cooler_boost", encoding="ascii") as state:
            return {"on": "on", "off": "off"}.get(state.read().strip(), "unknown")
    except (OSError, UnicodeError):
        return "unknown"


'''


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Unexpected source layout")
    return text.replace(old, new)


def patch(sources: dict[str, bytes]) -> dict[str, bytes]:
    versions = {hashes.index(sha256(sources[key]).hexdigest()) for key, hashes in HASHES.items()}
    if len(versions) != 1:
        raise ValueError("Mixed OpenFreezeCenter versions")
    profiles = sources["profiles.py"].decode()
    profiles = once(profiles, "Write the profile, its curve, and the cooler booster state to the EC.",
                    "Apply the curve and respect the live automatic boost.")
    profiles = once(profiles, "    writes.append(cooler_booster_write(config, config.cooler_booster))",
                    "    # Only the manual switch may explicitly turn boost off.\n"
                    "    if config.cooler_booster:\n"
                    "        writes.append(cooler_booster_write(config, True))")
    window = sources["window.py"].decode()
    window = once(window, "class ReadingsTable(", STATUS + "class ReadingsTable(")
    window = once(window, 'title="Cooler Booster",', 'title="Manual Cooler Boost",')
    window = once(window, "Run both fans flat out, whatever the profile says",
                  "Keep boost on manually. The header shows the live switch.")
    window = once(window, "{'on' if config.cooler_booster else 'off'}", "{_live_boost()}")
    result = {"profiles.py": profiles.encode(), "window.py": window.encode()}
    for key, data in result.items():
        compile(data, key, "exec")
    return result


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 -IBS ofc_compat.py OFC_DIRECTORY NEW_DIRECTORY")
    src, dst = map(Path, sys.argv[1:])
    output = patch({key: (src / key).read_bytes() for key in HASHES})
    dst.mkdir(mode=0o700)
    for name, content in output.items():
        (dst / name).write_bytes(content)
        print(sha256(content).hexdigest(), name)
