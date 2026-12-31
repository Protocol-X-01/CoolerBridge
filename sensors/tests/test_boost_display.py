"""Live boost checks. The optional GTK smoke test uses an isolated Xvfb session."""

import csv
import io
import json
import os
import sys
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch

from ofc import telemetry
from ofc.__main__ import Recording, main


class SwitchTests(unittest.TestCase):
    def test_fast_read_only_uses_switch(self):
        with patch.object(telemetry, "_read_text", side_effect=["off", "on", "invalid", None]) as read:
            self.assertEqual([telemetry.Sensors.boost() for _ in range(4)],
                             [False, True, None, None])
            self.assertEqual(read.call_args_list, [call(telemetry.EC / "cooler_boost")] * 4)

    def test_json_and_csv_keep_boolean_and_unknown_values(self):
        with TemporaryDirectory() as temp, patch.object(telemetry, "EC", Path(temp)), \
                patch.object(telemetry, "THERMAL", Path(temp)), \
                patch.object(telemetry.GpuPower, "detect", return_value=None), \
                patch.object(sys, "argv", ["gf63-sensors", "--once"]):
            switch = Path(temp) / "cooler_boost"
            with closing(Recording(Path(temp))) as recording:
                for raw, expected in [("on", True), ("off", False), ("malformed", None), (None, None)]:
                    if raw is None:
                        switch.unlink()
                    else:
                        switch.write_text(raw + "\n")
                    output = io.StringIO()
                    with redirect_stdout(output):
                        self.assertEqual(main(), 0)
                    sample = json.loads(output.getvalue())
                    self.assertIs(sample["boost"], expected)
                    recording.write(sample)
            with open(recording.file.name) as csv_file:
                self.assertEqual([row["boost"] for row in csv.DictReader(csv_file)],
                                 ["True", "False", "", ""])


@unittest.skipUnless(os.getenv("GF63_TEST_XVFB") == "1", "requires isolated Xvfb and session bus")
class WindowTest(unittest.TestCase):
    def test_live_transitions_and_cleanup(self):
        from ofc import widgets
        with TemporaryDirectory() as temp:
            observed = []
            sensors = Mock()
            sensors.boost.side_effect = [True, None, False, True, True, True, True, True]
            sample = {key: None for key, *_ in (*widgets.PRIMARY, *widgets.SECONDARY)}
            sample.update(gpu_core=49, cpu_ec=55, gpu_ec=51, sen4=50.5,
                          cpu_package=56, gpu_watts=5.2, fan_mode="advanced")
            sensors.sample.side_effect = [dict(sample, boost=v) for v in (False, None, True, True)]
            window = None
            errors = []

            def finish():
                try:
                    window.close()
                    self.assertFalse(window.timer)
                    self.assertFalse(window.boost_timer)
                    self.assertIsNone(window.capture)
                    self.assertEqual(len(window.history), 3)
                    self.assertEqual(sensors.sample.call_count, 3)
                    self.assertGreaterEqual(sensors.boost.call_count, 4)
                    with next(Path(temp).glob("*.csv")).open() as stream:
                        self.assertEqual([r["boost"] for r in csv.DictReader(stream)], ["", "True"])
                except Exception as exc:
                    errors.append(exc)
                    app.quit()
                return False

            def activate(app):
                nonlocal window
                app.get_style_manager().set_color_scheme(widgets.Adw.ColorScheme.FORCE_DARK)
                css = widgets.Gtk.CssProvider()
                css.load_from_string(widgets.STYLE)
                widgets.Gtk.StyleContext.add_provider_for_display(
                    widgets.Gdk.Display.get_default(), css, widgets.Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
                window = widgets.Monitor(app, sensors, lambda: Recording(Path(temp)))
                window.present()
                with patch("subprocess.run") as run, \
                        patch("threading.Thread", side_effect=lambda target, daemon: Mock(start=target)), \
                        patch.object(widgets.GLib, "idle_add", side_effect=lambda fn, msg: fn(msg)):
                    button = window.buttons.get_first_child()
                    for label in ("On", "Off", "Auto"):
                        self.assertEqual(button.get_label(), label)
                        run.return_value = Mock(returncode=0, stdout=label)
                        button.emit("clicked")
                        self.assertEqual(run.call_args.args[0], ["/usr/bin/pkexec",
                                         "/usr/local/bin/coolerbridge", "--mode", label.lower()])
                        self.assertEqual(window.mode_status.get_label(), "Mode set to " + label)
                        button = button.get_next_sibling()
                observed.append(window.boost_label.get_label())
                window.boost_label.connect("notify::label", lambda label, _: observed.append(label.get_label()))
                window.record.set_active(True)
                widgets.GLib.timeout_add(2350, finish)

            app = widgets.Adw.Application(application_id="local.gf63.IndicatorTest")
            app.connect("activate", activate)
            self.assertEqual(app.run([]), 0)
            if errors:
                raise errors[0]
            self.assertEqual(observed, ["Off", "On", "Unknown", "Off", "On"])
            self.assertTrue(window.boost_label.has_css_class("boost-on"))
