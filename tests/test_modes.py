import unittest
from unittest.mock import Mock
from coolerbridge import change_mode
from policy import Control


class ModeTests(unittest.TestCase):
    def test_hot_override_and_resume(self):
        control = Control()
        device = Mock()
        device.state.return_value = True
        device.switch.return_value = True
        control.step(0, 96000, 60000, False, False, device.switch)
        control.step(1, 50000, 50000, True, False, device.switch)
        self.assertTrue(control.owned)
        self.assertTrue(change_mode(b"off", control, device).startswith("OK"))
        device.switch.assert_called_with(False)
        self.assertFalse(control.owned)
        self.assertIsNone(control.since)
        device.switch.reset_mock()
        for t in range(2, 100):
            control.step(t, 96000, 97000, False, False, device.switch)
        device.switch.assert_not_called()
        self.assertIn("Off", change_mode(b"status", control, device))
        self.assertIn("Auto", change_mode(b"auto", control, device))
        control.step(100, 96000, 97000, False, False, device.switch)
        device.switch.assert_called_once_with(True)

    def test_explicit_off_rechecks_preexisting_boost(self):
        control = Control()
        device = Mock()
        device.state.return_value = True
        device.switch.return_value = False
        self.assertFalse(change_mode(b"off", control, device).startswith("OK"))
        self.assertEqual(control.mode, "auto")
        device.switch.return_value = True
        self.assertIn("Off", change_mode(b"off", control, device))
        device.state.return_value = False
        device.switch.reset_mock()
        self.assertIn("Off", change_mode(b"off", control, device))
        device.switch.assert_not_called()

    def test_on_returns_to_normal_cooldown(self):
        control = Control()
        device = Mock()
        device.state.return_value = False
        device.manual.return_value = False
        device.switch.return_value = True
        self.assertIn("On", change_mode(b"on", control, device))
        device.switch.assert_called_once_with(True)
        for t in range(60):
            control.step(t, 40000, 40000, True, False, device.switch)
        device.switch.assert_called_once_with(True)
        change_mode(b"auto", control, device)
        for t in range(60, 106):
            control.step(t, 40000, 40000, True, False, device.switch)
        device.switch.assert_called_with(False)
