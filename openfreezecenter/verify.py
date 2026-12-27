import sys,os,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import gi
gi.require_version("Gtk","4.0")
gi.require_version("Adw","1")
sys.path.insert(0,sys.argv.pop(1))
from ofc import config, ec, profiles, monitor, power, window
class TestGF63(unittest.TestCase):
    def test_profile(self):
        fake=Mock()
        for mode in config.PROFILE_ORDER:
            for boost in (True,False):
                conf=config.Config(profile=mode,cooler_booster=boost)
                profiles.apply_profile(fake,conf)
                pairs=fake.write_many.call_args.args[0]
                self.assertEqual(len(pairs),15+int(boost))
                self.assertEqual({a for a,v in pairs}, {0xd4,*range(0x72,0x79),*range(0x8a,0x91)} | ({0x98} if boost else set()))
                with patch('builtins.open',unittest.mock.mock_open()) as stream:
                    ec.EmbeddedController('/nonexistent').write_many(pairs)
                    self.assertEqual(stream.return_value.write.call_count,15+int(boost))
    def test_fail_closed(self):
        with patch('builtins.open') as handle:
            for a,v in [(0xe4,228),(0xe3,195),(0xd7,228),(0xf4,140),(0xef,228),(0x68,50),(0x80,62),(0x98,128),(0xd4,140),(0x72,151)]:
                with self.assertRaises(ec.ECError): ec.EmbeddedController().write_many([(0x98,2),(a,v)])
                with self.assertRaises(ec.ECError): ec.EmbeddedController().write_u8(a,v)
            handle.assert_not_called()
    def test_startup(self):
        conf=config.Config(fan_rpm_asked=True)
        fake=Mock()
        with patch.object(window,'Monitor'),patch.object(window,'SensorGraph'):
            window.MainWindow._activate_config(fake,conf)
        self.assertEqual(fake.controller.write_many.call_count,1)
        self.assertNotIn(0xe4,[a for a,v in fake.controller.write_many.call_args.args[0]])
    def test_nvml(self):
        source=Mock()
        data=bytearray(256)
        data[0x80],data[0x68]=61,56
        source.snapshot.return_value=bytes(data)
        meters=power.PowerMeters(gpu=Mock())
        meters.gpu.sample.side_effect=[(59,4.5),(None,None)]
        poll=monitor.Monitor(source,config.Config(),meters=meters)
        poll._tick()
        self.assertEqual((poll.latest.cpu_temp,poll.latest.gpu_temp,poll.latest.gpu_watts),(56,59,4.5))
        poll._tick()
        self.assertIsNone(poll.latest.gpu_temp)
        self.assertEqual(list(poll.gpu_history),[59,None])
        self.assertEqual((poll.gpu_min,poll.gpu_max),(59,59))
    def test_simulated(self):
        poll=monitor.Monitor(ec.SimulatedController(),config.Config(),meters=power.PowerMeters.simulated())
        poll._tick()
        self.assertGreater(poll.latest.gpu_temp,0)
if __name__=="__main__":unittest.main()
