# Porting CoolerBridge

Keep the temperature policy independent of sensor discovery and hardware control. The Linux service ships one write-capable adapter. The separate Windows preview uses opt-in MSI Center UI automation on the same laptop family. See windows/README.md for its limits. A new make requires a new implementation.

1. Identify a documented kernel interface that can read the current boost state and explicitly set it. Check what the driver actually controls. If only a duty cycle or power profile is available, start with a read-only monitor.
2. Implement the `Adapter` interface in `adapters.py`. Match exact model, board, firmware and driver identities. Use fixed, trusted kernel paths. Return `None` for unknown or ambiguous readings. Never guess a register address from the laptop brand.
3. Map the two independent thermal readings to integer millidegrees Celsius. Account for device suspend. Inspect the manufacturer limits before deciding whether the current thresholds make sense. A different policy needs its own tests.
4. Detect manual control independently from the switch. If that state cannot be established, do not release boost. Recheck device identity, current switch and manual intent immediately before release. Mark an operation successful only after readback.
5. Test the adapter against a temporary fake device tree. Include mismatches, lost sensors, delayed samples, suspend, manual takeover, competing adapters and failed writes. Run the policy tests for every supported adapter.
6. Add a dedicated unit template for the new hardware. Restrict writes to that exact kernel attribute, grant only the required device access, and mount only the necessary preference directory read-only. The supplied template and installer example are specific to MSI and NVIDIA.
7. Register the reviewed implementation in `ADAPTERS`. Start with `--check`. Verify readings against an independent source, then observe a normal workload and a cooldown. Record hardware, firmware, kernel and observed behavior separately from simulation results.

The optional desktop viewer and OpenFreezeCenter compatibility patch are GF63-specific. Leave them out of an unrelated port.
