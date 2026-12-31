"""Add explicit service controls to the checked OFC 7 window (AGPL-3.0)."""
from pathlib import Path
import sys

ROW = '''
        self.bridge_row = Adw.ActionRow(title="CoolerBridge", subtitle="Checking mode…")
        for label, mode in (("On", "on"), ("Off", "off"), ("Auto", "auto")):
            button = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
            button.connect("clicked", self._bridge_mode, mode)
            self.bridge_row.add_suffix(button)
        cooling.add(self.bridge_row)
        self._bridge_mode(None, "status")
'''

METHOD = '''
    def _bridge_mode(self, button, mode):
        from .ec import SimulatedController
        from threading import Thread
        import subprocess

        row = self.bridge_row
        if isinstance(self.controller, SimulatedController):
            row.set_subtitle("Simulation • no service access")
            row.set_sensitive(False)
            return
        if mode != "status" and self.booster_row.get_active():
            row.set_subtitle("Turn off Manual Cooler Boost first.")
            return

        def finish(message):
            row.set_sensitive(True)
            row.set_subtitle(message)
            return False

        def request():
            try:
                result = subprocess.run(
                    ["/usr/local/bin/coolerbridge", "--mode", mode],
                    capture_output=True, text=True, timeout=6, check=False)
                message = result.stdout.strip() if result.returncode == 0 else (
                    "Mode unconfirmed. Check manual boost and CoolerBridge 1.1 service.")
            except (OSError, subprocess.TimeoutExpired):
                message = "CoolerBridge 1.1 service unavailable."
            GLib.idle_add(finish, message)

        row.set_sensitive(False)
        row.set_subtitle("Checking mode…")
        Thread(target=request, daemon=True).start()

'''

path = Path(sys.argv[1])
source = path.read_text()
source = source.replace("        cooling.add(self.booster_row)\n", "        cooling.add(self.booster_row)\n" + ROW)
source = source.replace("    def _on_booster_changed", METHOD + "    def _on_booster_changed")
compile(source, str(path), "exec")
path.write_text(source)
