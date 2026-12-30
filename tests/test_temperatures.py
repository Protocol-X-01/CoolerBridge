"""Exercise the installed policy without opening a device or system settings."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import coolerbridge
from policy import Control, DEFAULTS, Temperatures
import temperatures


class Thresholds(unittest.TestCase):
    def test_separate_triggers_and_unknown_sensor(self):
        for cpu, gpu, expected in ((89_999,79_999,False), (90_000,None,True),
                                   (None,80_000,True), (90_000,80_000,True)):
            with self.subTest(cpu=cpu, gpu=gpu):
                requests = []
                control = Control(Temperatures(90,80,55))
                control.step(0,cpu,gpu,False,False,requests.append)
                self.assertEqual(requests, [True] if expected else [])

    def test_invalid_limits(self):
        for values in ((96,90,55), (90,96,55), (60,88,60), (95,60,61),
                       (95,95,0), (95,95,True), (90.0,80,55), ('90',80,55)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                Temperatures(*values)

    def test_reload_preserves_ownership_but_restarts_hold(self):
        requests = []
        def write(enable):
            requests.append(enable)
            return True
        control = Control()
        control.step(0,95_000,None,False,False,write)
        for t in range(1,46):
            control.step(t,50_000,50_000,True,False,write)
        custom = Temperatures(85,80,55)
        control.configure(custom)
        self.assertTrue(control.owned)
        self.assertIsNone(control.since)
        control.step(46,55_000,55_001,True,False,write)
        self.assertIsNone(control.since)
        for t in range(47,92):
            control.configure(custom)
            control.step(t,55_000,55_000,True,False,write)
        self.assertEqual(requests,[True])
        control.step(92,55_000,55_000,True,False,write)
        self.assertEqual(requests,[True,False])

    def test_reload_never_claims_manual_boost(self):
        control = Control()
        control.step(0,95_000,None,False,False,lambda enabled: True)
        control.step(1,40_000,40_000,True,True,self.fail)
        control.configure(Temperatures(90,80,55))
        for t in range(2,100):
            control.step(t,40_000,40_000,True,False,self.fail)
        self.assertFalse(control.owned)

    def test_settings_change_between_sample_and_release(self):
        device = Mock()
        with patch.object(coolerbridge, 'load', return_value=Temperatures(85, 80, 55)):
            self.assertFalse(coolerbridge.apply_switch(device, DEFAULTS, False))
        with patch.object(coolerbridge, 'load', side_effect=OSError):
            self.assertFalse(coolerbridge.apply_switch(device, DEFAULTS, False))
            device.switch.assert_not_called()
            coolerbridge.apply_switch(device, DEFAULTS, True)
            device.switch.assert_called_once_with(True)

    def test_bad_reload_retains_triggers_and_discards_cool_time(self):
        control = Control(Temperatures(85,75,50))
        control.step(0,90_000,None,False,False,lambda enabled: True)
        control.step(1,40_000,40_000,True,False,self.fail)
        with patch.object(coolerbridge, 'load', side_effect=ValueError):
            self.assertFalse(coolerbridge.refresh(control))
        self.assertIsNone(control.since)
        self.assertEqual(control.limits.gpu,75)
        self.assertTrue(control.owned)


class Settings(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'settings.json'
        patcher = patch.object(temperatures, 'SETTINGS', self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def load_as_owner(self):
        real = os.fstat
        def as_root(fd):
            fields = list(real(fd))
            fields[4] = 0
            return os.stat_result(fields)
        with patch.object(os,'fstat',as_root):
            return temperatures.load()

    def test_defaults_and_round_trip(self):
        self.assertEqual(temperatures.load(), DEFAULTS)
        custom = Temperatures(85,75,50)
        temperatures.save(custom)
        self.assertEqual(self.load_as_owner(),custom)
        if os.getuid():
            with self.assertRaises(ValueError):
                temperatures.load()
        self.path.chmod(0o666)
        with self.assertRaises(ValueError):
            self.load_as_owner()

    def test_no_links_or_special_files(self):
        self.path.symlink_to('nothing')
        with self.assertRaises(OSError):
            temperatures.load()
        self.path.unlink()
        os.mkfifo(self.path)
        with self.assertRaises(ValueError):
            self.load_as_owner()

    def test_reject_unknown_missing_duplicate_or_truncated_fields(self):
        for raw in ('', '{}','[]','{"cpu":88,"gpu":80}', 'x'*513,
                    '{"cpu":90,"cpu":80,"gpu":75,"release":50}',
                    '{"cpu":95,"gpu":75,"release":45,"hold":0}',
                    '{"cpu":95,"gpu":75,"release":true}'):
            self.path.write_text(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.load_as_owner()

    def test_failed_replace_preserves_previous_bytes(self):
        temperatures.save(DEFAULTS)
        original = self.path.read_bytes()
        with patch.object(os,'replace',side_effect=OSError), self.assertRaises(OSError):
            temperatures.save(Temperatures(91,85,55))
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(list(self.path.parent.iterdir()),[self.path])

    def test_preview_and_cancellation(self):
        for preview,answers in ((True,['','','']), (False,['88','77','50','n'])):
            args = ['coolerbridge','--configure'] + (['--preview'] if preview else [])
            with patch.object(sys,'argv',args), patch('builtins.input',side_effect=answers), \
                 patch.object(coolerbridge,'installed_admin',return_value=not preview), \
                 patch.object(coolerbridge,'select',side_effect=self.fail), redirect_stdout(StringIO()):
                coolerbridge.main()
            self.assertFalse(self.path.exists())

    def test_uninstalled_copy_cannot_write(self):
        with patch.object(sys,'argv',['coolerbridge','--reset']), \
             patch.object(coolerbridge,'installed_admin',return_value=False), \
             redirect_stdout(StringIO()), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            coolerbridge.main()
        self.assertFalse(self.path.exists())
