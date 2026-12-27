"""GF63 monitor. Never writes to sysfs or the embedded controller."""
import argparse
import csv
import json
import os
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .telemetry import Sensors


class Recording:
    def __init__(self, directory):
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.file = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=directory, delete=False,
            prefix=datetime.now(timezone.utc).strftime("gf63-%Y%m%dT%H%M%SZ-"),
            suffix=".csv")
        self.writer = None

    def write(self, sample):
        if self.writer is None:
            self.writer = csv.DictWriter(self.file, fieldnames=["utc", *sample])
            self.writer.writeheader()
        self.writer.writerow(dict(utc=datetime.now(timezone.utc).isoformat(), **sample))
        self.file.flush()
        os.fdatasync(self.file.fileno())

    def close(self):
        self.file.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Print one JSON sample and exit")
    args = parser.parse_args()
    with closing(Sensors()) as sensors:
        if args.once:
            print(json.dumps(sensors.sample()))
            return 0
        from .widgets import run
        return run(sensors, lambda: Recording(Path.home() / ".local/state/gf63-sensors"))


if __name__ == "__main__":
    raise SystemExit(main())
