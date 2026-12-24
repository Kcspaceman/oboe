// The listener embeds the packaged CPython runtime. Only the Oboe service
// is started here. The normal Python executable runs isolated preview jobs.
using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
[assembly: AssemblyTitle("Oboe Helper")]
[assembly: AssemblyProduct("Oboe Helper")]
[assembly: AssemblyDescription("Oboe Helper for Newton")]
class Server {
    [DllImport("python312.dll", CallingConvention=CallingConvention.Cdecl, ExactSpelling=true)]
    static extern int Py_Main(int argc, IntPtr argv);

    static int Main(string[] args) {
        int port;
        if (args.Length < 1 || args.Length > 2 || !int.TryParse(args[0],out port)
            || port < 1 || port > 65535 || (args.Length == 2 && args[1] != "--preview")) return 2;
        string runtime = AppDomain.CurrentDomain.BaseDirectory;
        string root = Directory.GetParent(runtime.TrimEnd('\\')).FullName;
        bool local = Environment.GetEnvironmentVariable("OBOE_TEST_LOOPBACK") == "1";
        var words = new System.Collections.Generic.List<string> {
            Path.Combine(runtime,"python.exe"), "-B", "-u",
            Path.Combine(root,@"tooling\scripts\serve_oboe_helper.py"),
            "--watch-stdin", "--bind", local ? "127.0.0.1" : "0.0.0.0", "--port", port.ToString()
        };
        if (local) words.AddRange(new string[] { "--discovery-port", "0" });
        if (args.Length == 2) words.Add("--preview");
        IntPtr vector = Marshal.AllocHGlobal((words.Count+1)*IntPtr.Size);
        int count=0;
        try {
            for (;count<words.Count;count++)
                Marshal.WriteIntPtr(vector,count*IntPtr.Size,Marshal.StringToHGlobalUni(words[count]));
            Marshal.WriteIntPtr(vector,count*IntPtr.Size,IntPtr.Zero);
            return Py_Main(count,vector);
        } finally {
            for (int i=0;i<count;i++) Marshal.FreeHGlobal(Marshal.ReadIntPtr(vector,i*IntPtr.Size));
            Marshal.FreeHGlobal(vector);
        }
    }
}
