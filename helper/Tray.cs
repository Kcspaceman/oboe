using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Windows.Forms;
using System.Threading;

[assembly: System.Reflection.AssemblyTitle("Oboe Helper")]
[assembly: System.Reflection.AssemblyProduct("Oboe Helper")]
class Tray : ApplicationContext {
    readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    readonly string startup = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "Oboe Helper.lnk");
    readonly NotifyIcon icon = new NotifyIcon();
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly ToolStripMenuItem login = new ToolStripMenuItem("Start at sign-in");
    readonly ToolStripMenuItem preview = new ToolStripMenuItem("Enable previews…");
    readonly string url;
    readonly int port;
    Process service, installer;
    bool ready, open;
    volatile bool quit;
    volatile string next;
    string notice;
    bool trial;
    readonly string switchKey = Guid.NewGuid().ToString("N");
    DateTime deadline;

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool DestroyIcon(IntPtr handle);

    [STAThread]
    static int Main(string[] args) {
        Application.EnableVisualStyles();
        int i = Array.IndexOf(args, "--port"), port = 8080;
        if (i >= 0 && (i+1 == args.Length || !int.TryParse(args[i+1], out port) || port < 1 || port > 65535)) return 2;
        try {
            using (var tray = new Tray(port, args)) {
                if (tray.service != null) Application.Run(tray);
            }
            return 0;
        } catch (Exception ex) {
            if (Array.IndexOf(args,"--watch-stdin") >= 0) throw;
            MessageBox.Show(ex.Message, "Oboe Helper");
            return 1;
        }
    }
    Tray(int number, string[] args) {
        port = number;
        trial = Array.IndexOf(args,"--trial") >= 0;
        url = "http://127.0.0.1:" + port + "/";
        open = Array.IndexOf(args,"--no-browser") < 0;
        if (Healthy()) { if (open) Dashboard(); return; }
        var menu = new ContextMenuStrip();
        menu.Items.Add("Open dashboard", null, delegate { Dashboard(); });
        login.Checked = File.Exists(startup);
        login.Click += ToggleLogin;
        menu.Items.Add(login);
        preview.Click += Install;
        menu.Items.Add(preview);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Quit Oboe Helper", null, delegate { quit = true; });
        icon.ContextMenuStrip = menu;
        using (var bitmap = new Bitmap(32,32))
        using (var surface = Graphics.FromImage(bitmap))
        using (var background = new SolidBrush(Color.FromArgb(35,77,62)))
        using (var pen = new Pen(Color.White,3)) {
            surface.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            surface.FillEllipse(background,0,0,31,31);
            surface.DrawEllipse(pen,8,5,15,21);
            var handle = bitmap.GetHicon();
            icon.Icon = (Icon)Icon.FromHandle(handle).Clone();
            DestroyIcon(handle);
        }
        icon.Text = "Oboe Helper";
        icon.BalloonTipClicked += delegate { Dashboard(); };
        icon.DoubleClick += delegate { Dashboard(); };
        Start();
        icon.Visible = true;
        if (Array.IndexOf(args,"--watch-stdin") >= 0)
            new Thread(() => { Console.ReadLine(); quit = true; }) { IsBackground = true }.Start();
        timer.Interval = 350;
        timer.Tick += Tick;
        timer.Start();
    }
    bool Healthy(string version = null) {
        try {
            var request = (HttpWebRequest)WebRequest.Create(url+"health");
            request.Proxy = null;
            request.Timeout = request.ReadWriteTimeout = 500;
            request.AllowAutoRedirect = false;
            using (var response = request.GetResponse())
            using (var reader = new StreamReader(response.GetResponseStream())) {
                char[] text = new char[4096];
                string result = new string(text, 0, reader.ReadBlock(text,0,text.Length));
                return result.Contains("\"oboe-helper\"") && (version == null || result.Contains("\"version\": \""+version+"\""));
            }
        } catch (WebException) { return false; }
    }
    void Dashboard() {
        try { Process.Start(url); }
        catch { MessageBox.Show("Open " + url + " in your browser.", "Oboe Helper"); }
    }
    void ToggleLogin(object sender, EventArgs e) {
        try {
            if (login.Checked) File.Delete(startup);
            else {
                dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                dynamic shortcut = shell.CreateShortcut(startup);
                shortcut.TargetPath = Application.ExecutablePath;
                shortcut.WorkingDirectory = root;
                shortcut.Arguments = "--no-browser";
                shortcut.Save();
            }
        } catch { MessageBox.Show("Could not change your Startup shortcut.", "Oboe Helper"); }
        login.Checked = File.Exists(startup);
    }
    Process Run(string args, bool server = false) {
        var info = new ProcessStartInfo(Path.Combine(root,server ? @"runtime\Oboe Helper.exe" : @"runtime\python.exe"), server ? args : "-B -u " + args) {
            WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
        };
        string browsers = Path.Combine(root,"browsers");
        string shared = Path.Combine(root,"previous-browsers.txt");
        if (!Directory.Exists(browsers) && File.Exists(shared) && server)
            browsers = File.ReadAllText(shared);
        info.EnvironmentVariables["PLAYWRIGHT_BROWSERS_PATH"] = browsers;
        if (server) info.EnvironmentVariables["OBOE_TRAY_UPGRADE"]=switchKey;
        var p = Process.Start(info);
        if (server) p.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e) {
            string prefix = "OBOE_NOTICE_"+switchKey+" ";
            if (e.Data != null && e.Data.StartsWith(prefix, StringComparison.Ordinal))
                Interlocked.Exchange(ref notice, e.Data.Substring(prefix.Length));
            if (e.Data != null && e.Data.StartsWith("OBOE_SWITCH_"+switchKey+" ")) next = e.Data;
        };
        p.BeginOutputReadLine();
        p.BeginErrorReadLine();
        return p;
    }
    string Marker { get { return Path.Combine(root,"previews.enabled"); } }
    void Start() {
        bool enabled = File.Exists(Marker);
        preview.Text = enabled ? "Disable previews" : "Enable previews…";
        service = Run(port.ToString() + (enabled ? " --preview" : ""), true);
        deadline = DateTime.UtcNow.AddSeconds(25);
        ready = false;
    }
    void Install(object sender, EventArgs e) {
        try {
            if (File.Exists(Marker)) {
                File.Delete(Marker);
                Restart();
            } else if (MessageBox.Show("Download Chromium here and restart the helper when ready? This interrupts active pages.", "Oboe Helper", MessageBoxButtons.OKCancel) == DialogResult.OK) {
                installer = Run("-m playwright install chromium");
                preview.Enabled = false;
                preview.Text = "Downloading Chromium…";
            }
        } catch (Exception ex) { MessageBox.Show(ex.Message,"Oboe Helper"); }
    }
    void Stop(Process p) {
        if (p == null) return;
        p.StandardInput.Close();
        if (!p.WaitForExit(3000)) p.Kill();
        p.Dispose();
    }
    void Restart() {
        Stop(service);
        service = null;
        Start();
        open = true;
    }
    void Switch(string message) {
        string[] parts = message.Split(' ');
        string dest = System.Text.Encoding.UTF8.GetString(Convert.FromBase64String(parts[1]));
        string exe = Path.Combine(dest, "Oboe Helper.exe");
        string sibling = Directory.GetParent(root.TrimEnd('\\')).FullName;
        if (!Directory.GetParent(dest).Parent.FullName.Equals(sibling, StringComparison.OrdinalIgnoreCase)
            || !Directory.GetParent(dest).Name.StartsWith("Oboe-v") || !File.Exists(exe)) return;
        Process child = null;
        try {
            string browsers = Path.Combine(root,"browsers");
            string shared = Path.Combine(root,"previous-browsers.txt");
            if (!Directory.Exists(browsers) && File.Exists(shared)) browsers = File.ReadAllText(shared);
            if (Directory.Exists(browsers)) File.WriteAllText(Path.Combine(dest,"previous-browsers.txt"),browsers);
            Stop(service); service = null;
            string childVersion = parts[2];
            var info = new ProcessStartInfo(exe,"--trial --no-browser --port "+port) {
                UseShellExecute=false, WorkingDirectory=dest
            };
            child = Process.Start(info);
            for (int i=0;i<50 && !child.HasExited;i++) {
                Thread.Sleep(500);
                if (!Healthy(childVersion)) continue;
                Thread.Sleep(700);
                if (child.HasExited || !Healthy(childVersion)) continue;
                quit = true;
                if (File.Exists(startup)) {
                    dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                    dynamic shortcut = shell.CreateShortcut(startup);
                    if (String.Equals(shortcut.TargetPath,Application.ExecutablePath,StringComparison.OrdinalIgnoreCase)) {
                        shortcut.TargetPath = exe;
                        shortcut.WorkingDirectory = dest;
                        shortcut.Arguments = "--no-browser --port "+port;
                        shortcut.Save();
                    }
                }
                return;
            }
        } catch (Exception ex) {
            if (quit) MessageBox.Show(ex.Message,"Update succeeded. Check the sign-in shortcut.");
        } finally {
            if (!quit) {
                if (child != null && !child.HasExited) { child.Kill(); child.WaitForExit(4000); }
                if (service == null) Start();
                icon.ShowBalloonTip(5000,"Update failed","Restoring the previous helper.",ToolTipIcon.Warning);
            }
            if (child != null) child.Dispose();
        }
    }
    void Tick(object sender, EventArgs e) {
        timer.Stop();
        try {
            if (!quit && next != null && installer == null) {
                string message = next; next = null;
                Switch(message);
            }
            if (quit) { ExitThread(); return; }
            if (service.HasExited || (!ready && DateTime.UtcNow > deadline))
                throw new Exception("Cannot start Oboe Helper. Check that the ZIP is fully extracted and port " + port + " is free.");
            if (!ready && Healthy()) { ready = true; trial = false; if (open) Dashboard(); }
            if (ready) {
                string message = Interlocked.Exchange(ref notice, null);
                if (!String.IsNullOrEmpty(message))
                    icon.ShowBalloonTip(10000, "Updates available", message + ". Click to review in Oboe Helper.", ToolTipIcon.Info);
            }
            if (installer != null && installer.HasExited) {
                bool ok = installer.ExitCode == 0;
                installer.Dispose();
                installer = null;
                preview.Enabled = true;
                preview.Text = "Enable previews…";
                if (ok) {
                    File.WriteAllText(Marker,"");
                    Restart();
                } else MessageBox.Show("Download failed. Check internet access and free space, then try again.", "Oboe Helper");
            }
            timer.Start();
        } catch (Exception ex) { if (!trial) MessageBox.Show(ex.Message,"Oboe Helper"); ExitThread(); }
    }
    protected override void Dispose(bool disposing) {
        if (disposing) {
            timer.Dispose();
            icon.Dispose();
            Stop(service);
            service = null;
            Stop(installer);
            installer = null;
        }
        base.Dispose(disposing);
    }
}
