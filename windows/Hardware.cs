// Copyright 2026 Protocol-X. See LICENSE.
using System;
using System.Collections.Generic;
using System.Management;
using System.Globalization;
using System.Diagnostics;
using System.IO;

namespace CoolerBridge {
public sealed class Readings {
    public double? Cpu, Gpu;
    public string Source = "No temperature provider";
    public void Include(string name, double? value) {
        if (!Control.Valid(value)) return;
        if (name == "CPU Package" || name == "CPU (Tctl/Tdie)") Cpu = Math.Max(Cpu ?? 0, value.Value);
        if (name == "GPU Core" || name == "GPU Temperature") Gpu = Math.Max(Gpu ?? 0, value.Value);
    }
}
public static class Hardware {
    static void Query(string scope, string query, Action<ManagementBaseObject> read) {
        using (var search = new ManagementObjectSearcher(@"root\" + scope, query,
            new EnumerationOptions { Timeout = TimeSpan.FromSeconds(2), ReturnImmediately = true }))
        using (var rows = search.Get())
            foreach (ManagementBaseObject row in rows) using (row) read(row);
    }
    public static bool Supported() {
        bool model=false, board=false, gpu=false;
        Query("CIMV2","SELECT Model FROM Win32_ComputerSystem", row =>
            model = String.Equals(Convert.ToString(row["Model"]).Trim(),"Thin GF63 12VE",StringComparison.OrdinalIgnoreCase));
        Query("CIMV2","SELECT Product FROM Win32_BaseBoard", row =>
            board = String.Equals(Convert.ToString(row["Product"]).Trim(),"MS-16R8",StringComparison.OrdinalIgnoreCase));
        Query("CIMV2","SELECT PNPDeviceID FROM Win32_VideoController", row =>
            gpu |= Convert.ToString(row["PNPDeviceID"]).StartsWith(@"PCI\VEN_10DE&DEV_28A1&",StringComparison.OrdinalIgnoreCase));
        return model && board && gpu;
    }
    public static Readings Sample() {
        var sample = new Readings();
        try {
            Query("LibreHardwareMonitor","SELECT Name,Value FROM Sensor WHERE SensorType='Temperature'", row => {
                if (row["Value"] != null)
                    sample.Include(Convert.ToString(row["Name"]),Convert.ToDouble(row["Value"],CultureInfo.InvariantCulture));
            });
            if (sample.Cpu != null || sample.Gpu != null) sample.Source = "Libre Hardware Monitor";
        } catch (ManagementException) { sample = new Readings(); }
          catch (UnauthorizedAccessException) { sample = new Readings(); }
        if (sample.Gpu == null) {
            var exe = Path.Combine(Environment.SystemDirectory,"nvidia-smi.exe");
            if (File.Exists(exe)) {
                var info = new ProcessStartInfo(exe,"--query-gpu=temperature.gpu --format=csv,noheader,nounits") {
                    CreateNoWindow=true,UseShellExecute=false,RedirectStandardOutput=true,
                    WorkingDirectory=Environment.SystemDirectory };
                using (var p=Process.Start(info)) {
                    if (!p.WaitForExit(1200)) p.Kill();
                    else if (p.ExitCode==0) {
                        foreach (string line in p.StandardOutput.ReadToEnd().Split('\n')) {
                            int value;
                            if (Int32.TryParse(line,out value)) sample.Include("GPU Core",value);
                        }
                        if (sample.Gpu != null) sample.Source = sample.Cpu.HasValue ? "Libre Hardware Monitor + NVIDIA" : "NVIDIA";
                    }
                }
            }
        }
        return sample;
    }
}
}
