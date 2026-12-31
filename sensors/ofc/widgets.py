"""CoolerBridge GF63 desktop dashboard."""
from collections import deque
from pathlib import Path
from time import monotonic

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk
from .style import STYLE

PRIMARY = (("gpu_core", "NVIDIA GPU", "gpu"), ("cpu_ec", "CPU · raw EC", "cpu"))
SECONDARY = (("gpu_ec", "MSI controller · 0x80"), ("sen4", "ACPI · SEN4"),
             ("cpu_package", "CPU package"), ("gpu_watts", "NVIDIA power"),
             ("fan_mode", "Fan mode"))
BOOST_INTERVAL_MS = 400


def display(key, value):
    if key == "boost":
        return "On" if value is True else "Off" if value is False else "Unknown"
    if value is None:
        return "—"
    if key == "fan_mode":
        return value.capitalize()
    if key == "gpu_watts":
        return f"{value:.1f} W"
    return f"{value:g} °C"


def graph(area, cr, width, height, history):
    now = history[-1][0] if history else monotonic()
    for degree in (40, 70, 100):
        y = height - 8 - (degree - 10) * (height - 16) / 110
        cr.set_source_rgba(1, 1, 1, 0.6)
        cr.move_to(0, y + 4)
        cr.show_text(str(degree) + "°")
        cr.set_source_rgba(1, 1, 1, 0.12)
        cr.move_to(32, y)
        cr.line_to(width, y)
        cr.stroke()
    for key, color in (("cpu_ec", (0.41, 0.71, 1)), ("gpu_core", (0.42, 0.90, 0.75))):
        cr.set_source_rgb(*color)
        cr.set_line_width(2)
        last = None
        for stamp, values in history:
            value = values[key]
            if value is None or stamp < now - 60:
                last = None
                continue
            x = width - 4 - (now - stamp) * (width - 36) / 60
            y = height - 8 - (value - 10) * (height - 16) / 110
            (cr.move_to if last is None or stamp - last > 2.5 else cr.line_to)(x, y)
            last = stamp
        cr.stroke()
        if last is not None:
            cr.arc(x, y, 3.5, 0, 6.284)
            cr.fill()


