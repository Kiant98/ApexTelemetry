// SPDX-License-Identifier: GPL-3.0-only
// Copyright (c) 2026 Kiant
using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Reflection;
using System.Collections.Generic;
using System.Windows.Forms;
[assembly:AssemblyVersion("1.5.1.0")]
[assembly:AssemblyFileVersion("1.5.1.0")]
[assembly:AssemblyCompany("Kiant")]
[assembly:AssemblyProduct("Apex Telemetry")]
class Setup : Form {
    TextBox dest=new TextBox(), mods=new TextBox();
    Button lang=new Button(),browse=new Button(),find=new Button(),pick=new Button(),go=new Button();
    CheckBox observer=new CheckBox(),shortcut=new CheckBox(),run=new CheckBox();
    Label subtitle=new Label(),app=new Label(),probe=new Label(),status=new Label();
    bool en=false,testing=false;
    string tr(string zh,string english){return en?english:zh;}
    static string Arg(string key,string fallback){
        string[] args=Environment.GetCommandLineArgs();
        int i=Array.IndexOf(args,key);
        return i>0 && i+1<args.Length ? args[i+1] : fallback;
    }
    static string Detect(){
        string docs=Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
        string[] options={docs,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),"Documents"),
            Path.Combine(Environment.GetEnvironmentVariable("OneDrive")??docs,"Documents")};
        string[] roots=options.Select(d=>Path.Combine(d,"Paradox Interactive","Hearts of Iron IV")).ToArray();
        string root=roots.FirstOrDefault(p=>File.Exists(Path.Combine(p,"settings.txt")) || Directory.Exists(Path.Combine(p,"logs"))) ?? roots.FirstOrDefault(p=>Directory.Exists(p)) ?? roots[0];
        return Path.Combine(root,"mod");
    }
    void Add(Control c,int x,int y,int w,int h){
        c.SetBounds(x,y,w,h);Controls.Add(c);
        if(c is Button){((Button)c).FlatStyle=FlatStyle.Flat;c.Cursor=Cursors.Hand;}
    }
    void Translate(){
        Text="Apex Telemetry 1.5.1 · "+tr("安装程序","Setup");
        lang.Text=tr("English","简体中文");
        subtitle.Text=tr("钢铁雄心 IV · 本地遥测工具     /     Kiant     /     GPL-3.0-only","Hearts of Iron IV · Local telemetry     /     Kiant     /     GPL-3.0-only");
        app.Text=tr("程序目录 · 请使用可写的独立文件夹，升级时保留数据","Application folder · Select a writable dedicated folder. Existing data is kept.");
        browse.Text=pick.Text=tr("浏览…","Browse…");find.Text=tr("重新检测","Detect");
        observer.Text=tr("安装或更新 Observer 采集模组","Install or update the Observer mod");
        probe.Text=tr("本地模组目录 · 请在启动器的单机测试播放集内启用","HOI4 user mod folder · Enable Observer in a single-player test playset.");
#if WORKSHOP
        observer.Text=tr("创意工坊版 · 已包含采集模组","Steam Workshop edition · Probe included");
        probe.Text=tr("在启动器勾选 Apex Telemetry - Workshop 即可，无需再安装 Observer。","Enable Apex Telemetry - Workshop in the launcher. No extra Observer required.");
#endif
        shortcut.Text=tr("创建桌面快捷方式","Create desktop shortcut");
        run.Text=tr("安装后打开程序","Launch after setup");
        go.Text=tr("安装","Install");
        Describe();
    }
    void Describe(){
        status.Text=!observer.Checked?tr("仅安装程序。","Application only."):
            Directory.Exists(mods.Text)?tr("已找到模组目录。已有采样设置将保留。","Mod folder found. Existing intervals are kept."):
            tr("未找到模组目录，请核对路径。安装时将创建目录。","Verify the mod folder. Setup will create it if missing.");
    }
    void Browse(TextBox field){
        using(var d=new FolderBrowserDialog()){
            d.SelectedPath=field.Text;d.ShowNewFolderButton=true;
            if(d.ShowDialog()==DialogResult.OK){field.Text=d.SelectedPath;field.SelectionStart=field.TextLength;field.ScrollToCaret();}
        }
    }
    Setup(){
        AutoScaleMode=AutoScaleMode.Dpi;AutoScaleDimensions=new SizeF(96,96);
        Font=new Font("Microsoft YaHei UI",10);ClientSize=new Size(690,448);
        FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
        BackColor=Color.FromArgb(245,249,250);ForeColor=Color.FromArgb(24,51,60);
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        var heading=new Label(){Text="Apex Telemetry   1.5.1",Font=new Font("Segoe UI",19,FontStyle.Bold)};
        Add(heading,28,18,490,43);Add(lang,552,22,108,34);Add(subtitle,30,66,630,27);
        Add(app,30,111,640,24);Add(dest,30,139,515,32);Add(browse,555,136,105,34);
        Add(observer,30,191,620,28);Add(probe,30,223,630,25);
        Add(mods,30,251,402,32);Add(find,442,248,105,34);Add(pick,555,248,105,34);
        Add(shortcut,30,306,305,30);Add(run,342,306,320,30);
        Add(status,30,371,465,65);Add(go,508,364,152,47);
        go.BackColor=Color.FromArgb(0,114,100);go.ForeColor=Color.White;
        en=Arg("--lang",System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName)=="en";
        string beside=Path.Combine(Application.StartupPath,"ApexTelemetry");
        string standard=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","ApexTelemetry");
        dest.Text=Arg("--target",File.Exists(Path.Combine(beside,"ApexTelemetry.exe"))?beside:standard);
        mods.Text=Detect();observer.Checked=true;run.Checked=true;shortcut.Checked=true;
        observer.CheckedChanged+=delegate{mods.Enabled=pick.Enabled=find.Enabled=observer.Checked;Describe();};
#if WORKSHOP
        observer.Checked=false;observer.Enabled=false;
        mods.Visible=pick.Visible=find.Visible=false;
        dest.Text=Arg("--target",standard);
#endif
        Shown+=delegate{mods.SelectionStart=mods.TextLength;mods.ScrollToCaret();};
        mods.TextChanged+=delegate{Describe();};lang.Click+=delegate{en=!en;Translate();};
        browse.Click+=delegate{Browse(dest);};pick.Click+=delegate{Browse(mods);};find.Click+=delegate{mods.Text=Detect();mods.SelectionStart=mods.TextLength;mods.ScrollToCaret();Describe();};
        go.Click+=delegate{Install();};Translate();
    }
    static string Q(string s){return "\""+s.TrimEnd('\\')+"\"";}
    static void Extract(string root){
        using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("bundle"))
        using(var zip=new ZipArchive(stream,ZipArchiveMode.Read)){
            foreach(var e in zip.Entries){
                string path=Path.GetFullPath(Path.Combine(root,e.FullName.Replace('/','\\')));
                if(!path.StartsWith(root+"\\",StringComparison.OrdinalIgnoreCase))throw new InvalidDataException(e.FullName);
                Directory.CreateDirectory(Path.GetDirectoryName(path));e.ExtractToFile(path);
            }
        }
    }
    static void MakeShortcut(string dir){
        string path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Apex Telemetry.lnk");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(path);
        link.TargetPath=Path.Combine(dir,"ApexTelemetry.exe");link.WorkingDirectory=dir;link.Save();
    }
    void Install(){
        if(string.IsNullOrWhiteSpace(dest.Text) || (observer.Checked && string.IsNullOrWhiteSpace(mods.Text))){Describe();return;}
        string root,mod;
        try{
        root=Path.GetFullPath(dest.Text.Trim()).TrimEnd('\\');
        mod=Path.GetFullPath(observer.Checked?mods.Text.Trim():Detect()).TrimEnd('\\');
        }catch(Exception e){MessageBox.Show(e.Message);return;}
        string stage=Path.Combine(root,".setup-"+Guid.NewGuid().ToString("N"));
        string payload=Path.Combine(stage,"new"), backup=Path.Combine(stage,"old");
        var writes=new List<string>();bool done=false,clean=true;
        try{
            if(!Path.IsPathRooted(dest.Text.Trim())||root.Length<4||File.Exists(Path.Combine(root,"hoi4.exe"))||root==mod)
                throw new Exception(tr("请选择独立的程序目录。","Select a dedicated application folder."));
            if(observer.Checked&&(!Path.IsPathRooted(mods.Text.Trim())||mod.Length<4||File.Exists(Path.Combine(mod,"hoi4.exe"))))
                throw new Exception(tr("请核对用户模组目录。","Check the user mod folder."));
            if(File.Exists(Path.Combine(root,"data","apex-telemetry.lock")))
                throw new Exception(tr("请先退出遥测台，再重试安装。","Close Apex Telemetry before installing."));
            Enabled=false;status.Text=tr("正在安装…","Installing…");status.Refresh();
            Directory.CreateDirectory(payload);Extract(payload);
            var files=Directory.GetFiles(payload,"*",SearchOption.AllDirectories);
            bool upgrade=File.Exists(Path.Combine(root,"ApexTelemetry.exe"))&&File.Exists(Path.Combine(root,"contract.py"));
            foreach(string src in files){
                string rel=src.Substring(payload.Length+1);string to=Path.Combine(root,rel);
                if(!upgrade&&File.Exists(to))throw new IOException(tr("目标文件已存在，请选择空目录。","File exists. Select an empty folder.")+" "+to);
                Directory.CreateDirectory(Path.GetDirectoryName(to));
                if(File.Exists(to)){
                    string old=Path.Combine(backup,rel);Directory.CreateDirectory(Path.GetDirectoryName(old));File.Move(to,old);
                }
                writes.Add(rel);File.Move(src,to);
            }
            string exe=Path.Combine(root,"ApexTelemetry.exe");
            string args="--configure --lang "+(en?"en":"zh")+(observer.Checked?" --install --mod-dir "+Q(mod):"");
#if WORKSHOP
            args+=" --workshop";
#endif
            using(Process p=Process.Start(new ProcessStartInfo(exe,args){WorkingDirectory=root,UseShellExecute=false})){
                p.WaitForExit();if(p.ExitCode!=0)throw new Exception(tr("配置失败，请核对模组目录。","Configuration failed. Check the mod folder."));
            }
            done=true;
            if(shortcut.Checked)MakeShortcut(root);
            if(run.Checked)Process.Start(new ProcessStartInfo(exe){WorkingDirectory=root});
            else if(!testing)MessageBox.Show(tr("安装完成。","Installation complete."),Text);
            if(!testing){DialogResult=DialogResult.OK;Close();}
        }catch(Exception e){
            if(!done){
                writes.Reverse();
                foreach(string rel in writes){
                    try{
                        string to=Path.Combine(root,rel),old=Path.Combine(backup,rel);
                        if(File.Exists(to))File.Delete(to);
                        if(File.Exists(old))File.Move(old,to);
                    }catch{clean=false;}
                }
            }
            if(testing)throw;
            MessageBox.Show((done?tr("已安装，但后续操作失败。","Installed with a follow-up error. "):"")+e.Message+
                (clean?"":"\n"+backup),Text);if(done)Close();
        }finally{
            if(clean && Directory.Exists(stage))try{Directory.Delete(stage,true);}catch{}
            Enabled=true;Describe();
        }
    }
    [STAThread] static int Main(){
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        using(var form=new Setup()){
            if(Environment.GetCommandLineArgs().Contains("--verify-payload")){
                string tmp=Path.Combine(Path.GetTempPath(),"ApexVerify-"+Guid.NewGuid().ToString("N"));
                try{Extract(tmp);return File.Exists(Path.Combine(tmp,"ApexTelemetry.exe"))?0:1;}
                finally{if(Directory.Exists(tmp))Directory.Delete(tmp,true);}
            }
#if TESTING
            if(Environment.GetCommandLineArgs().Contains("--test-install")){
                form.testing=true;
                string tmp=Path.Combine(Path.GetTempPath(),"ApexTest-"+Guid.NewGuid().ToString("N"));
                form.dest.Text=Path.Combine(tmp,"app");form.mods.Text=Path.Combine(tmp,"mod");
                form.shortcut.Checked=false;form.run.Checked=false;form.en=true;
                form.Install();
#if WORKSHOP
                string cfg=Path.Combine(tmp,"app","data","desktop.json");
                bool ok=!form.observer.Checked&&!Directory.Exists(form.mods.Text)&&File.Exists(cfg)
                    && File.ReadAllText(cfg).Replace(" ","").Contains("\"workshop\":true");
#else
                if(!File.Exists(Path.Combine(tmp,"mod","apex_telemetry.mod")))return 1;
                string code=Path.Combine(tmp,"mod","apex_telemetry","common","on_actions","apex_telemetry.txt");
                string old=File.ReadAllText(code);
                if(!old.Contains("on_weekly ="))return 1;
                File.WriteAllText(code,old.Replace("on_weekly =","on_monthly ="));
                File.WriteAllText(Path.Combine(tmp,"app","data","marker"),"preserve");
                form.Install();
                bool ok=File.ReadAllText(Path.Combine(tmp,"app","data","marker"))=="preserve" && File.ReadAllText(code).Contains("on_monthly =");
                form.dest.Text=Path.Combine(tmp,"app-only");form.observer.Checked=false;form.mods.Text=Path.Combine(tmp,"mod-only");
                form.Install();ok=ok&&!Directory.Exists(form.mods.Text);
#endif
                File.WriteAllText(Path.Combine(Path.GetTempPath(),"ApexSetupTestResult.txt"),tmp);
                return ok?0:1;
            }
#endif
            return form.ShowDialog()==DialogResult.OK?0:1;
        }
    }
}
