// Copyright 2026 Protocol-X. See LICENSE.
using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Automation;
using System.Threading;

namespace CoolerBridge {
// Use only the vendor's visible controls. Never issue EC commands or global input.
public sealed class MsiPanel : IPanel {
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint process);
    public bool UserActive() { uint process; return GetWindowThreadProcessId(GetForegroundWindow(),out process)==0 || process==pid; }
    readonly AutomationElement window;
    readonly int pid;
    readonly long started;
    readonly string panelId;
    readonly bool toggle;
    MsiPanel(AutomationElement root, Process process, AutomationElement control) {
        window=root; pid=process.Id; started=process.StartTime.Ticks;
        panelId=String.Join(".",control.GetRuntimeId());
        object pattern;
        toggle=control.TryGetCurrentPattern(TogglePattern.Pattern,out pattern);
    }
    static AutomationElement Only(AutomationElement root,string label) {
        var found=root.FindAll(TreeScope.Descendants,new AndCondition(
            new PropertyCondition(AutomationElement.NameProperty,label),
            new PropertyCondition(AutomationElement.IsOffscreenProperty,false),
            new PropertyCondition(AutomationElement.IsEnabledProperty,true)));
        if (found.Count!=1 || found[0].Current.ProcessId!=root.Current.ProcessId)
            throw new InvalidOperationException("Open MSI Center fan controls. Need exactly one visible "+label+".");
        return found[0];
    }
    public static MsiPanel Connect() {
        if (!Hardware.Supported()) throw new InvalidOperationException("Monitoring only. GF63 12VE hardware check failed.");
        var windows=AutomationElement.RootElement.FindAll(TreeScope.Children,
            new PropertyCondition(AutomationElement.NameProperty,"MSI Center"));
        if (windows.Count!=1) throw new InvalidOperationException("Open one MSI Center window on the Fan Speed page.");
        var root=windows[0];
        using(var p=Process.GetProcessById(root.Current.ProcessId)) {
            string exe=Path.GetFullPath(p.MainModule.FileName);
            bool trusted=false;
            foreach(var key in new[]{Environment.SpecialFolder.ProgramFiles,Environment.SpecialFolder.ProgramFilesX86}) {
                string dir=Environment.GetFolderPath(key);
                if (String.IsNullOrEmpty(dir)) continue;
                trusted |= exe.StartsWith(Path.Combine(dir,@"MSI\MSI Center\"),StringComparison.OrdinalIgnoreCase) ||
                    (exe.StartsWith(Path.Combine(dir,@"WindowsApps\"),StringComparison.OrdinalIgnoreCase) &&
                     exe.IndexOf("MSICenter",StringComparison.OrdinalIgnoreCase)>=0);
            }
            if (!trusted) throw new InvalidOperationException("MSI Center installation could not be verified.");
            var panel=new MsiPanel(root,p,Only(root,"Cooler Boost"));
            panel.Read();
            return panel;
        }
    }
    AutomationElement Boost() {
        using (var p=Process.GetProcessById(pid))
            if (p.StartTime.Ticks!=started) throw new InvalidOperationException("MSI Center restarted.");
        if (window.Current.IsOffscreen || !window.Current.IsEnabled)
            throw new InvalidOperationException("MSI Center unavailable.");
        var boost=Only(window,"Cooler Boost");
        if (String.Join(".",boost.GetRuntimeId())!=panelId)
            throw new InvalidOperationException("Fan controls changed. Reconnect.");
        return boost;
    }
    static SelectionItemPattern Radio(AutomationElement element) {
        return (SelectionItemPattern)element.GetCurrentPattern(SelectionItemPattern.Pattern);
    }
    public bool Read() {
        var boost=Boost();
        if (toggle) {
            var state=((TogglePattern)boost.GetCurrentPattern(TogglePattern.Pattern)).Current.ToggleState;
            if (state==ToggleState.Indeterminate) throw new InvalidOperationException("Unknown fan state.");
            return state==ToggleState.On;
        }
        var one=Radio(boost).Current;
        var other=Radio(Only(window,"Auto")).Current;
        if (one.SelectionContainer==null || other.SelectionContainer==null ||
            !Automation.Compare(one.SelectionContainer,other.SelectionContainer) || one.IsSelected==other.IsSelected)
            throw new InvalidOperationException("Choose Auto or Cooler Boost in the same group.");
        Only(window,"Save").GetCurrentPattern(InvokePattern.Pattern);
        return one.IsSelected;
    }
    public void Set(bool on) {
        var boost=Boost();
        if (Read()==on) throw new InvalidOperationException("Fan mode changed outside CoolerBridge.");
        if (toggle) ((TogglePattern)boost.GetCurrentPattern(TogglePattern.Pattern)).Toggle();
        else {
            var save=(InvokePattern)Only(window,"Save").GetCurrentPattern(InvokePattern.Pattern);
            Radio(on ? boost : Only(window,"Auto")).Select();
            if (Read()!=on) throw new InvalidOperationException("MSI Center did not select the requested mode.");
            save.Invoke();
        }
        Thread.Sleep(350);
        if (Read()!=on) throw new InvalidOperationException("Check fan mode in MSI Center. Readback failed.");
    }
}
}