class Monitor(Adw.ApplicationWindow):
    def __init__(self, app, sensors, recorder):
        super().__init__(application=app, title="CoolerBridge · GF63", default_width=465)
        self.sensors, self.recorder, self.capture = sensors, recorder, None
        self.history = deque(maxlen=65)
        self.labels = {}
        layout = Adw.ToolbarView()
        layout.add_top_bar(Adw.HeaderBar())
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                       margin_start=18, margin_end=18, margin_bottom=18, margin_top=6)
        layout.set_content(body)
        self.set_content(layout)
        chart = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=["card"])
        top = Gtk.Box(homogeneous=True, margin_top=16)
        for key, title, color in PRIMARY:
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            column.append(Gtk.Label(label=title, css_classes=["heading", color]))
            self.labels[key] = Gtk.Label(css_classes=["sensor-value", color])
            column.append(self.labels[key])
            top.append(column)
        chart.append(top)
        self.plot = Gtk.DrawingArea(content_height=102, margin_start=18, margin_end=18)
        self.plot.set_draw_func(graph, self.history)
        chart.append(self.plot)
        footer = Gtk.Box(spacing=10, margin_bottom=12, margin_start=18, margin_end=18)
        footer.append(Gtk.Label(label="Last 60 seconds", xalign=0, hexpand=True,
                                css_classes=["caption", "dim-label"]))
        footer.append(Gtk.Label(label="Cooler Boost", css_classes=["heading"]))
        self.boost_label = Gtk.Label(tooltip_text="Live switch reported by the MSI driver")
        footer.append(self.boost_label)
        chart.append(footer)
        body.append(chart)
        modes = Gtk.Box(spacing=10)
        self.mode_status = Gtk.Label(label="Boost mode", xalign=0, hexpand=True,
                                     css_classes=["heading"])
        modes.append(self.mode_status)
        self.buttons = Gtk.Box(homogeneous=True, css_classes=["linked"])
        for label in ("On", "Off", "Auto"):
            button = Gtk.Button(label=label)
            button.connect("clicked", self.set_mode, label.lower())
            self.buttons.append(button)
        modes.append(self.buttons)
        body.append(modes)
        table = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        for key, title in SECONDARY:
            row = Adw.ActionRow(title=title, activatable=False)
            self.labels[key] = Gtk.Label(css_classes=["reading"])
            row.add_suffix(self.labels[key])
            table.append(row)
        body.append(table)
        line = Gtk.Box(spacing=10)
        self.status = Gtk.Label(label="Live readings", xalign=0, hexpand=True,
                                css_classes=["dim-label", "caption"])
        line.append(self.status)
        self.record = Gtk.ToggleButton(label="Record CSV")
        self.record.connect("toggled", self.toggle)
        line.append(self.record)
        body.append(line)
        self.poll()
        self.timer = GLib.timeout_add(1000, self.poll)
        self.boost_timer = GLib.timeout_add(BOOST_INTERVAL_MS, self.poll_boost)
        self.connect("close-request", self.cleanup)

    def set_mode(self, button, mode):
        import subprocess
        from threading import Thread

        def finish(message):
            self.mode_status.set_label(message)
            self.buttons.set_sensitive(True)
            return False

        def request():
            try:
                result = subprocess.run(
                    ["/usr/bin/pkexec", "/usr/local/bin/coolerbridge", "--mode", mode],
                    capture_output=True, text=True, timeout=90, check=False)
                reply = result.stdout.strip()
                message = ("Mode set to " + reply if result.returncode == 0
                           and reply == mode.title() else "Mode unconfirmed")
            except (OSError, subprocess.TimeoutExpired):
                message = "Service unavailable"
            GLib.idle_add(finish, message)

        self.buttons.set_sensitive(False)
        self.mode_status.set_label("Authorising…")
        Thread(target=request, daemon=True).start()

    def cleanup(self, *_):
        if self.timer:
            GLib.source_remove(self.timer)
            GLib.source_remove(self.boost_timer)
            self.timer = self.boost_timer = None
        self.record.set_active(False)
        return False

    def toggle(self, button):
        if button.get_active():
            try:
                self.capture = self.recorder()
                self.status.set_label("Recording once a second")
                self.status.set_tooltip_text(self.capture.file.name)
                button.set_label("Stop recording")
            except OSError as error:
                button.set_active(False)
                self.status.set_label("Cannot start recording")
                self.status.set_tooltip_text(str(error))
        elif self.capture:
            stream, self.capture = self.capture, None
            stream.close()
            button.set_label("Record CSV")
            self.status.set_label("Saved in " + Path(stream.file.name).parent.name)

    def show_boost(self, value):
        state = display("boost", value)
        if self.boost_label.get_label() != state:
            self.boost_label.set_label(state)
            self.boost_label.set_css_classes(["boost", "boost-" + state.lower()])

    def poll_boost(self):
        # Keep the faster read independent of graph history, CSV and NVML.
        self.show_boost(self.sensors.boost())
        return True

    def poll(self):
        sample = self.sensors.sample()
        self.show_boost(sample["boost"])
        self.history.append((monotonic(), sample))
        for key, widget in self.labels.items():
            widget.set_label(display(key, sample[key]))
        self.plot.queue_draw()
        if self.capture:
            try:
                self.capture.write(sample)
            except OSError as error:
                self.record.set_active(False)
                self.status.set_label("Recording interrupted")
                self.status.set_tooltip_text(str(error))
        return True


def run(sensors, recorder):
    app = Adw.Application(application_id="local.gf63.Sensors")
    def activate(app):
        if app.get_active_window():
            app.get_active_window().present()
            return
        app.get_style_manager().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        css = Gtk.CssProvider()
        css.load_from_string(STYLE)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Monitor(app, sensors, recorder).present()
    app.connect("activate", activate)
    return app.run([])
