// Read-only integration probe. No UI automation or writes.
using System;
using CoolerBridge;
class Probe {
    static void Main() {
        Readings sample = Hardware.Sample();
        Console.WriteLine("Supported hardware: " + Hardware.Supported());
        Console.WriteLine("CPU available: " + sample.Cpu.HasValue);
        Console.WriteLine("GPU available: " + sample.Gpu.HasValue);
    }
}
