// Copyright 2026 Protocol-X. See LICENSE.
using System;
using System.Globalization;
using System.IO;

namespace CoolerBridge {
public sealed class Limits {
    public readonly int Cpu, Gpu, Release;
    public Limits(int cpu = 95, int gpu = 95, int release = 60) {
        if (release < 1 || cpu <= release || gpu <= release || cpu > 95 || gpu > 95)
            throw new ArgumentException("Use triggers up to 95°C and a positive release below both.");
        Cpu = cpu; Gpu = gpu; Release = release;
    }
    public override string ToString() { return String.Format(CultureInfo.InvariantCulture, "{0},{1},{2}", Cpu, Gpu, Release); }
    public static Limits Load(string path) {
        if (!File.Exists(path)) return new Limits();
        var values = File.ReadAllText(path).Trim().Split(',');
        if (values.Length != 3) throw new FormatException("Invalid preferences");
        return new Limits(Int32.Parse(values[0]), Int32.Parse(values[1]), Int32.Parse(values[2]));
    }
    public void Save(string path) {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        var temp = path + "." + Guid.NewGuid().ToString("N");
        try {
            File.WriteAllText(temp, ToString());
            if (File.Exists(path)) File.Replace(temp, path, null);
            else File.Move(temp, path);
        } finally { if (File.Exists(temp)) File.Delete(temp); }
    }
}

public enum ActionNeeded { None, Engage, Restore }
public sealed class Control {
    public bool Owned { get; private set; }
    double? since, last;
    public int Remaining { get; private set; }
    public void Reset() { Owned = false; Gap(); }
    public void Gap() { since = last = null; Remaining = 45; }
    public void Confirm(bool boost) { Owned = boost; Gap(); }
    public static bool Valid(double? v) { return v > 0 && v < 128; }

    public ActionNeeded Step(double t, double? cpu, double? gpu, bool? boost, Limits limits) {
        if (!boost.HasValue) { Reset(); return ActionNeeded.None; }
        if (!boost.Value) {
            Reset();
            return (Valid(cpu) && cpu >= limits.Cpu) || (Valid(gpu) && gpu >= limits.Gpu)
                ? ActionNeeded.Engage : ActionNeeded.None;
        }
        if (!Owned || !Valid(cpu) || !Valid(gpu) || cpu > limits.Release || gpu > limits.Release ||
            !(t >= 0 && t < Double.PositiveInfinity)) { Gap(); return ActionNeeded.None; }
        if (!last.HasValue || t <= last || t-last > 2) since = t;
        last = t;
        Remaining = (int)Math.Max(0, Math.Ceiling(45 - (t - since.Value)));
        if (Remaining != 0) return ActionNeeded.None;
        Gap();
        return ActionNeeded.Restore;
    }
}
}
