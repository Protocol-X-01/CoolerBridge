# Optional GF63 integration

The read-only viewer and OpenFreezeCenter changes are adaptations of Open Freeze Center 7.0, recorded source revision `5386eace84792a243a060124830a3e9addb3f481`, 27 December 2026. See the [GNU AGPL v3](LICENSE). Use only on the checked Thin GF63 12VE firmware. This is a separate component from the system service.

Install CoolerBridge 1.1 and start its service first. Under Cooling, leave **Manual Cooler Boost** unchecked. Choose **On** to hold boost, **Off** to release boost and pause triggers even while hot, or **Auto** to resume them. The row shows the last service reply. Reopen to refresh after external changes. The simulator disables these buttons.

The first patch removes the conflicting charge control on this model, restricts the application's controller writes and reads the GPU core through NVML. The second patch prevents startup, retry or fan profile changes from writing a saved off preference over a running automatic boost. The switch is labelled **Manual Cooler Boost**. The cooling header reports the kernel's live state, including an unknown state if unavailable. Explicit manual off still works. Fan calibration can also change the switch, so use it only while idle.

The staging helper checks the exact known stock or already corrected source hashes. It builds a candidate and runs GTK tests with a simulated controller in Xvfb. Run it as the normal desktop user. It needs the existing OFC source, patch, GTK 4, libadwaita, PyGObject, Pycairo, Xvfb and dbus-run-session.

```sh
./stage-ofc /opt/openfreezecenter/ofc ./ofc-review
diff -ru ./ofc-review/original ./ofc-review/ofc
```

The diff should contain only the five model-specific modules or a subset of them. Close the application and keep an intact backup of its source before installing reviewed files. Preserve the existing user configuration. Reinstalling the upstream app can replace these changes.

```sh
# Use a new backup name if this path already exists.
sudo cp -aT --no-clobber /opt/openfreezecenter/ofc /opt/openfreezecenter/ofc.before-coolerbridge
sudo install -m 644 ./ofc-review/ofc/ec.py ./ofc-review/ofc/monitor.py ./ofc-review/ofc/power.py ./ofc-review/ofc/profiles.py ./ofc-review/ofc/window.py /opt/openfreezecenter/ofc/
manifest="$PWD/openfreezecenter/expected.sha256"
(cd /opt/openfreezecenter && sha256sum --strict -c "$manifest")
```

The desktop process loads these changes on the next launch. To roll back, close it and restore the same five files from the corresponding backup. Never use the stock charge control on this GF63 until the register mapping has been independently verified.
