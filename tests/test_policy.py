"""Exercise the policy with a simulated switch and boot clock."""

import unittest

from policy import COOL, HOLD, HOT, Control


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.control = Control()
        self.t = 0.0
        self.switch = False
        self.requests = []

    def sample(self, package=60_000, core=60_000, override=False, dt=0.5, ok=True):
        self.t += dt

        def write(enable):
            self.requests.append(enable)
            if ok is True:
                self.switch = enable
            return ok

        self.control.step(self.t, package, core, self.switch, override, write)

    def cool(self, samples=91):
        # The first cool reading starts the interval. 90 more cover 45 s.
        for _ in range(samples):
            self.sample()

    def test_limits(self):
        self.assertEqual((HOT, COOL, HOLD), (95_000, 60_000, 45))

    def test_package_alone(self):
        self.sample(94_999, 94_999)
        self.assertEqual(self.requests, [])
        self.sample(95_000, None)
        self.assertEqual(self.requests, [True])

    def test_gpu_late_at_boot_requires_a_full_cooldown_after_recovery(self):
        self.sample(95_000, None)
        for _ in range(120):
            self.sample(39_000, None)
        self.assertTrue(self.control.owned)
        self.assertIsNone(self.control.since)
        self.cool(90)
        self.assertEqual(self.requests, [True])
        self.sample()
        self.assertEqual(self.requests, [True, False])

    def test_core_alone(self):
        self.sample(None, 95_000)
        self.assertEqual(self.requests, [True])

    def test_bad_sensor_cannot_trigger_or_count_as_cool(self):
        bad = (None, 0, -1, 128_000, True, '95000', 1.5, float('nan'), float('inf'))
        for value in bad:
            self.sample(value, value)
        self.assertEqual(self.requests, [])
        self.sample(95_000, 128_000)
        for value in bad:
            self.cool(90)
            self.sample(value, 40_000)
            self.assertIsNone(self.control.since)
        self.assertEqual(self.requests, [True])

    def test_two_cool_sensors_for_exactly_45_seconds(self):
        self.sample(95_000)
        self.cool(90)
        self.assertTrue(self.switch)
        self.sample()
        self.assertEqual(self.requests, [True, False])
        self.assertFalse(self.control.owned)

    def test_elapsed_time_instead_of_sample_count(self):
        self.sample(95_000)
        self.sample()
        for _ in range(160):
            self.sample(dt=0.25)
        self.assertTrue(self.switch)
        self.sample(dt=2)
        self.sample(dt=2)
        self.sample(dt=1)
        self.assertFalse(self.switch)

    def test_warm_missing_or_uncertain_manual_intent_restarts_hold(self):
        self.sample(97_000)
        for values in (
            (60_001, 20_000), (10_000, 60_001), (None, 45_000),
            (45_000, None), (50_000, 50_000, None), (50_000, 50_000, 0),
        ):
            self.cool(90)
            self.sample(*values)
            self.assertIsNone(self.control.since)
            self.assertEqual(self.requests, [True])
        self.cool()
        self.assertEqual(self.requests, [True, False])

    def test_existing_manual_boost(self):
        self.switch = True
        self.sample(96_000)
        self.cool(400)
        self.assertEqual(self.requests, [])

    def test_manual_adoption(self):
        self.sample(96_000)
        self.cool(80)
        self.sample(override=True)
        self.cool(100)
        self.assertFalse(self.control.owned)
        self.assertEqual(self.requests, [True])

    def test_manual_requested_during_activation(self):
        self.sample(95_000, override=True)
        self.cool()
        self.assertEqual(self.requests, [True])
        self.assertFalse(self.control.owned)

    def test_repeated_heat(self):
        for _ in range(150):
            self.sample(97_000, 72_000)
        self.assertEqual(self.requests, [True])

    def test_manual_off(self):
        self.sample(95_000)
        self.switch = False
        self.cool()
        self.assertFalse(self.control.owned)
        self.sample(95_000)
        self.assertEqual(self.requests, [True, True])

    def test_failed_enable_does_not_claim_later_manual_boost(self):
        self.sample(95_000, ok=False)
        self.switch = True
        self.cool(100)
        self.assertEqual(self.requests, [True])

    def test_failed_release_requires_new_hold(self):
        self.sample(95_000)
        self.cool(90)
        self.sample(ok=False)
        self.assertTrue(self.control.owned)
        self.cool(90)
        self.assertEqual(self.requests, [True, False])
        self.sample()
        self.assertEqual(self.requests, [True, False, False])
        self.assertFalse(self.control.owned)

    def test_resume_gap_or_clock_discontinuity(self):
        self.sample(core=95_000)
        for dt in (60, 2.125, 0, -0.5):
            self.cool(88)
            self.sample(dt=dt)
            self.assertEqual(self.control.since, self.t)
            self.assertTrue(self.switch)
        self.cool(90)
        self.assertFalse(self.switch)

    def test_unusable_clock_cannot_release(self):
        self.sample(95_000)
        for t in (float('inf'), float('nan'), -1, None):
            self.cool(90)
            self.control.step(t, 45_000, 45_000, True, False, self.fail)
            self.assertIsNone(self.control.since)
        self.cool()
        self.assertFalse(self.switch)

    def test_long_sample_explicit_gap(self):
        self.sample(95_000)
        self.cool(90)
        self.control.gap()
        self.assertIsNone(self.control.since)
        self.cool(90)
        self.assertTrue(self.switch)
        self.sample()
        self.assertFalse(self.switch)

    def test_unknown_switch_loses_ownership(self):
        self.switch = None
        self.sample(95_000)
        self.assertEqual(self.requests, [])
        self.switch = False
        self.sample(95_000)
        self.cool(90)
        self.switch = None
        self.sample()
        self.switch = True
        self.cool()
        self.assertFalse(self.control.owned)
        self.assertEqual(self.requests, [True])

    def test_restart_does_not_reclaim_ownership(self):
        self.sample(95_000)
        self.control = Control()
        self.cool()
        self.assertEqual(self.requests, [True])


if __name__ == '__main__':
    unittest.main()
