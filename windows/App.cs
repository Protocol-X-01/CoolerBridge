// Copyright 2026 Protocol-X. See LICENSE.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Reflection;

[assembly:AssemblyTitle("CoolerBridge")]
[assembly:AssemblyCompany("Protocol-X")]
[assembly:AssemblyVersion("1.1.0.0")]
[assembly:AssemblyCopyright("Copyright 2026 Protocol-X")]
namespace CoolerBridge {
public sealed class Dashboard : Form {
    static readonly Color Mint=Color.FromArgb(86,231,205), Ink=Color.FromArgb(12,23,37),
        Panel=Color.FromArgb(24,42,61), Mist=Color.FromArgb(182,204,220);
    readonly string file=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "CoolerBridge","limits.txt");
    readonly Session session=new Session();
    readonly Stopwatch clock=Stopwatch.StartNew();
    readonly Timer timer=new Timer { Interval=850 };
    readonly NotifyIcon tray=new NotifyIcon();
    Label cpu,gpu,source,state,detail;
    NumericUpDown c,g,r;
    ComboBox mode;
    Button arm,save,defaults;
    Limits limits=new Limits();
    bool busy, demo, connected, invalid, requested;
    volatile bool stop;
    volatile BoostMode selected;
    string notice="";
    Label TextAt(string value,int x,int y,int w,int h,float size,Color color) {
        var label=new Label { Text=value, ForeColor=color, Font=new Font("Segoe UI",size,FontStyle.Regular),
            Bounds=new Rectangle(x,y,w,h),TextAlign=ContentAlignment.MiddleLeft };
        Controls.Add(label); return label;
    }
    Button Command(string text,int x,int y,int w,EventHandler handler) {
        var b=new Button { Text=text, Bounds=new Rectangle(x,y,w,41), FlatStyle=FlatStyle.Flat,
            BackColor=Panel, ForeColor=Color.White,Cursor=Cursors.Hand,UseVisualStyleBackColor=false };
        b.FlatAppearance.BorderSize=0;
        b.Click+=handler; Controls.Add(b);return b;
    }
    NumericUpDown Number(string label,int x) {
        TextAt(label,x,239,174,25,10,Mist);
        var n=new NumericUpDown { Minimum=1,Maximum=95,Bounds=new Rectangle(x,270,162,36),
            Font=new Font("Segoe UI",15),BackColor=Panel,ForeColor=Color.White,AccessibleName=label };
        Controls.Add(n);return n;
    }
    void Fill(Limits v) { c.Value=v.Cpu;g.Value=v.Gpu;r.Value=v.Release; }
    void Save(object sender,EventArgs e) {
        try {
            var next=new Limits((int)c.Value,(int)g.Value,(int)r.Value);
            if (!demo) next.Save(file);
            limits=next; invalid=false; arm.Enabled=!demo;
            notice=demo?"Demo settings apply to this window only.":"Preferences saved for this Windows account.";
        } catch(Exception ex) { notice=ex.Message; }
        detail.Text=notice;
    }
    public Dashboard(bool simulated) {
        demo=simulated; Text="CoolerBridge"+(demo?"  /  Simulation":"");
        Font=new Font("Segoe UI",10); BackColor=Ink; ForeColor=Color.White;
        AutoScaleMode=AutoScaleMode.Dpi;
        ClientSize=new Size(610,538); StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedSingle; MaximizeBox=false;
        TextAt("COOLERBRIDGE     /     WINDOWS",28,18,400,30,11,Mint);
        TextAt(demo?"SIMULATION":"PROTOCOL-X",460,18,132,30,10,Mist);
        TextAt("CPU PACKAGE",28,66,244,23,10,Mist); TextAt("GPU CORE",318,66,240,23,10,Mist);
        cpu=TextAt("—",24,89,265,62,30,Color.White);gpu=TextAt("—",314,89,265,62,30,Color.White);
        source=TextAt("Reading local sensors…",28,152,555,30,10,Mist);
        TextAt("Boost thresholds  /  °C",28,196,370,35,15,Color.White);
        TextAt("45 s cooldown",456,196,136,35,10,Mint);
        c=Number("CPU trigger",28);g=Number("GPU trigger",224);r=Number("Release below or at",420);
        save=Command("Save settings",28,319,162,Save);
        defaults=Command("Load defaults",224,319,162,delegate { Fill(new Limits());detail.Text="Select Save settings to apply defaults."; });
        arm=Command("Connect MSI",420,319,162,Arm);
        arm.BackColor=Mint;arm.ForeColor=Ink;arm.Enabled=!demo;
        state=TextAt("Monitor only",28,381,382,41,12,Mint);
        mode=new ComboBox { DropDownStyle=ComboBoxStyle.DropDownList,
            Bounds=new Rectangle(420,388,162,32), AccessibleName="Boost mode" };
        mode.Items.AddRange(new object[]{"Auto","On","Off"});
        mode.SelectedIndex=0;
        mode.SelectionChangeCommitted+=delegate {
            selected=(BoostMode)mode.SelectedIndex;
            state.Text="Requesting "+selected+"…";
            RefreshSensors();
        };
        Controls.Add(mode);
        mode.Enabled=false;
        detail=TextAt("",28,425,555,72,10,Mist);
        TextAt("Minimise to tray   •   Closing leaves the current fan setting in place.",28,501,560,25,9,Mist);
        try { if (!demo) limits=Limits.Load(file); }
        catch(Exception) { notice="Invalid preferences. Save valid settings before connecting."; arm.Enabled=false; invalid=true; }
        Fill(limits);
        tray.Icon=SystemIcons.Application;tray.Text="CoolerBridge";
        tray.DoubleClick+=delegate { Show();WindowState=FormWindowState.Normal;Activate();tray.Visible=false; };
        Resize+=delegate { if(WindowState==FormWindowState.Minimized) { tray.Visible=true;Hide(); } };
        FormClosing+=delegate { stop=true;timer.Stop();tray.Dispose(); };
        timer.Tick+=delegate { RefreshSensors(); };
        Shown+=delegate { timer.Start();RefreshSensors(); };
        if (demo) Render(new Readings{Cpu=72,Gpu=56,Source="Simulated • no hardware access"},"Preview");
    }
    void Render(Readings data,string status) {
        cpu.Text=Format(data.Cpu); gpu.Text=Format(data.Gpu);
        cpu.ForeColor=data.Cpu>=limits.Cpu?Color.Orange:Color.White;
        gpu.ForeColor=data.Gpu>=limits.Gpu?Color.Orange:Color.White;
        source.Text=data.Source; state.Text=status;
        detail.Text=notice.Length>0?notice:connected && selected!=BoostMode.Auto?
            "Automatic boost is paused. Select Auto to use your temperature triggers again.":!data.Cpu.HasValue||!data.Gpu.HasValue?
            "Run Libre Hardware Monitor with WMI sensors enabled. A missing sensor prevents automatic release.":
            "Boost starts at either trigger. Both readings must stay cool for 45 seconds before automatic release.";
        mode.Enabled=connected;
        if (!connected) { selected=BoostMode.Auto;mode.SelectedIndex=0; }
        arm.Text=connected?"Disconnect":"Connect MSI";
    }
    static string Format(double? t) { return t.HasValue?t.Value.ToString("0.#")+" °C":"Unavailable"; }
    async void Arm(object sender,EventArgs e) {
        if (connected) { stop=true;notice="Disconnected. Check the current setting in MSI Center.";return; }
        if (demo) return;
        if (busy) { requested=true; return; }
        busy=true;
        try {
            if (MessageBox.Show("Enable automatic control for this session? Leave MSI Center open on Fan Speed in Auto, with no unsaved edits. CoolerBridge may select Cooler Boost and Save, then restore Auto after cooldown. Returning to MSI Center disarms automatic control. Verify actual fan response manually.",
                "Experimental MSI Center control",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes) return;
            stop=false;
            await Task.Run(()=>session.Connect(MsiPanel.Connect()));
            connected=true;mode.Enabled=true;save.Enabled=defaults.Enabled=false;arm.Text="Disconnect";notice="";
        } catch(Exception ex) { notice=ex.Message;detail.Text=notice; }
        finally { busy=false; }
    }
    async void RefreshSensors() {
        if (busy || demo) return;
        busy=true;
        try {
            double start=clock.Elapsed.TotalSeconds;
            Readings data=await Task.Run(()=>Hardware.Sample());
            if (IsDisposed) return;
            if (stop) session.Disconnect();
            string status=await Task.Run(()=>session.Update(clock.Elapsed.TotalSeconds,data,limits,
                clock.Elapsed.TotalSeconds-start<=1.5,()=>stop || clock.Elapsed.TotalSeconds-start>1.5,selected));
            connected=session.Connected;
            if (!IsDisposed) Render(data,status);
        } catch(Exception ex) {
            session.Disconnect();connected=false;notice=ex.Message;
            if (!IsDisposed) Render(new Readings(),"Monitor only");
        } finally { busy=false;if(!IsDisposed) {save.Enabled=defaults.Enabled=!connected;arm.Enabled=!invalid;if(requested) {requested=false;Arm(this,EventArgs.Empty);}} }
    }
}
static class Program {
    [STAThread] static void Main(string[] args) {
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        bool preview=args.Length==1 && args[0]=="--preview";
        if (args.Length==2 && args[0]=="--render-demo") {
            using(var form=new Dashboard(true)) using(var bmp=new Bitmap(form.Width,form.Height)) {
                form.ShowInTaskbar=false;form.StartPosition=FormStartPosition.Manual;
                form.Location=new Point(-30000,-30000);form.Show();form.Update();
                form.DrawToBitmap(bmp,new Rectangle(0,0,bmp.Width,bmp.Height));form.Close();
                bmp.Save(args[1],System.Drawing.Imaging.ImageFormat.Png);
            }
            return;
        }
        bool first;
        using (var guard=new System.Threading.Mutex(true,@"Local\ProtocolX.CoolerBridge.Desktop"+(preview?".Demo":""),out first)) {
            if (!first) { MessageBox.Show("CoolerBridge is already running. Check the notification area.");return; }
            Application.Run(new Dashboard(preview));
        }
    }
}
}
