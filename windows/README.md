# CoolerBridge for Windows · 1.1.0

![Windows dashboard using simulated readings](preview.png)

Download the **Windows x64** ZIP from [Releases](https://github.com/Protocol-X-01/CoolerBridge/releases). Compare its SHA-256 with the published checksum, extract the directory and open **CoolerBridge.exe** as a standard user. The build is unsigned. Use Windows with .NET Framework 4.8 and a graphical desktop. The application installs no driver or background service.

To try the controls without reading sensors, connecting MSI Center or saving preferences, run the following in the extracted folder.

```powershell
.\CoolerBridge.exe --preview
```

## Monitor temperatures

Start [Libre Hardware Monitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) with its WMI provider available. CoolerBridge reads temperature sensors from the local LibreHardwareMonitor namespace. It uses CPU Package or CPU (Tctl/Tdie) and GPU Core or GPU Temperature. It shows the highest valid reading per category. If GPU data is missing, it tries NVIDIA's system nvidia-smi.exe. That query can wake a sleeping GPU. Missing values appear as unavailable.

Set CPU and GPU triggers independently. The release value must be positive and below both triggers. **Load defaults** fills in 95, 95 and 60 °C. **Save settings** stores the numbers under `%LOCALAPPDATA%\CoolerBridge\limits.txt`. Disconnect before editing. Minimise to keep sampling, then double-click the notification icon to reopen. Closing stops the app and leaves the fan setting unchanged.

## Experimental MSI Center control

The application starts in monitor mode every time. Only try control on the Thin GF63 12VE, MS-16R8, with NVIDIA device 28A1. Keep the laptop's own cooling active. Do not run another fan controller alongside this one. Never depend on the experimental MSI Center controls for thermal protection.

1. Verify both live readings independently. In [MSI Center](https://www.msi.com/support/technical_details/NB_Overheating), open Features → User Scenario → Extreme Performance → Fan Speed. Select Auto and save it. Leave the English fan controls visible, with no pending edits.
2. Select **Connect MSI** in CoolerBridge and review the prompt. This grants control for this session only. An already active boost stays under manual control.
3. Either hot reading can request Cooler Boost. With both readings at or below release for 45 seconds, the app can restore Auto for a boost it engaged. A missing sensor, slow sample or sampling gap restarts the countdown.
4. Use the boost selector. **On** holds Cooler Boost. **Off** restores normal MSI fan control on the next fresh sample and pauses triggers even when hot. Monitor temperatures. **Auto** rechecks triggers. Disconnecting ends the override.
5. To take over, disconnect, then check MSI Center. Use its controls to set the mode you want. The app also disconnects if it observes MSI Center in the foreground, a changed mode, an unavailable control or a failed readback. Changes between samples can go undetected.

The adapter uses Windows UI Automation. It expects one MSI Center window in a supported installation directory and either an explicit Cooler Boost toggle or a selection group with Auto, Cooler Boost and a unique Save button. It never guesses screen coordinates. Saving can commit other pending edits on the same page. The app checks the selected UI state, which cannot establish fan RPM. A version that closes its panel on Save may change the mode and then disconnect. Verify it in MSI Center. There is no raw EC access.

## Validation and source build

Run `windows\build.ps1` from a reviewed source checkout on Windows. It builds the application, runs simulated policy and settings checks, then probes the local sensors and hardware identity without changing the fan state. The executable is in `windows\.build`.

Version 1.1 passed 9,437 simulated checks under Mono. The earlier x64 build passed 9,428 checks on Azure Windows Server 2022, including exhaustive trigger pairs at the default release value. The Windows dashboard rendered using simulated data. The VM reported unsupported hardware and no temperature sensors. Windows 11, live sensor accuracy, MSI Center compatibility, manual takeover timing and physical fan changes remain unverified. Use monitor mode until the adapter has been checked on the target laptop.
