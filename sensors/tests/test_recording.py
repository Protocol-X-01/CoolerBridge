import csv
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from ofc.__main__ import Recording


class RecordingTest(TestCase):
    def test_samples_are_private_and_visible_before_close(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "samples"
            with closing(Recording(root)) as log:
                log.write({"gpu_core": 59, "gpu_ec": 61})
                log.write({"gpu_core": None, "gpu_ec": 60})
                path = Path(log.file.name)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                with path.open() as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual([r["gpu_core"] for r in rows], ["59", ""])
                self.assertEqual([r["gpu_ec"] for r in rows], ["61", "60"])
                self.assertTrue(all(r["utc"].endswith("+00:00") for r in rows))
            with closing(Recording(root)) as other:
                self.assertNotEqual(other.file.name, str(path))
