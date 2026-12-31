"""Read-only status by default. Monitoring is reserved for the installed service."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from adapters import Adapter, select
from policy import Control, DEFAULTS, HOLD, Temperatures
from temperatures import SETTINGS, choose, describe, load, save


def now():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def installed_admin():
    return (os.geteuid() == 0 and sys.flags.isolated and sys.flags.no_site
            and ROOT == Path("/usr/local/libexec/coolerbridge"))


def refresh(control):
    try:
        control.configure(load())
    except (OSError, ValueError):
        control.gap()
        return False
    return True


def apply_switch(device, limits, enable):
    # If settings changed while we were sampling, start a fresh hold next time.
    if not enable:
        try:
            if load() != limits:
                return False
        except (OSError, ValueError):
            return False
    return device.switch(enable)


# The installed unit creates this directory with mode 0700, owned by root.
SOCKET = Path("/run/coolerbridge/control.sock")


def request_mode(mode):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as client:
        client.settimeout(5)
        client.connect(str(SOCKET))
        client.sendall(mode.encode())
        reply = client.recv(256).decode()
        if not reply.startswith("OK "):
            raise SystemExit(reply or "Mode unconfirmed. Check the running service.")
        print(reply[3:])


def change_mode(mode, control, device):
    if mode in (b"off", b"on"):
        if not device.matches():
            return "Hardware identity changed."
        boost = device.state()
        if boost is None:
            return "Switch unavailable. Mode unchanged."
        enable = mode == b"on"
        if boost != enable and not device.switch(enable):
            return "Cannot change boost. Check manual control and switch. Mode unchanged."
        control.owned = enable and device.manual() is False
        control.gap()
        control.mode = mode.decode()
    elif mode == b"auto":
        control.mode = "auto"
    elif mode != b"status":
        return "Unknown mode."
    return "OK " + control.mode.title()


def monitor(device: Adapter):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
        SOCKET.unlink(missing_ok=True)
        server.bind(str(SOCKET))
        server.listen(4)
        sample_loop(device, server)


def sample_loop(device, server):
    control = Control()
    previous = None
    reported = None
    while True:
        start = now()
        if not device.matches():
            raise SystemExit("Hardware identity changed")
        valid = refresh(control)
        if (control.limits, valid) != reported:
            reported = (control.limits, valid)
            print(describe(control.limits))
            if not valid:
                print(f"Check {SETTINGS}. Keeping the last triggers and blocking automatic release.")
        package, core = device.read()
        boost, override = device.state(), device.manual()
        if not valid and override is False:
            override = None
        health = (package is not None, core is not None, boost, override, control.owned)
        if health != previous:
            print("cpu_mC", package, "gpu_mC", core, "boost", boost,
                  "manual", override, "automatic", control.owned)
            previous = health
        t = now()
        if t - start > 1.5:
            control.gap()
        else:
            control.step(t, package, core, boost, override,
                         lambda enable: apply_switch(device, control.limits, enable))
        server.settimeout(max(.1, .5 - (now() - start)))
        try:
            conn, _ = server.accept()
            with conn:
                conn.settimeout(.1)
                reply = change_mode(conn.recv(32), control, device)
                print("Mode request", reply)
                conn.sendall(reply.encode())
        except (TimeoutError, ConnectionError):
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--mode", choices=("on", "off", "auto", "status"),
                       help="control the running service until restart")
    modes.add_argument("--check", action="store_true", help="print read-only status")
    modes.add_argument("--monitor", type=int, metavar="OFC_UID", help="system service only")
    modes.add_argument("--settings", action="store_true", help="show saved temperatures")
    modes.add_argument("--configure", action="store_true", help="pick temperatures interactively")
    modes.add_argument("--reset", action="store_true", help="restore recommended GF63 temperatures")
    modes.add_argument("--set", nargs=3, type=int, metavar=("CPU", "GPU", "RELEASE"),
                       help="set all three temperatures in whole degrees Celsius")
    parser.add_argument("--preview", action="store_true", help="try a change without saving")
    args = parser.parse_args()
    change = args.configure or args.reset or args.set is not None
    if args.preview and not change:
        parser.error("Use --preview with --configure, --reset or --set.")
    if args.mode:
        if not installed_admin():
            parser.error("Use sudo with the installed coolerbridge command.")
        try:
            request_mode(args.mode)
        except OSError as exc:
            parser.error(f"Mode unconfirmed. Check coolerbridge.service (1.1+). {exc}")
        return
    if change or args.settings:
        try:
            if args.settings:
                print(describe(load()))
                return
            if args.reset:
                limits = DEFAULTS
            elif args.configure:
                limits = choose(load())
            else:
                limits = Temperatures(*args.set)
            print(describe(limits))
            if args.preview:
                print("Preview only. Nothing saved.")
                return
            if not installed_admin():
                parser.error("Use sudo with the installed coolerbridge command, or add --preview.")
            if args.configure and input("Save these settings? [y/N] ").strip().lower() not in ("y","yes"):
                print("Nothing saved.")
                return
            save(limits)
            print(f"Saved to {SETTINGS}. A running CoolerBridge service reads it on the next sample.")
        except (KeyboardInterrupt, EOFError):
            raise SystemExit("Cancelled.")
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        return
    running = args.monitor is not None
    if running:
        if (not installed_admin() or args.monitor <= 0
                or os.getenv("RUNTIME_DIRECTORY") != "/run/coolerbridge"):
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
        try:
            limits = load()
        except (OSError, ValueError) as exc:
            parser.error(f"Check {SETTINGS}. {exc}")
        cpu, gpu = device.read()
        print(json.dumps(dict(adapter=device.name, cpu_mC=cpu, gpu_mC=gpu,
                              boost=device.state(), manual=device.manual(),
                              hot_mC=limits.cpu*1000 if limits.cpu == limits.gpu else None,
                              cpu_hot_mC=limits.cpu*1000, gpu_hot_mC=limits.gpu*1000,
                              cool_mC=limits.release*1000, hold_s=HOLD)))


if __name__ == "__main__":
    main()
