using System;
using System.IO;
using CoolerBridge;
class Fake : IPanel {
    public bool State, Manual, Fail;
    public int Writes;
    public bool Read(){return State;}
    public bool UserActive(){return Manual;}
    public void Set(bool on){Writes++; if(!Fail)State=on;}
}
class Checks {
    static int n;
    static void Check(bool condition){if(!condition)throw new Exception("Check "+n); n++;}
    static void Refuse(Action action){try{action();}catch(InvalidOperationException){n++;return;}throw new Exception("Should refuse");}
    static void Main(){
        var data=new Readings(); data.Include("CPU Package",94);data.Include("GPU Core",95);
        data.Include("GPU Memory",98);data.Include("CPU Package",Double.NaN);
        Check(data.Cpu==94 && data.Gpu==95);
        var limits=new Limits();Check(limits.ToString()=="95,95,60");
        string path=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString()+".txt");
        try{
            new Limits(90,80,55).Save(path);Check(Limits.Load(path).ToString()=="90,80,55");
            limits.Save(path);Check(Limits.Load(path).ToString()==limits.ToString());
        }finally{if(File.Exists(path))File.Delete(path);}
        for(int i=0;i<=96;i++)for(int j=0;j<=96;j++) {
            bool valid=i>60 && j>60 && i<=95 && j<=95;
            try{new Limits(i,j,60);Check(valid);}catch(ArgumentException){Check(!valid);}
        }
        var fan=new Fake();var s=new Session();
        Action<int> tick=t=>s.Update(t,data,limits,true,()=>false);
        tick(0);Check(fan.Writes==0);
        s.Connect(fan);tick(1);Check(fan.State && s.Owns);
        data.Cpu=60;data.Gpu=60;
        for(int t=2;t<47;t++)tick(t);
        Check(fan.State);data.Gpu=null;tick(47);data.Gpu=60;
        for(int t=48;t<92;t++)tick(t);
        tick(96);Check(fan.State);
        for(int t=97;t<141;t++)tick(t);
        Check(fan.State);tick(141);Check(!fan.State && !s.Owns && fan.Writes==2);
        data.Cpu=95; data.Gpu=null;tick(142);Check(fan.State);
        fan.Manual=true;Refuse(()=>tick(143));Check(!s.Connected && fan.State);
        Refuse(()=>s.Connect(fan));
        fan.State=false;fan.Manual=false;s.Connect(fan);fan.Fail=true;
        Refuse(()=>tick(144));Check(!s.Owns && !s.Connected);
        fan.Fail=false;s.Connect(fan);
        s.Update(145,data,limits,false,()=>false);Check(!fan.State);
        Refuse(()=>s.Update(146,data,limits,true,()=>true));Check(!fan.State);
        s.Connect(fan);tick(147);Check(s.Owns);
        s.Update(148,data,limits,true,()=>false,BoostMode.Off);
        Check(!fan.State && !s.Owns && s.Connected);
        int writes=fan.Writes;
        s.Update(149,data,limits,true,()=>false,BoostMode.Off);
        Check(!fan.State && fan.Writes==writes);
        tick(150);Check(fan.State && s.Owns);
        fan.Manual=true;
        Refuse(()=>s.Update(151,data,limits,true,()=>false,BoostMode.Off));
        Check(fan.State && !s.Connected);
        fan.Manual=false;fan.State=false;s.Connect(fan);
        data.Cpu=50;data.Gpu=50;
        for(int t=152;t<210;t++)s.Update(t,data,limits,true,()=>false,BoostMode.On);
        Check(s.Owns && fan.State);
        for(int t=210;t<255;t++)tick(t);
        Check(fan.State);tick(255);Check(!fan.State);
        Console.WriteLine("PASS "+n+" checks");
    }
}
