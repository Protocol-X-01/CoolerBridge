![CoolerBridge — Automatic cooling for Linux](artwork/coolerbridge.webp)

Automatic Cooler Boost for the **MSI Thin GF63 12VE** on Linux. A small Python service reads CPU package and NVIDIA core temperatures and controls the supported MSI kernel switch. The [desktop dashboard](sensors/) works independently of the service.

## [Download CoolerBridge · 1.1.0](https://github.com/Protocol-X-01/CoolerBridge/releases/tag/v1.1.0)

| Platform | Package | What you can use |
|---|---|---|
| [Windows x64](windows/) | [Desktop ZIP](https://github.com/Protocol-X-01/CoolerBridge/releases/download/v1.1.0/CoolerBridge-windows-x64.zip) | Temperature dashboard, saved thresholds, tray and experimental MSI Center control |
| [Linux x86-64](portable/) | [Monitor and service](https://github.com/Protocol-X-01/CoolerBridge/releases/download/v1.1.0/CoolerBridge-linux-amd64.tar.gz) | Static monitor plus the Python service for matching hardware |
| Linux ARM64 | [Monitor](https://github.com/Protocol-X-01/CoolerBridge/releases/download/v1.1.0/CoolerBridge-linux-arm64.tar.gz) | Read-only Linux sensors |
| macOS | [Apple silicon](https://github.com/Protocol-X-01/CoolerBridge/releases/download/v1.1.0/CoolerBridge-darwin-arm64.tar.gz) · [Intel](https://github.com/Protocol-X-01/CoolerBridge/releases/download/v1.1.0/CoolerBridge-darwin-amd64.tar.gz) | Experimental read-only thermal status |

Check [SHA256SUMS](https://github.com/Protocol-X-01/CoolerBridge/releases/download/v1.1.0/SHA256SUMS) before extracting. Windows and Mac builds have no publisher signature. The Windows controls have passed simulations. Physical Windows fan control and Mac execution still need hardware tests.

## Manual override

With the Linux service running, open `./sensors/gf63-sensors` and choose **On**, **Off** or **Auto**. Approve the system authentication prompt. The same buttons are in the [updated OpenFreezeCenter cooling section](openfreezecenter/). You can also run one of these commands.

```sh
sudo coolerbridge --mode on
sudo coolerbridge --mode off
sudo coolerbridge --mode auto
sudo coolerbridge --mode status
```

**On** engages boost and holds it through cool samples. Switching from On to Auto starts a fresh cooldown. **Off** requests immediate release, including a boost already on at startup. It skips cooldown and suspends automatic triggers even when hot. Keep an eye on temperatures. Normal firmware fan control continues. Leave **Manual Cooler Boost** unchecked. A saved manual On or unreadable preference blocks release of an active boost. Other apps can still turn boost on. **Auto** resumes threshold checks on the next sample. Restarting the service or rebooting also restores Auto. The live switch and automation mode are separate.

On Windows, connect MSI first, then select **On**, **Off** or **Auto**. The Linux x86-64 binary also accepts `./coolerbridge-monitor --mode auto` with the installed service. ARM Linux and Mac remain read-only.

[![Windows preview with simulated readings](windows/preview.png)](windows/)

![Example boost cycle with CPU and GPU temperatures and the 45-second cooldown](artwork/boost-cycle.svg)

## Recommended defaults for the tested GF63

| Event | Response |
| --- | --- |
| Either reading reaches 95°C | Request boost and confirm the switch changed |
| Both stay at or below 60°C for 45 seconds | Release automatic boost |
| A reading goes missing, a sample takes over 1.5 seconds, the sample interval exceeds 2 seconds, or either reading rises above 60°C | Start the cooldown clock over |
| The switch was already on, or the user takes manual control | Leave it on |
| A device check fails or more than one adapter matches | Refuse control |

The chart uses illustrative readings. The service samples the CPU package and NVIDIA core every 500 ms under normal load. The 95°C setting controls the fan. Separate workload stop limits belong to the application running the workload.

These settings reproduce a particular laptop's policy. They are **not** general temperature recommendations. Keep firmware, driver and workload thermal protections enabled. The service makes no calibration, charge, profile or shutdown changes. It doesn't set GPU clocks or write raw embedded controller registers.

## Choose your temperatures

The defaults work without a settings file. After [installing CoolerBridge](#install-the-service-on-the-matching-laptop), run the guided setup to change either trigger or the shared release temperature.

```sh
sudo coolerbridge --configure
```

Press Enter to keep a value. You’ll see a summary before saving. Use whole degrees Celsius up to **95°C** for each trigger. The release temperature must be positive and below both triggers. Either sensor can start boost. Both must stay cool for 45 seconds to end it.

| Task | Command |
| --- | --- |
| Try the prompts without saving | `coolerbridge --configure --preview` |
| Show the configured temperatures | `coolerbridge --settings` |
| Preview an example with separate CPU and GPU triggers | `coolerbridge --set 90 80 55 --preview` |
| Save those values directly | `sudo coolerbridge --set 90 80 55` |
| Restore 95°C CPU, 95°C GPU and 60°C release | `sudo coolerbridge --reset` |

The service reads `/etc/coolerbridge.json` on each sample. Changes restart the cooldown timer and preserve manual control. No service restart is needed. If the file is invalid, the service keeps its last valid triggers (the defaults at startup) and blocks automatic release. Use `sudo coolerbridge --reset` to recover. These commands affect CoolerBridge only. The separate `gf63-boost95.service` uses its own fixed settings.

## Start with a read-only check

Use Linux with systemd, Python 3.10 or newer, the appropriate NVIDIA driver with NVML and a compatible MSI-EC driver. Run the commands below as the desktop user. In a source checkout, run `./check` first. In the verified Linux x86-64 archive, open the `service/` directory.

```sh
/usr/bin/python3 -IBS coolerbridge.py --configure --preview
/usr/bin/python3 -IBS coolerbridge.py --check
```

The JSON temperatures use millidegrees Celsius. Read `cpu_hot_mC` and `gpu_hot_mC` for the individual triggers. The older `hot_mC` field is `null` when the triggers differ. A suspended GPU can report `null`. The service skips its NVML request in that state and waits for valid readings before releasing boost. A missing or unreadable OpenFreezeCenter preference also prevents automatic release. Confirm that `manual` is a boolean and `boost` follows the kernel switch before activating the service.

The supported adapter matches the product, MS-16R8 board, 16R8IMS1.107 EC firmware, driver link and NVIDIA 10de:28a1 device at 0000:01:00.0. It requires the Linux x86 package thermal zone. There is no generic write mode. Check the [driver notes](drivers/README.md) before moving the same laptop to another distribution. A different machine needs a reviewed [adapter](PORTING.md).

Before installing or updating the GF63 unit, run `stat -c '%n %t:%T' /dev/nvidia0 /dev/nvidiactl`. Confirm the hexadecimal device numbers are `c3:0` and `c3:ff` respectively. Stop if either differs or is missing. The service grants access to those two NVIDIA devices by number so systemd can set up the filter before the driver creates the device files.

## Desktop tools

The optional CoolerBridge dashboard needs pkexec for controls and PyGObject, Pycairo, GTK 4 and libadwaita. The **Cooler Boost** indicator checks the kernel every 400 ms. It reports the actual switch as On, Off or Unknown. Temperatures and CSV recording stay at one sample per second. The JSON field `boost` is true, false or null. The CSV field is True, False or empty. The CPU trace is the EC temperature. The service uses the separate CPU package value.

```sh
./sensors/gf63-sensors --once
./sensors/gf63-sensors
```

OpenFreezeCenter 7 can reapply a saved off preference over a running automatic boost. The [optional compatibility patch](openfreezecenter/README.md) fixes startup and profile changes on this hardware. Apply it to the supported version before using both programs together. Keep the manual switch off for normal automatic operation. Use the separate CoolerBridge buttons for a sustained override.

## Install the service on the matching laptop

Use a reviewed checkout and one desktop account with a saved OpenFreezeCenter configuration under its home directory. The renderer accepts a conventional login under `/home`. Keep only one fan automation service enabled. If `gf63-boost95.service` is already running, skip installation. It implements the same temperature thresholds and cooldown. The two units conflict by design.

```sh
# Run as the desktop user. Stop here if the identity or sensor checks above failed.
mkdir -p .build
/usr/bin/python3 -IBS unit.py "$(id -un)" > .build/coolerbridge.service
systemd-analyze verify "$PWD/.build/coolerbridge.service"
sudo install -d -m 755 /usr/local/libexec/coolerbridge
sudo install -m 644 adapters.py policy.py temperatures.py coolerbridge.py /usr/local/libexec/coolerbridge/
sudo install -Dm 755 coolerbridge /usr/local/bin/coolerbridge
sudo install -m 644 .build/coolerbridge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now coolerbridge.service
systemctl is-enabled coolerbridge.service
systemctl status coolerbridge.service --no-pager
journalctl -b -u coolerbridge.service --no-pager -n 20
```

Upgrading from the fixed-temperature CoolerBridge release? [Update the device filter](#restore-gpu-readings-after-boot) first. Install the four Python files and command above. Once boost is off, run `sudo systemctl restart coolerbridge.service` to load the new code.

The service reads one saved manual preference through a read-only directory mount. It can write only the selected boost attribute under sysfs. It checks the identity, switch and manual intent again before release. A service restart forgets ownership, so an active switch at startup remains under manual control. Use ordinary work to verify operation. Avoid heating a machine deliberately to test a threshold.

To stop the service, run `sudo systemctl disable --now coolerbridge.service`. That leaves the switch as found. To remove its files, remove only the four installed Python files, `/usr/local/bin/coolerbridge` and the unit above, then run `sudo systemctl daemon-reload`. Keep `/etc/coolerbridge.json` if you plan to reinstall. Driver removal is separate.

## Restore GPU readings after boot

On older installations, systemd could start CoolerBridge before the NVIDIA device files appeared. The service then missed the GPU temperature even when `coolerbridge --check` could read it. A missing reading blocks automatic release.

For an existing stock `coolerbridge.service`, [check the device numbers](#start-with-a-read-only-check) first. Use the same desktop account that installed the unit. Run these commands from the current checkout or the `service/` directory in the verified 1.1.0 archive. These commands install the corrected unit for future boots and update the running device filter without losing track of an automatic boost.

```sh
mkdir -p .build
/usr/bin/python3 -IBS unit.py "$(id -un)" > .build/coolerbridge.service &&
    systemd-analyze verify "$PWD/.build/coolerbridge.service" &&
    sudo install -m 644 .build/coolerbridge.service /etc/systemd/system/ &&
    sudo systemctl daemon-reload &&
    sudo systemctl set-property --runtime coolerbridge.service DeviceAllow= \
        'DeviceAllow=/dev/char/195:0 rw' 'DeviceAllow=/dev/char/195:255 rw'
journalctl -b -u coolerbridge.service --no-pager -n 10
```

With the GPU awake, look for a numeric `gpu_mC` in the service log. Automatic boost can release after both readings stay at or below the configured threshold for 45 seconds. Manual boost stays under your control.

## Tests and provenance

`./check` exercises the policy, synthetic sysfs and unit rendering. `./check --gtk` also runs the viewer tests using Xvfb and a private session bus. The OpenFreezeCenter staging tool has its own simulated startup test. None of these tests changes the physical switch.

## Licensing

[![Read the Protocol-X licence for CoolerBridge](artwork/licence.webp)](LICENSE)

You can use CoolerBridge free of charge. The [Protocol-X licence](LICENSE) requires prior written permission for copying, modification, redistribution, sublicensing or selling copies of the original project. See the [component notices](NOTICE) for exceptions. The [MSI driver](drivers/README.md) retains its GPL terms. The [OpenFreezeCenter integration](openfreezecenter/README.md) and sensor viewer retain AGPL v3 terms.

## Sharing diagnostics

Keep generated service units, OpenFreezeCenter settings, recordings and logs local. A rendered unit contains the desktop account’s home path and numeric user ID. When reporting a problem, share only the relevant symptom, hardware model, driver version and redacted error message.
