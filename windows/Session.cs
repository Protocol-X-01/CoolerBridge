// Copyright 2026 Protocol-X. See LICENSE.
using System;

namespace CoolerBridge {
public enum BoostMode { Auto, On, Off }
public interface IPanel {
    bool Read();
    void Set(bool on);
    bool UserActive();
}

public sealed class Session {
    readonly Control control = new Control();
    IPanel panel;
    bool observed;
    public bool Connected { get { return panel != null; } }
    public bool Owns { get { return control.Owned; } }
    public void Disconnect() { control.Reset(); panel = null; }
    public void Connect(IPanel target) {
        Disconnect();
        observed = target.Read();
        if (observed) throw new InvalidOperationException("Already boosted. Keeping manual control.");
        panel = target;
    }
    public string Update(double now, Readings data, Limits limits, bool fresh, Func<bool> cancelled, BoostMode mode=BoostMode.Auto) {
        if (panel == null) return "Monitor only";
        try {
            if (cancelled() || panel.UserActive() || panel.Read() != observed)
                throw new InvalidOperationException("Manual takeover or panel change. Automation paused.");
            if (!fresh) { control.Gap(); return "Delayed sample. Cooldown reset."; }
            ActionNeeded next;
            if (mode == BoostMode.Auto) {
                next = control.Step(now,data.Cpu,data.Gpu,observed,limits);
            } else {
                control.Gap();
                if (observed && !control.Owned) throw new InvalidOperationException("Keeping manual boost.");
                bool desired = mode == BoostMode.On;
                next = observed == desired ? ActionNeeded.None :
                    desired ? ActionNeeded.Engage : ActionNeeded.Restore;
            }
            if (next != ActionNeeded.None) {
                bool enable = next == ActionNeeded.Engage;
                if (panel.Read()!=observed || panel.UserActive() || cancelled())
                    throw new InvalidOperationException("Control changed. Check MSI Center.");
                panel.Set(enable);
                if (panel.Read()!=enable) throw new InvalidOperationException("Fan mode unconfirmed. Check MSI Center.");
                control.Confirm(enable);
                observed = enable;
            }
            if (mode != BoostMode.Auto) return "Manual • boost "+mode;
            if (!observed) return "Automatic • monitoring";
            if (!data.Cpu.HasValue || !data.Gpu.HasValue) return "Boost held • missing sensor";
            return control.Remaining == 45 ? "Cooler Boost • on" : "Cooler Boost • "+control.Remaining+"s to release";
        } catch { Disconnect(); throw; }
    }
}
}
