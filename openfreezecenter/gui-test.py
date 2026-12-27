import gi,sys,os
from unittest.mock import patch, Mock, mock_open
gi.require_version("Gtk","4.0")
gi.require_version("Adw","1")
from gi.repository import Adw,GLib
sys.path.insert(0,sys.argv[1])
from ofc import window,config,power,ec,profiles
for preset in config.PROFILE_ORDER:
    for manual in (True,False):
        conf=config.Config(profile=preset,cooler_booster=manual)
        fake=Mock()
        profiles.apply_profile(fake,conf)
        assert fake.write_many.call_args.args[0]==profiles.profile_writes(conf)+([profiles.cooler_booster_write(conf,True)] if manual else [])
        for val in (True,False):
            profiles.apply_cooler_booster(fake,conf,val)
            assert fake.write_many.call_args.args[0]==[profiles.cooler_booster_write(conf,val)]
for text, expected in [('on\n','on'),('off\n','off'),('','unknown')]:
    with patch('builtins.open',mock_open(read_data=text)):
        assert window._live_boost()==expected
with patch('builtins.open',side_effect=OSError()):
    assert window._live_boost()=='unknown'
app=Adw.Application(application_id='local.gf63.ConflictCheck')
result=[]
class Recorder(ec.SimulatedController):
    def __init__(self):
        super().__init__()
        self.writes=[]
    def write_u8(self,address,value):
        self.writes.append((address,value))
        super().write_u8(address,value)
controller=Recorder()
conf=config.Config(fan_rpm_asked=True,profile='advanced',cooler_booster=False)
address=conf.hardware.cooler_booster_address
def activate(app):
    controller.write_u8(address,conf.hardware.cooler_booster_on)
    controller.writes=[]
    main=window.MainWindow(app,controller,power.PowerMeters.simulated())
    main.present()
    def finish():
        try:
            print('GUI startup writes',controller.writes,flush=True)
            assert main.monitor is not None and main.monitor.latest is not None
            assert main.booster_row.get_active()==False
            assert main.booster_row.get_title()=='Manual Cooler Boost'
            assert all(x!=address for x,v in controller.writes)
            assert controller.snapshot()[address]==conf.hardware.cooler_booster_on
            main._persist_and_apply()
            assert all(x!=address for x,v in controller.writes)
            assert controller.snapshot()[address]==conf.hardware.cooler_booster_on
            main.booster_row.set_active(True)
            main.booster_row.set_active(False)
            assert [pair for pair in controller.writes if pair[0]==address]==[profiles.cooler_booster_write(conf,v) for v in (True,False)]
            print('Simulated startup and profile preserved existing boost. Manual on/off both passed.')
            result.append(True)
        finally:
            main.close()
            app.quit()
        return False
    GLib.timeout_add(1400,finish)
app.connect('activate',activate)
with patch.object(config,'load',return_value=conf),patch.object(config,'save'),patch.object(window,'_live_boost',return_value='on'):
    app.run([])
assert result==[True]
