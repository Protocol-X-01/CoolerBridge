"""Read-only status by default. Monitoring is reserved for the installed service."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from adapters import Adapter, select
from policy import Control, HOT, COOL, HOLD


def now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def monitor(device: Adapter):
    control = Control()
    previous = None
    print(f"Either >= {HOT / 1000:g} C on, both <= {COOL / 1000:g} C for {HOLD}s to release.")
    while True:
        start = now()
        if not device.matches():
            raise SystemExit("Hardware identity changed")
        package, core = device.read()
        boost, override = device.state(), device.manual()
        health = (package is not None, core is not None, boost, override, control.owned)
        if health != previous:
            print("cpu_mC", package, "gpu_mC", core, "boost", boost,
                  "manual", override, "automatic", control.owned)
            previous = health
        t = now()
        if t - start > 1.5:
            control.gap()
        else:
            control.step(t, package, core, boost, override, device.switch)
        time.sleep(max(.1, .5 - (now() - start)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="print read-only status")
    modes.add_argument("--monitor", type=int, metavar="OFC_UID", help="system service only")
    args = parser.parse_args()
    running = args.monitor is not None
    if running:
        if (os.geteuid() or not sys.flags.isolated or not sys.flags.no_site
                or ROOT != Path("/usr/local/libexec/coolerbridge")
                or args.monitor <= 0 or os.getenv("RUNTIME_DIRECTORY") != "/run/coolerbridge"):
            parser.error("Use the installed systemd service")
        directory, uid = Path("/run/coolerbridge/ofc"), args.monitor
    else:
        directory, uid = Path.home() / ".config/openfreezecenter", os.getuid()
    device = select(directory, uid)
    if device is None:
        raise SystemExit("No unique supported adapter. Check DMI, firmware, PCI and driver.")
    if running:
        if not os.access(device.switch_path, os.W_OK) or device.state() is None:
            raise SystemExit("Boost switch unavailable")
        monitor(device)
    else:
        cpu, gpu = device.read()
        print(json.dumps(dict(adapter=device.name, cpu_mC=cpu, gpu_mC=gpu,
                              boost=device.state(), manual=device.manual(),
                              hot_mC=HOT, cool_mC=COOL, hold_s=HOLD)))


if __name__ == "__main__":
    main()
