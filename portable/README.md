# CoolerBridge Monitor

Choose the archive matching your operating system and CPU from [Releases](https://github.com/Protocol-X-01/CoolerBridge/releases). Verify the published SHA-256 and extract it. Run the binary as your normal user.

```sh
./coolerbridge-monitor
./coolerbridge-monitor --check
./coolerbridge-monitor --watch 5s
```

Press Ctrl+C to stop. These sensor commands are read-only. JSON temperatures are millidegrees Celsius. Missing readings are null. A zero exit status means the check ran, even when the system exposes no supported sensor.

**Linux** builds are statically linked for x86-64 and ARM64. They can run without Python, systemd or a specific C library. CPU data comes from recognised kernel thermal zones or hwmon package sensors. The GPU probe uses AMD edge or Nouveau hwmon, plus the system NVIDIA utility when all detected NVIDIA display devices report active runtime power. The maximum valid temperature is shown per category. MSI boost appears only when the switch can be read.

On Linux x86-64 with the matching 1.1 service running, launch `./service/sensors/gf63-sensors` or use `./coolerbridge-monitor --mode on`, `--mode off`, `--mode auto` or `--mode status`. The system prompts for authorisation via pkexec. Off suspends triggers even when hot until Auto is selected or the service restarts.

The x86-64 package includes the original Python service under `service/`. Only install it if its own hardware check succeeds. Read the [installation guide](https://github.com/Protocol-X-01/CoolerBridge#start-with-a-read-only-check) first. The monitor never installs drivers or modifies thresholds.

**macOS** builds use the system JavaScript bridge to read Foundation's thermal state. Apple silicon and Intel builds are experimental, unsigned and untested on a Mac. They report nominal, fair, serious, critical or unavailable. They do not read temperatures in degrees or control fans. Respect your system's application security settings.

The Linux x86-64 binary ran on a GF63 with the NVIDIA GPU active. Kali Rolling exposed live GF63 sensors. The same executable started and reported unavailable sensors inside isolated Alpine 3.22, Debian 12, Ubuntu 24.04 and Fedora userspaces on that kernel. ARM64 Linux ran under QEMU. Neither macOS build has run on a Mac.

The static monitor should also run on Arch, Manjaro, Linux Mint, openSUSE, Rocky Linux, AlmaLinux and RHEL on compatible CPUs and kernels. These distributions remain untested. Linux fan control still requires the specific GF63 adapter, systemd, Python, MSI-EC, NVIDIA NVML and manual override detection. Alpine's usual OpenRC installation can use the standalone monitor.

To build locally, run `CGO_ENABLED=0 go build -trimpath -buildvcs=false -o coolerbridge-monitor .` in the portable directory. Run `go test ./...` to check missing, invalid and suspended sensors.
