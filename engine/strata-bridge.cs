// engine/strata-bridge.cs — the Windows engine program, a port of bridge/core.py (decision D7:
// full C# port, no bundled Python). LM Studio starts it the way it starts llama-server:
//
//     strata-bridge.exe --model <gguf> --host 127.0.0.1 --port <p> --api-key <k> [--...]
//
// Designed for CTO, 2026. In memory of J.J., N.O. and other absent friends.
//
// For a model listed in bridge.json (next to this exe) it answers LM Studio's engine protocol
// (GET /health, GET /props, POST /v1/chat/completions, proxy everything else) by forwarding to
// the upstream declared there. Any other model is handed to the fallback llama-server.
//
// Build with the C# compiler that ships with Windows (C# 5 — no extra toolchain):
//     powershell -ExecutionPolicy Bypass -File engine\build.ps1
// or directly:
//     %WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:exe
//         /reference:System.Management.dll /out:engine\strata-bridge.exe engine\strata-bridge.cs
//
// Fidelity notes (divergences from bridge/core.py, all deliberate):
//  - C# 5 / .NET Framework 4.x BCL only, so there is no System.Text.Json: MiniJson below is a
//    small parser/serializer for the subset of JSON that appears here. Output is UTF-8 native
//    instead of Python's ensure_ascii escaping — wire-compatible, both are valid JSON.
//  - FileLock uses LockFileEx instead of msvcrt.locking (.NET has no CRT file descriptors).
//    The Python and C# engines never share a run/ directory, so the two lock dialects never
//    meet on the same file.
//  - listener_pid parses `netstat -ano -p tcp` (no psutil). LISTEN rows are recognized by the
//    all-zero remote port, which keeps it working on localized Windows (no "LISTENING" string).
//  - spawn_detached calls CreateProcess directly and hands the child an inheritable log-file
//    handle. .NET's Process redirection would use pipes that can fill up and stall a long-lived
//    managed upstream (Strata logs its whole model load).
//  - No signal handling: Windows has no user signals and LM Studio hard-kills engines anyway
//    (Phase 0 finding F16); managed-upstream cleanup relies on stale-managed reaping instead,
//    and on_unload is therefore never wired.
//  - The fallback path starts llama-server with inherited std handles and mirrors its exit code
//    (execv has no Windows equivalent; the wire behaviour LM Studio sees is the same).
//  - Malformed JSON from an upstream /props is treated as "not reachable" instead of crashing
//    the request thread.
using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Management;
using System.Net;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

// ===================================================================================== MiniJson
// A tiny JSON parser/serializer: objects -> Dictionary<string, object>, arrays -> List<object>,
// numbers -> long or double, strings, bool, null. Enough for bridge.json, managed.json and the
// OpenAI payloads this engine shuttles.
static class MiniJson
{
    public static object Parse(string s)
    {
        int i = 0;
        object o = ParseValue(s, ref i);
        SkipWs(s, ref i);
        return o;
    }

    static void SkipWs(string s, ref int i)
    {
        while (i < s.Length && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n' || s[i] == '\r')) i++;
    }

    static object ParseValue(string s, ref int i)
    {
        SkipWs(s, ref i);
        if (i >= s.Length) throw new FormatException("unexpected end of JSON");
        char c = s[i];
        if (c == '{') return ParseObject(s, ref i);
        if (c == '[') return ParseArray(s, ref i);
        if (c == '"') return ParseString(s, ref i);
        if (Literal(s, i, "true")) { i += 4; return true; }
        if (Literal(s, i, "false")) { i += 5; return false; }
        if (Literal(s, i, "null")) { i += 4; return null; }
        return ParseNumber(s, ref i);
    }

    static bool Literal(string s, int i, string lit)
    {
        return i + lit.Length <= s.Length && s.IndexOf(lit, i, lit.Length, StringComparison.Ordinal) == i;
    }

    static Dictionary<string, object> ParseObject(string s, ref int i)
    {
        Dictionary<string, object> d = new Dictionary<string, object>();
        i++; // '{'
        SkipWs(s, ref i);
        if (i < s.Length && s[i] == '}') { i++; return d; }
        while (true)
        {
            SkipWs(s, ref i);
            if (i >= s.Length || s[i] != '"') throw new FormatException("expected a JSON key");
            string k = ParseString(s, ref i);
            SkipWs(s, ref i);
            if (i >= s.Length || s[i] != ':') throw new FormatException("expected ':'");
            i++;
            d[k] = ParseValue(s, ref i);
            SkipWs(s, ref i);
            if (i < s.Length && s[i] == ',') { i++; continue; }
            if (i < s.Length && s[i] == '}') { i++; return d; }
            throw new FormatException("expected ',' or '}'");
        }
    }

    static List<object> ParseArray(string s, ref int i)
    {
        List<object> l = new List<object>();
        i++; // '['
        SkipWs(s, ref i);
        if (i < s.Length && s[i] == ']') { i++; return l; }
        while (true)
        {
            l.Add(ParseValue(s, ref i));
            SkipWs(s, ref i);
            if (i < s.Length && s[i] == ',') { i++; continue; }
            if (i < s.Length && s[i] == ']') { i++; return l; }
            throw new FormatException("expected ',' or ']'");
        }
    }

    static string ParseString(string s, ref int i)
    {
        i++; // opening quote
        StringBuilder sb = new StringBuilder();
        while (i < s.Length)
        {
            char c = s[i];
            if (c == '"') { i++; return sb.ToString(); }
            if (c != '\\') { sb.Append(c); i++; continue; }
            i++;
            if (i >= s.Length) break;
            char e = s[i];
            i++;
            switch (e)
            {
                case '"': sb.Append('"'); break;
                case '\\': sb.Append('\\'); break;
                case '/': sb.Append('/'); break;
                case 'b': sb.Append('\b'); break;
                case 'f': sb.Append('\f'); break;
                case 'n': sb.Append('\n'); break;
                case 'r': sb.Append('\r'); break;
                case 't': sb.Append('\t'); break;
                case 'u':
                    if (i + 4 > s.Length) throw new FormatException("bad \\u escape");
                    int cp = int.Parse(s.Substring(i, 4), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                    i += 4;
                    if (cp >= 0xD800 && cp <= 0xDBFF && i + 6 <= s.Length && s[i] == '\\' && s[i + 1] == 'u')
                    {
                        int lo = int.Parse(s.Substring(i + 2, 4), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
                        if (lo >= 0xDC00 && lo <= 0xDFFF)
                        {
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                            i += 6;
                        }
                    }
                    try { sb.Append(char.ConvertFromUtf32(cp)); }
                    catch { sb.Append((char)cp); } // lone surrogate: keep it as-is rather than die
                    break;
                default: throw new FormatException("bad escape \\" + e);
            }
        }
        throw new FormatException("unterminated string");
    }

    static object ParseNumber(string s, ref int i)
    {
        int start = i;
        if (i < s.Length && (s[i] == '-' || s[i] == '+')) i++;
        while (i < s.Length)
        {
            char c = s[i];
            if ((c >= '0' && c <= '9') || c == '.' || c == 'e' || c == 'E' || c == '+' || c == '-') i++;
            else break;
        }
        if (i == start) throw new FormatException("expected a JSON value");
        string num = s.Substring(start, i - start);
        if (num.IndexOf('.') < 0 && num.IndexOf('e') < 0 && num.IndexOf('E') < 0)
        {
            long lv;
            if (long.TryParse(num, NumberStyles.Integer, CultureInfo.InvariantCulture, out lv)) return lv;
        }
        double dv;
        if (double.TryParse(num, NumberStyles.Float, CultureInfo.InvariantCulture, out dv)) return dv;
        throw new FormatException("bad number " + num);
    }

    // ------------------------------------------------------------- serialize
    public static string Serialize(object o)
    {
        StringBuilder sb = new StringBuilder();
        Write(sb, o);
        return sb.ToString();
    }

    static void Write(StringBuilder sb, object o)
    {
        if (o == null) sb.Append("null");
        else if (o is bool) sb.Append((bool)o ? "true" : "false");
        else if (o is long) sb.Append(((long)o).ToString(CultureInfo.InvariantCulture));
        else if (o is int) sb.Append(((int)o).ToString(CultureInfo.InvariantCulture));
        else if (o is double) sb.Append(((double)o).ToString("R", CultureInfo.InvariantCulture));
        else if (o is string) WriteString(sb, (string)o);
        else if (o is Dictionary<string, object>)
        {
            Dictionary<string, object> d = (Dictionary<string, object>)o;
            sb.Append('{');
            bool first = true;
            foreach (KeyValuePair<string, object> kv in d)
            {
                if (!first) sb.Append(',');
                first = false;
                WriteString(sb, kv.Key);
                sb.Append(':');
                Write(sb, kv.Value);
            }
            sb.Append('}');
        }
        else if (o is IList)
        {
            IList l = (IList)o;
            sb.Append('[');
            for (int i = 0; i < l.Count; i++)
            {
                if (i > 0) sb.Append(',');
                Write(sb, l[i]);
            }
            sb.Append(']');
        }
        else throw new ArgumentException("cannot serialize " + o.GetType());
    }

    static void WriteString(StringBuilder sb, string s)
    {
        sb.Append('"');
        for (int i = 0; i < s.Length; i++)
        {
            char c = s[i];
            switch (c)
            {
                case '"': sb.Append("\\\""); break;
                case '\\': sb.Append("\\\\"); break;
                case '\b': sb.Append("\\b"); break;
                case '\f': sb.Append("\\f"); break;
                case '\n': sb.Append("\\n"); break;
                case '\r': sb.Append("\\r"); break;
                case '\t': sb.Append("\\t"); break;
                default:
                    if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                    else sb.Append(c);
                    break;
            }
        }
        sb.Append('"');
    }

    // ------------------------------------------------------------- accessors
    public static object Get(Dictionary<string, object> d, string k)
    {
        object o;
        return d != null && d.TryGetValue(k, out o) ? o : null;
    }

    public static string Str(Dictionary<string, object> d, string k)
    {
        object o = Get(d, k);
        return o is string ? (string)o : null;
    }

    // Python truthiness for JSON values (None/0/""/[]/{} falsy, everything else true).
    public static bool IsTruthy(object o)
    {
        if (o == null) return false;
        if (o is bool) return (bool)o;
        if (o is long) return (long)o != 0;
        if (o is double) return (double)o != 0;
        if (o is string) return ((string)o).Length > 0;
        if (o is IList) return ((IList)o).Count > 0;
        if (o is IDictionary) return ((IDictionary)o).Count > 0;
        return true;
    }

    public static bool Truth(Dictionary<string, object> d, string k)
    {
        return IsTruthy(Get(d, k));
    }

    public static long Num(Dictionary<string, object> d, string k, long def)
    {
        object o = Get(d, k);
        if (o is long) return (long)o;
        if (o is double) return (long)(double)o;
        return def;
    }

    public static double Dbl(Dictionary<string, object> d, string k, double def)
    {
        object o = Get(d, k);
        if (o is double) return (double)o;
        if (o is long) return (long)o;
        return def;
    }

    public static long ToLong(object o)
    {
        if (o is long) return (long)o;
        if (o is double) return (long)(double)o;
        return 0;
    }

    public static void SetDefault(Dictionary<string, object> d, string k, object v)
    {
        if (!d.ContainsKey(k)) d[k] = v;
    }

    public static Dictionary<string, object> Copy(Dictionary<string, object> d)
    {
        Dictionary<string, object> r = new Dictionary<string, object>();
        if (d != null)
            foreach (KeyValuePair<string, object> kv in d) r[kv.Key] = kv.Value;
        return r;
    }
}

// ===================================================================================== Win32
// The handful of native calls this engine needs: an exclusive non-blocking file lock
// (LockFileEx), process spawning with an inherited log-file handle (CreateProcess), and
// netstat-free process queries (via WMI/netstat below).
static class Win32
{
    [StructLayout(LayoutKind.Sequential)]
    public struct OVERLAPPED
    {
        public IntPtr Internal;
        public IntPtr InternalHigh;
        public int Offset;
        public int OffsetHigh;
        public IntPtr hEvent;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct SECURITY_ATTRIBUTES
    {
        public int nLength;
        public IntPtr lpSecurityDescriptor;
        [MarshalAs(UnmanagedType.Bool)] public bool bInheritHandle;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct STARTUPINFO
    {
        public int cb;
        public string lpReserved;
        public string lpDesktop;
        public string lpTitle;
        public int dwX;
        public int dwY;
        public int dwXSize;
        public int dwYSize;
        public int dwXCountChars;
        public int dwYCountChars;
        public int dwFillAttribute;
        public int dwFlags;
        public short wShowWindow;
        public short cbReserved2;
        public IntPtr lpReserved2;
        public IntPtr hStdInput;
        public IntPtr hStdOutput;
        public IntPtr hStdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PROCESS_INFORMATION
    {
        public IntPtr hProcess;
        public IntPtr hThread;
        public int dwProcessId;
        public int dwThreadId;
    }

    const int LOCKFILE_EXCLUSIVE_LOCK = 0x2;
    const int LOCKFILE_FAIL_IMMEDIATELY = 0x1;
    const int STARTF_USESTDHANDLES = 0x100;
    const int CREATE_NO_WINDOW = 0x08000000;
    const uint GENERIC_READ = 0x80000000;
    const uint GENERIC_WRITE = 0x40000000;
    const uint FILE_SHARE_READ = 0x1;
    const uint FILE_SHARE_WRITE = 0x2;
    const uint OPEN_ALWAYS = 4;
    const uint FILE_ATTRIBUTE_NORMAL = 0x80;

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool LockFileEx(IntPtr hFile, int dwFlags, int dwReserved, int nNumberOfBytesToLockLow,
                                  int nNumberOfBytesToLockHigh, ref OVERLAPPED lpOverlapped);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool UnlockFileEx(IntPtr hFile, int dwReserved, int nNumberOfBytesToUnlockLow,
                                    int nNumberOfBytesToUnlockHigh, ref OVERLAPPED lpOverlapped);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateProcess(string lpApplicationName, string lpCommandLine,
                                     IntPtr lpProcessAttributes, IntPtr lpThreadAttributes, bool bInheritHandles,
                                     int dwCreationFlags, IntPtr lpEnvironment, string lpCurrentDirectory,
                                     ref STARTUPINFO lpStartupInfo, out PROCESS_INFORMATION lpProcessInformation);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateFileW(string lpFileName, uint dwDesiredAccess, uint dwShareMode,
                                     ref SECURITY_ATTRIBUTES lpSecurityAttributes, int dwCreationDisposition,
                                     uint dwFlagsAndAttributes, IntPtr hTemplateFile);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr hObject);

    // Start a process that outlives the caller, with its stdout+stderr appended to logPath
    // (the shim.spawn_detached equivalent). Returns the child pid.
    public static int SpawnDetached(List<string> argv, string cwd, string logPath)
    {
        if (argv == null || argv.Count == 0) throw new ArgumentException("empty argv");
        string app = Path.IsPathRooted(argv[0]) ? Path.GetFullPath(argv[0]) : null;
        StringBuilder cmd = new StringBuilder(QuoteArg(argv[0]));
        for (int i = 1; i < argv.Count; i++) cmd.Append(' ').Append(QuoteArg(argv[i]));

        SECURITY_ATTRIBUTES sa = new SECURITY_ATTRIBUTES();
        sa.nLength = Marshal.SizeOf(typeof(SECURITY_ATTRIBUTES));
        sa.lpSecurityDescriptor = IntPtr.Zero;
        sa.bInheritHandle = true;

        IntPtr hLog = IntPtr.Zero;
        IntPtr hNul = IntPtr.Zero;
        if (logPath != null)
        {
            hLog = CreateFileW(logPath, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, ref sa,
                               (int)OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, IntPtr.Zero);
            if (hLog == IntPtr.Zero || hLog == new IntPtr(-1))
                throw new IOException("cannot open log file " + logPath + " (err " +
                                      Marshal.GetLastWin32Error().ToString(CultureInfo.InvariantCulture) + ")");
        }
        // stdin = the NUL device, so the child sees EOF there (subprocess.DEVNULL equivalent)
        hNul = CreateFileW("NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, ref sa, 3 /*OPEN_EXISTING*/,
                           FILE_ATTRIBUTE_NORMAL, IntPtr.Zero);

        STARTUPINFO si = new STARTUPINFO();
        si.cb = Marshal.SizeOf(typeof(STARTUPINFO));
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = hNul;
        si.hStdOutput = hLog;
        si.hStdError = hLog;

        PROCESS_INFORMATION pi;
        string dir = (!string.IsNullOrEmpty(cwd) && Directory.Exists(cwd)) ? cwd : null;
        if (!CreateProcess(app, cmd.ToString(), IntPtr.Zero, IntPtr.Zero, true, CREATE_NO_WINDOW,
                           IntPtr.Zero, dir, ref si, out pi))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        int pid = pi.dwProcessId;
        CloseHandle(pi.hProcess);
        CloseHandle(pi.hThread);
        if (hLog != IntPtr.Zero) CloseHandle(hLog);
        if (hNul != IntPtr.Zero) CloseHandle(hNul);
        return pid;
    }

    // Windows command-line quoting (the rule documented for CreateProcess).
    static string QuoteArg(string a)
    {
        bool need = a.Length == 0;
        for (int k = 0; k < a.Length && !need; k++)
        {
            char c = a[k];
            if (c == ' ' || c == '\t' || c == '"') need = true;
        }
        if (!need) return a;
        StringBuilder sb = new StringBuilder();
        sb.Append('"');
        int back = 0;
        for (int k = 0; k < a.Length; k++)
        {
            char c = a[k];
            if (c == '\\') { back++; continue; }
            if (c == '"') { sb.Append('\\', back * 2 + 1); sb.Append('"'); back = 0; continue; }
            sb.Append('\\', back);
            sb.Append(c);
            back = 0;
        }
        sb.Append('\\', back);
        sb.Append('"');
        return sb.ToString();
    }

    public static string QuoteArgs(string[] argv)
    {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < argv.Length; i++)
        {
            if (i > 0) sb.Append(' ');
            sb.Append(QuoteArg(argv[i]));
        }
        return sb.ToString();
    }

    // The shim.FileLock equivalent: a blocking exclusive lock on one byte of the file.
    // (Python uses msvcrt.locking; .NET has no CRT file descriptors, so this uses LockFileEx.
    //  The two engine implementations never share a run/ directory, so they never meet.)
    public class FileLock : IDisposable
    {
        FileStream _f;

        public FileLock(string path)
        {
            while (true)
            {
                try
                {
                    _f = new FileStream(path, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.ReadWrite);
                    _f.Seek(0, SeekOrigin.Begin);
                    OVERLAPPED ov = new OVERLAPPED();
                    if (LockFileEx(_f.SafeFileHandle.DangerousGetHandle(),
                                   LOCKFILE_EXCLUSIVE_LOCK | LOCKFILE_FAIL_IMMEDIATELY, 0, 1, 0, ref ov))
                        return;
                    _f.Close();
                    _f = null;
                }
                catch
                {
                    if (_f != null) { try { _f.Close(); } catch { } _f = null; }
                }
                Thread.Sleep(50); // retry forever, like FileLock(path) with timeout=None
            }
        }

        public void Dispose()
        {
            if (_f == null) return;
            try
            {
                _f.Seek(0, SeekOrigin.Begin);
                OVERLAPPED ov = new OVERLAPPED();
                UnlockFileEx(_f.SafeFileHandle.DangerousGetHandle(), 0, 1, 0, ref ov);
            }
            catch { }
            try { _f.Close(); } catch { }
            _f = null;
        }
    }
}

// ===================================================================================== Program
static class Program
{
    // The directory this exe lives in: bridge.json, run/ and the logs are resolved against it.
    public static string HERE;

    public static void Main(string[] argv)
    {
        HERE = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory).TrimEnd('\\', '/');
        string cfgPath = Path.Combine(HERE, "bridge.json");
        Dictionary<string, object> cfg;
        try
        {
            cfg = MiniJson.Parse(File.ReadAllText(cfgPath, Encoding.UTF8)) as Dictionary<string, object>;
        }
        catch (Exception e)
        {
            Fail("cannot read " + cfgPath + ": " + e.Message, 1);
            return;
        }
        if (cfg == null) { Fail("bridge.json in " + HERE + " is not a JSON object", 1); return; }
        NormalizeConfig(cfg);

        string model = Opt(argv, "--model", null);
        Dictionary<string, object> entry = FindEntry(cfg, model);
        if (entry == null) { RunFallback(cfg, argv); return; } // not a listed model: real llama-server

        Engine eng = new Engine(argv, cfg, entry);
        Thread watch = new Thread(eng.Watch);
        watch.IsBackground = true;
        watch.Name = "watch";
        watch.Start();
        eng.Serve();
    }

    static void Fail(string msg, int code)
    {
        try { Console.Error.WriteLine("strata-bridge: " + msg); Console.Error.Flush(); } catch { }
        Environment.Exit(code);
    }

    // The parse_args.opt equivalent: the first "--name value" pair, else the default.
    public static string Opt(string[] args, string name, string def)
    {
        for (int i = 0; i < args.Length - 1; i++)
            if (args[i] == name) return args[i + 1];
        return def;
    }

    // load_config: api_key_env -> environment, kind default (openai for match_all profiles).
    static void NormalizeConfig(Dictionary<string, object> cfg)
    {
        IList models = MiniJson.Get(cfg, "models") as IList;
        if (models == null) return;
        foreach (object mo in models)
        {
            Dictionary<string, object> m = mo as Dictionary<string, object>;
            if (m == null) continue;
            object ak = MiniJson.Get(m, "api_key");
            bool noKey = ak == null || (ak is string && ((string)ak).Length == 0);
            string envName = MiniJson.Str(m, "api_key_env");
            if (noKey && envName != null)
            {
                string v = Environment.GetEnvironmentVariable(envName);
                m["api_key"] = v ?? "";
            }
            if (!m.ContainsKey("kind"))
                m["kind"] = MiniJson.Truth(m, "match_all") ? "openai" : "strata";
        }
    }

    // find_entry: match_all, then realpath equality, then the installer's models/strata/<name>/
    // folder (Windows hard links and cross-volume copies do not resolve to the original path,
    // so without this rule they would fall through to llama-server).
    static Dictionary<string, object> FindEntry(Dictionary<string, object> cfg, string modelPath)
    {
        if (string.IsNullOrEmpty(modelPath)) return null;
        string real;
        try { real = Path.GetFullPath(modelPath); }
        catch { real = modelPath; }
        IList models = MiniJson.Get(cfg, "models") as IList;
        if (models == null) return null;
        foreach (object mo in models)
        {
            Dictionary<string, object> m = mo as Dictionary<string, object>;
            if (m == null) continue;
            if (MiniJson.Truth(m, "match_all")) return m;
            string gguf = MiniJson.Str(m, "gguf");
            if (gguf != null)
            {
                try
                {
                    if (string.Equals(Path.GetFullPath(gguf), real, StringComparison.OrdinalIgnoreCase)) return m;
                }
                catch { }
            }
            string dir = Path.GetDirectoryName(real);
            string parent = dir == null ? null : Path.GetFileName(dir);
            string grand = dir == null ? null : Path.GetFileName(Path.GetDirectoryName(dir));
            if (parent != null && parent == MiniJson.Str(m, "name") && grand == "strata") return m;
        }
        return null;
    }

    // Hand every model that is not listed in bridge.json to LM Studio's real llama-server.
    static void RunFallback(Dictionary<string, object> cfg, string[] argv)
    {
        string exe = Path.Combine(HERE, "llama-server-fallback.exe");
        if (!File.Exists(exe))
        {
            string fb = MiniJson.Str(cfg, "fallback_backend");
            exe = Path.Combine(fb ?? "", "llama-server.exe");
        }
        if (!File.Exists(exe))
            Fail("this model is not in bridge.json and no fallback llama-server was found", 1);
        try
        {
            ProcessStartInfo psi = new ProcessStartInfo();
            psi.FileName = exe;
            psi.Arguments = Win32.QuoteArgs(argv);
            psi.UseShellExecute = false; // inherit our std handles, like execv does
            using (Process p = Process.Start(psi))
            {
                p.WaitForExit();
                Environment.Exit(p.ExitCode);
            }
        }
        catch (Exception e)
        {
            Fail("cannot run the fallback llama-server: " + e.Message, 1);
        }
    }
}

// ===================================================================================== Engine
class Engine
{
    readonly string[] Args;
    readonly Dictionary<string, object> Cfg;
    readonly Dictionary<string, object> Entry;
    readonly string Model;
    readonly string Key;
    readonly string Name;
    readonly string Expected;    // the id the upstream actually serves; "serves" in bridge.json when the entry was renamed (split-host)
    readonly string UpstreamUrl;   // base url without a trailing slash
    readonly int UpstreamPort;
    readonly int Port;             // the port LM Studio talks to us on
    readonly double WaitS;
    readonly bool StopOnUnload;    // kept for parity; never used (no signals on Windows)
    readonly List<long> ProtectedPorts;
    readonly string RunDir;
    readonly string ManagedPath;
    readonly string LockPath;
    readonly string LogPath;
    readonly object LogLock = new object();

    public Engine(string[] args, Dictionary<string, object> cfg, Dictionary<string, object> entry)
    {
        Args = args;
        Cfg = cfg;
        Entry = entry;
        Model = Program.Opt(args, "--model", null);
        Key = Program.Opt(args, "--api-key", null);
        Name = MiniJson.Str(entry, "name");
        string serves = MiniJson.Str(entry, "serves");
        Expected = string.IsNullOrEmpty(serves) ? Name : serves;

        string urlStr = MiniJson.Str(entry, "url");
        if (string.IsNullOrEmpty(urlStr)) urlStr = "http://127.0.0.1:8080";
        UpstreamUrl = urlStr.TrimEnd('/');
        // A trailing /v1 (Strata's UI shows the API base with it attached; tunnel urls get pasted
        // that way) would produce /v1/v1/... - the paths below already include /v1. The Python side
        // normalizes at input; this is the defense for hand-edited bridge.json.
        if (UpstreamUrl.EndsWith("/v1", StringComparison.OrdinalIgnoreCase))
            UpstreamUrl = UpstreamUrl.Substring(0, UpstreamUrl.Length - 3).TrimEnd('/');
        Uri uri = new Uri(UpstreamUrl);
        UpstreamPort = uri.Port; // Uri applies the scheme default (80/443), like port_of

        string portStr = Program.Opt(args, "--port", null);
        if (portStr == null) Fail1("--port is required");
        Port = int.Parse(portStr, CultureInfo.InvariantCulture);

        WaitS = MiniJson.Dbl(cfg, "wait_for_strata_s", 600);
        object sou = MiniJson.Get(cfg, "stop_on_unload");
        StopOnUnload = sou == null ? true : MiniJson.IsTruthy(sou);
        ProtectedPorts = new List<long>();
        IList pl = MiniJson.Get(cfg, "protected_ports") as IList;
        if (pl != null)
            foreach (object p in pl) ProtectedPorts.Add(MiniJson.ToLong(p));

        string logDir = MiniJson.Str(cfg, "log_dir");
        if (string.IsNullOrEmpty(logDir)) logDir = Program.HERE;
        try { Directory.CreateDirectory(logDir); } catch { }
        LogPath = Path.Combine(logDir, "strata-bridge.log");
        RunDir = Path.Combine(Program.HERE, "run");
        try { Directory.CreateDirectory(RunDir); } catch { }
        ManagedPath = Path.Combine(RunDir, "managed.json");
        LockPath = Path.Combine(RunDir, "lock");

        Log("start: model=" + Model + " -> " + UpstreamUrl + " name=" + Name + " port=" + Port);
        if (string.IsNullOrEmpty(MiniJson.Str(Entry, "api_key")) && RefreshKeyFromLaunch())
            Log("api key: taken from Strata's run config (strata-launch.json) - zero-config on this machine");
        ReapStale();
    }

    static void Fail1(string msg)
    {
        try { Console.Error.WriteLine("strata-bridge: " + msg); Console.Error.Flush(); } catch { }
        Environment.Exit(1);
    }

    // ------------------------------------------------------------------------------------- logging
    void Log(string msg)
    {
        try
        {
            lock (LogLock)
            {
                File.AppendAllText(LogPath,
                    "[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "] " + msg + "\n", Encoding.UTF8);
            }
        }
        catch { }
    }

    // End this engine (give_up): before it is healthy LM Studio reports a failed load (and logs
    // the message); after, LM Studio drops the model.
    void GiveUp(string msg, int code)
    {
        Log((code == 0 ? "exiting: " : "giving up: ") + msg);
        try { Console.Error.WriteLine("strata-bridge: " + msg); Console.Error.Flush(); } catch { }
        Environment.Exit(code);
    }

    // Python-ish formatting for log/message parity.
    static string PyStr(object o)
    {
        if (o == null) return "None";
        if (o is bool) return ((bool)o) ? "True" : "False";
        if (o is double) return ((double)o).ToString("R", CultureInfo.InvariantCulture);
        return o.ToString();
    }

    static string PyRepr(object o)
    {
        if (o == null) return "None";
        if (o is bool) return ((bool)o) ? "True" : "False";
        if (o is string)
            return "'" + ((string)o).Replace("\\", "\\\\").Replace("'", "\\'") + "'";
        return PyStr(o);
    }

    static double NowS()
    {
        return (DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds;
    }

    static string FmtWait(double w)
    {
        if (w == Math.Floor(w) && w >= long.MinValue && w <= long.MaxValue)
            return ((long)w).ToString(CultureInfo.InvariantCulture);
        return w.ToString("R", CultureInfo.InvariantCulture);
    }

    // ------------------------------------------------------------------------------------- upstream HTTP
    // Open a request to the upstream and return its response (any status code — this never
    // throws for a status, like http.client). Throws only when the upstream is unreachable.
    HttpWebResponse OpenUpstream(string method, string path, string body, int timeoutS)
    {
        HttpWebRequest req = (HttpWebRequest)WebRequest.Create(UpstreamUrl + path);
        req.Method = method;
        req.Timeout = timeoutS * 1000;
        req.ReadWriteTimeout = timeoutS * 1000;
        req.ContentType = "application/json";
        req.ServicePoint.Expect100Continue = false;
        string ak = MiniJson.Str(Entry, "api_key");
        if (!string.IsNullOrEmpty(ak)) req.Headers["Authorization"] = "Bearer " + ak;
        if (body != null)
        {
            byte[] b = Encoding.UTF8.GetBytes(body);
            req.ContentLength = b.Length;
            using (Stream s = req.GetRequestStream()) s.Write(b, 0, b.Length);
        }
        try
        {
            return (HttpWebResponse)req.GetResponse();
        }
        catch (WebException we)
        {
            HttpWebResponse r = we.Response as HttpWebResponse;
            if (r == null) throw;
            return r; // upstream answered with an error status: hand it back like http.client does
        }
    }

    string GetUpstreamText(string method, string path, string body, int timeoutS, out int code)
    {
        HttpWebResponse r = OpenUpstream(method, path, body, timeoutS);
        try
        {
            code = (int)r.StatusCode;
            using (Stream s = r.GetResponseStream())
                return new StreamReader(s, Encoding.UTF8).ReadToEnd();
        }
        finally { r.Close(); }
    }

    // ------------------------------------------------------------------------------------- api key self-heal
    // Strata rejects an api key with 405 + an authentication_error body ("Invalid or missing API
    // key"); OpenAI-standard upstreams use 401. body may be null (a stream never carries a plain rejection).
    static bool LooksLikeAuthRejection(int code, byte[] body)
    {
        if (code == 401) return true;
        if (code != 405 || body == null) return false;
        string s = Encoding.UTF8.GetString(body).ToLowerInvariant();
        return s.Contains("api key") || s.Contains("authentication_error");
    }

    const string AuthHint =
        "The upstream rejected the API key (stale or wrong?). On this machine: re-run install.ps1 " +
        "(it re-reads Strata's run config). From another machine: get the server's current key from " +
        "its admin, then run config.ps1 add-model --name <model> --api-key <key> and reload the " +
        "model in LM Studio. See TROUBLESHOOTING.md.";

    // Append the hint to an error JSON body so it reaches LM Studio's UI, not just the log.
    static byte[] AnnotateAuthError(byte[] data)
    {
        try
        {
            Dictionary<string, object> o =
                MiniJson.Parse(Encoding.UTF8.GetString(data)) as Dictionary<string, object>;
            Dictionary<string, object> err = o == null ? null : MiniJson.Get(o, "error") as Dictionary<string, object>;
            string msg = err == null ? null : MiniJson.Str(err, "message");
            if (msg == null) return data;
            err["message"] = msg + " - " + AuthHint;
            return Encoding.UTF8.GetBytes(MiniJson.Serialize(o));
        }
        catch { return data; }
    }

    // The live api key, straight from Strata's run config: strata-launch.json (written by the
    // installer, next to bridge.json) records each model's config path, and Strata rewrites the
    // key there whenever it rewrites the run config - so a same-machine bridge can always find
    // the current one. A split-host client has no such file; there the key must come from the
    // server admin (see AuthHint). Returns true when Entry's key changed. The key value is never logged.
    bool RefreshKeyFromLaunch()
    {
        try
        {
            Dictionary<string, object> launch = MiniJson.Parse(
                File.ReadAllText(Path.Combine(Program.HERE, "strata-launch.json"), Encoding.UTF8))
                as Dictionary<string, object>;
            if (launch == null || Name == null) return false;
            Dictionary<string, object> lm = MiniJson.Get(launch, "models") as Dictionary<string, object>;
            if (lm == null) return false;
            Dictionary<string, object> rec = MiniJson.Get(lm, Name) as Dictionary<string, object>;
            if (rec == null) return false;
            string cfgPath = MiniJson.Str(rec, "config");
            if (string.IsNullOrEmpty(cfgPath) || !File.Exists(cfgPath)) return false;
            Dictionary<string, object> rc = MiniJson.Parse(
                File.ReadAllText(cfgPath, Encoding.UTF8)) as Dictionary<string, object>;
            if (rc == null) return false;
            string fresh = MiniJson.Str(rc, "api_key");
            if (string.IsNullOrEmpty(fresh) || fresh == MiniJson.Str(Entry, "api_key")) return false;
            Entry["api_key"] = fresh;
            return true;
        }
        catch { return false; }
    }

    // Upstream health as (reachable, model, loaded, key_rejected).
    // /health first: it is the only source of "loaded". Upstreams without a usable /health - remote
    // Strata builds 404 it and their error body has no model/loaded keys - fall back to /v1/models,
    // the real test the wizard and config.ps1 probe already use: a served model list means the
    // upstream is up and serving. A 401/403/405 there is reported as key_rejected so a wrong key
    // fails the load at once instead of hanging to the deadline.
    bool UpstreamHealth(out string serving, out bool loaded, out bool rejected)
    {
        serving = null;
        loaded = false;
        rejected = false;
        try
        {
            int code;
            string text = GetUpstreamText("GET", "/health", null, 5, out code);
            if (string.IsNullOrEmpty(text)) text = "{}";
            Dictionary<string, object> h = MiniJson.Parse(text) as Dictionary<string, object>;
            if (h != null && (h.ContainsKey("model") || h.ContainsKey("loaded")))
            {
                serving = MiniJson.Str(h, "model");
                loaded = MiniJson.IsTruthy(MiniJson.Get(h, "loaded"));
                return true;
            }
        }
        catch { }
        try
        {
            int code;
            string text = GetUpstreamText("GET", "/v1/models", null, 5, out code);
            if (code == 401 || code == 403 || code == 405) { rejected = true; return true; }
            Dictionary<string, object> h = MiniJson.Parse(text) as Dictionary<string, object>;
            IList data = h == null ? null : MiniJson.Get(h, "data") as IList;
            if (code == 200 && data != null)
            {
                List<string> ids = new List<string>();
                foreach (object mo in data)
                {
                    Dictionary<string, object> m = mo as Dictionary<string, object>;
                    string id = m == null ? null : MiniJson.Str(m, "id");
                    if (!string.IsNullOrEmpty(id)) ids.Add(id);
                }
                serving = ids.Contains(Expected) ? Expected : (ids.Count > 0 ? ids[0] : null);
                loaded = ids.Count > 0;
                return true;
            }
            return false;
        }
        catch { return false; }
    }

    string KeyRejectedMsg()
    {
        return "the upstream " + UpstreamUrl + " rejected the api key (401/403/405 on /v1/models): " +
               "push a new key with config.ps1 add-model --api-key <key>";
    }

    string WrongModel(string serving)
    {
        string msg = "Strata is serving " + PyRepr(serving) + ", not " + PyRepr(Expected) +
               ": restart Strata with that model's run config " +
               "(Strata's run configs share one port, so one model runs at a time)";
        if (Expected != Name)
            msg += " (this entry's picker name is " + PyRepr(Name) +
                   "; if the rename is intentional, record the id Strata serves as \"serves\" in bridge.json)";
        return msg;
    }

    // ------------------------------------------------------------------------------------- protection (FR-10)
    // True when pid must never be stopped: it listens on a protected port.
    bool ProtectedPid(int pid)
    {
        if (pid <= 0) return false;
        for (int i = 0; i < ProtectedPorts.Count; i++)
            if (ListenerPid((int)ProtectedPorts[i]) == pid) return true;
        return false;
    }

    void CheckProtected(int pid, string why)
    {
        if (MiniJson.Truth(Entry, "protected"))
            GiveUp(PyRepr(Name) + " is protected: refusing to stop or swap it (" + why + ")", 1);
        if (ProtectedPid(pid))
            GiveUp("pid " + pid + " listens on a protected port: refusing to stop it (" + why + ")", 1);
    }

    // ------------------------------------------------------------------------------------- process helpers
    static bool PidAlive(int pid)
    {
        if (pid <= 0) return false;
        try
        {
            using (Process p = Process.GetProcessById(pid)) { }
            return true;
        }
        catch { return false; }
    }

    static string ProcCmdline(int pid)
    {
        try
        {
            using (ManagementObjectSearcher s = new ManagementObjectSearcher(
                "SELECT CommandLine FROM Win32_Process WHERE ProcessId=" +
                pid.ToString(CultureInfo.InvariantCulture)))
            {
                foreach (ManagementObject o in s.Get())
                {
                    string cl = o["CommandLine"] as string;
                    o.Dispose();
                    return cl ?? "";
                }
            }
        }
        catch { }
        return "";
    }

    bool IsUpstream(int pid)
    {
        string cmd = ProcCmdline(pid);
        return cmd.Contains("serve/server.py") || cmd.Contains("serve.server");
    }

    // The pid listening on 127.0.0.1/0.0.0.0:<port> (any local address), or 0.
    static int ListenerPid(int port)
    {
        try
        {
            ProcessStartInfo psi = new ProcessStartInfo("netstat", "-ano -p tcp");
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            using (Process p = Process.Start(psi))
            {
                string all = p.StandardOutput.ReadToEnd();
                p.WaitForExit();
                foreach (string raw in all.Split('\n'))
                {
                    string line = raw.TrimEnd('\r');
                    string[] x = line.Split(new char[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
                    if (x.Length < 5 || x[0] != "TCP") continue;
                    int rci = x[3].LastIndexOf(':');
                    if (rci < 0 || x[3].Substring(rci + 1) != "0") continue; // only LISTEN rows
                    int lci = x[1].LastIndexOf(':');
                    if (lci < 0) continue;
                    string ips = x[1].Substring(0, lci);
                    int lp;
                    if (!int.TryParse(x[1].Substring(lci + 1), out lp) || lp != port) continue;
                    if (ips == "127.0.0.1" || ips == "0.0.0.0" || ips == "::1" || ips == "[::]" ||
                        ips == "::" || ips == "")
                    {
                        int pid;
                        if (int.TryParse(x[4], out pid)) return pid;
                    }
                }
            }
        }
        catch { }
        return 0;
    }

    // Stop a process the way closing its window does (psutil.terminate == TerminateProcess on
    // Windows; the grace poll and the final hard kill mirror shim.stop_pid).
    static void StopPid(int pid, int graceS, bool ownProcessGroup)
    {
        try
        {
            using (Process p = Process.GetProcessById(pid)) p.Kill();
        }
        catch { return; }
        DateTime deadline = DateTime.UtcNow.AddSeconds(graceS);
        while (DateTime.UtcNow < deadline)
        {
            if (!PidAlive(pid)) return;
            Thread.Sleep(100);
        }
        try
        {
            using (Process p = Process.GetProcessById(pid)) p.Kill();
        }
        catch { }
    }

    // ------------------------------------------------------------------------------------- managed upstream state
    Dictionary<string, object> Managed()
    {
        try
        {
            Dictionary<string, object> m =
                MiniJson.Parse(File.ReadAllText(ManagedPath, Encoding.UTF8)) as Dictionary<string, object>;
            if (m == null) return null;
            object po = MiniJson.Get(m, "pid");
            if (po == null) return null;
            int pid = (int)MiniJson.ToLong(po);
            return (PidAlive(pid) && IsUpstream(pid)) ? m : null;
        }
        catch { return null; }
    }

    // Forget a managed record whose process is gone (Windows: LM Studio hard-kills engines, so
    // no unload hook runs there; this is the cleanup path).
    void ReapStale()
    {
        Dictionary<string, object> m;
        try
        {
            m = MiniJson.Parse(File.ReadAllText(ManagedPath, Encoding.UTF8)) as Dictionary<string, object>;
        }
        catch { return; }
        if (m == null) return;
        object po = MiniJson.Get(m, "pid");
        long pid = po == null ? -1 : MiniJson.ToLong(po);
        if (!PidAlive((int)pid))
        {
            Log("reaping stale managed record (pid " + pid.ToString(CultureInfo.InvariantCulture) + " gone)");
            try { File.Delete(ManagedPath); } catch { }
        }
    }

    void Stop(int pid, string why)
    {
        CheckProtected(pid, why);
        Log("stopping upstream (pid " + pid + "): " + why);
        Dictionary<string, object> m = Managed();
        bool own = m != null && MiniJson.ToLong(MiniJson.Get(m, "pid")) == pid;
        StopPid(pid, 60, own);
        if (own)
        {
            try { File.Delete(ManagedPath); } catch { }
        }
    }

    void Start()
    {
        Dictionary<string, object> s = MiniJson.Get(Entry, "start") as Dictionary<string, object>;
        string outPath = Path.Combine(RunDir, "strata-" + Name + ".log");
        List<string> argv = new List<string>();
        IList raw = s == null ? null : MiniJson.Get(s, "argv") as IList;
        if (raw != null)
            foreach (object a in raw) argv.Add(a as string ?? PyStr(a));
        string cwd = MiniJson.Str(s, "cwd");
        int pid = Win32.SpawnDetached(argv, cwd, outPath);
        Dictionary<string, object> rec = new Dictionary<string, object>();
        rec["pid"] = (long)pid;
        rec["model"] = Name;
        File.WriteAllText(ManagedPath, MiniJson.Serialize(rec), Encoding.UTF8);
        Log("started upstream (pid " + pid.ToString(CultureInfo.InvariantCulture) + ") for " + Name +
            ": " + string.Join(" ", argv.ToArray()));
    }

    bool HasStart()
    {
        return MiniJson.IsTruthy(MiniJson.Get(Entry, "start"));
    }

    // Make the upstream serve this model: use it, start it, or swap it.
    void EnsureUpstream()
    {
        if (!HasStart()) return; // not managed: whoever runs the upstream chooses the model
        using (new Win32.FileLock(LockPath))
        {
            string serving;
            bool _, rej;
            bool up = UpstreamHealth(out serving, out _, out rej);
            if (up && serving == Expected) return;
            Dictionary<string, object> m = Managed();
            if (m != null && MiniJson.Str(m, "model") == Name) return; // we started it a moment ago
            int pid = ListenerPid(UpstreamPort);
            if (pid == 0 && m != null) pid = (int)MiniJson.Num(m, "pid", 0);
            if (pid > 0)
            {
                if (!IsUpstream(pid))
                    GiveUp("port " + UpstreamPort.ToString(CultureInfo.InvariantCulture) +
                           " is used by another program (pid " + pid.ToString(CultureInfo.InvariantCulture) +
                           "), not by the upstream", 1);
                string what = FirstNonEmpty(serving, m != null ? MiniJson.Str(m, "model") : null, "?");
                string why = "LM Studio loads " + Name + ", upstream serves " + what;
                CheckProtected(pid, why);
                Stop(pid, why);
            }
            Start();
        }
    }

    static string FirstNonEmpty(params string[] ss)
    {
        for (int i = 0; i < ss.Length; i++)
            if (!string.IsNullOrEmpty(ss[i])) return ss[i];
        return "?";
    }

    // ------------------------------------------------------------------------------------- lifecycle watch
    public void Watch()
    {
        try
        {
            EnsureUpstream();
        }
        catch (Exception e) // never leave LM Studio waiting on a dead watcher
        {
            GiveUp("could not start upstream: " + FirstLine(e.ToString()), 1);
        }
        double deadline = NowS() + WaitS;
        while (true)
        {
            string serving;
            bool loaded;
            bool rejected;
            bool up = UpstreamHealth(out serving, out loaded, out rejected);
            if (rejected) GiveUp(KeyRejectedMsg(), 1);
            if (up && serving != null && serving != Expected) GiveUp(WrongModel(serving), 1);
            if (up && loaded) { Log("ready: upstream serves " + FirstNonEmpty(serving, Name)); break; }
            bool hasStart = HasStart();
            Dictionary<string, object> m = Managed();
            if ((!hasStart || m == null) && NowS() > deadline)
                GiveUp("upstream did not become ready at " + UpstreamUrl + " within " + FmtWait(WaitS) +
                       " s (" + (up ? "loading" : "not running") + "): start it with this model's run config", 1);
            else if (hasStart && m != null && NowS() > deadline)
                GiveUp("upstream did not become ready within " + FmtWait(WaitS) + " s: see " +
                       Path.Combine(RunDir, "strata-" + Name + ".log"), 1);
            Thread.Sleep(1000);
        }
        while (true) // loaded: watch for a swap to another model
        {
            Thread.Sleep(3000);
            string serving;
            bool _, rej;
            bool up = UpstreamHealth(out serving, out _, out rej);
            if (up && serving != null && serving != Expected)
                GiveUp("upstream now serves " + PyRepr(serving) + ": LM Studio drops " + PyRepr(Name), 0);
        }
    }

    static string FirstLine(string s)
    {
        int i = s.IndexOf('\n');
        return i < 0 ? s : s.Substring(0, i);
    }

    // ------------------------------------------------------------------------------------- HTTP server
    public void Serve()
    {
        HttpListener listener = new HttpListener();
        listener.IgnoreWriteExceptions = true;
        string host = Program.Opt(Args, "--host", "127.0.0.1");
        string listenHost = host == "0.0.0.0" ? "+" : host;
        HashSet<string> added = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        AddPrefix(listener, added, listenHost, Port);
        AddPrefix(listener, added, "127.0.0.1", Port);
        AddPrefix(listener, added, "localhost", Port);
        try
        {
            listener.Start();
        }
        catch (Exception e)
        {
            GiveUp("cannot listen on " + host + ":" + Port.ToString(CultureInfo.InvariantCulture) + ": " +
                   e.Message, 1);
            return;
        }
        Log("listening on " + host + ":" + Port.ToString(CultureInfo.InvariantCulture));
        while (true)
        {
            HttpListenerContext ctx;
            try { ctx = listener.GetContext(); }
            catch { break; }
            Engine eng = this;
            ThreadPool.QueueUserWorkItem(delegate { eng.Handle(ctx); });
        }
        Log("exited");
    }

    static void AddPrefix(HttpListener l, HashSet<string> added, string host, int port)
    {
        string p = "http://" + host + ":" + port.ToString(CultureInfo.InvariantCulture) + "/";
        if (added.Add(p))
        {
            try { l.Prefixes.Add(p); } catch { }
        }
    }

    void Handle(HttpListenerContext ctx)
    {
        try
        {
            if (!Authorized(ctx)) return;
            string method = ctx.Request.HttpMethod;
            if (method == "GET") { DoGet(ctx); return; }
            if (method == "POST") { DoPost(ctx); return; }
            SendJson(ctx, 501, ErrObj("method not allowed"));
        }
        catch (Exception e) // clients dropping keep-alive sockets is normal
        {
            try { Log("handler error: " + e.Message); } catch { }
            try { ctx.Response.Abort(); } catch { }
        }
    }

    bool Authorized(HttpListenerContext ctx)
    {
        if (!string.IsNullOrEmpty(Key) && ctx.Request.Headers["Authorization"] != "Bearer " + Key)
        {
            Dictionary<string, object> inner = new Dictionary<string, object>();
            inner["message"] = "Invalid API Key";
            inner["type"] = "authentication_error";
            inner["code"] = 401L;
            Dictionary<string, object> outer = new Dictionary<string, object>();
            outer["error"] = inner;
            SendJson(ctx, 401, outer);
            return false;
        }
        return true;
    }

    static Dictionary<string, object> ErrObj(string message)
    {
        Dictionary<string, object> inner = new Dictionary<string, object>();
        inner["message"] = message;
        Dictionary<string, object> outer = new Dictionary<string, object>();
        outer["error"] = inner;
        return outer;
    }

    static Dictionary<string, object> ErrFull(string message, string type, object code)
    {
        Dictionary<string, object> inner = new Dictionary<string, object>();
        inner["message"] = message;
        inner["type"] = type;
        inner["code"] = code;
        Dictionary<string, object> outer = new Dictionary<string, object>();
        outer["error"] = inner;
        return outer;
    }

    void SendJson(HttpListenerContext ctx, int code, object obj)
    {
        byte[] b = Encoding.UTF8.GetBytes(MiniJson.Serialize(obj));
        HttpListenerResponse resp = ctx.Response;
        resp.StatusCode = code;
        resp.ContentType = "application/json; charset=utf-8";
        resp.ContentLength64 = b.Length;
        resp.OutputStream.Write(b, 0, b.Length);
        resp.Close();
    }

    void Loading(HttpListenerContext ctx, string why)
    {
        SendJson(ctx, 503, ErrFull("Loading model (" + why + ")", "unavailable_error", 503L));
    }

    static void WriteChunk(HttpListenerResponse resp, byte[] data)
    {
        if (data == null || data.Length == 0) return;
        resp.OutputStream.Write(data, 0, data.Length);
        resp.OutputStream.Flush();
    }

    void DoGet(HttpListenerContext ctx)
    {
        string path = ctx.Request.Url.AbsolutePath;
        if (path == "/health")
        {
            string serving;
            bool loaded;
            bool rejected;
            bool up = UpstreamHealth(out serving, out loaded, out rejected);
            if (rejected) { Loading(ctx, KeyRejectedMsg()); return; }
            if (!up) { Loading(ctx, "upstream not reachable at " + UpstreamUrl); return; }
            if (serving != Expected) { Loading(ctx, WrongModel(serving)); return; }
            if (loaded)
            {
                Dictionary<string, object> ok = new Dictionary<string, object>();
                ok["status"] = "ok";
                SendJson(ctx, 200, ok);
            }
            else Loading(ctx, "upstream is loading");
            return;
        }
        if (path == "/props") { Props(ctx); return; }
        Proxy(ctx, "GET", ctx.Request.Url.PathAndQuery, null);
    }

    void Props(HttpListenerContext ctx)
    {
        Dictionary<string, object> p = null;
        object status = null; // long, or the Exception when the upstream was unreachable
        try
        {
            int code;
            string text = GetUpstreamText("GET", "/props", null, 10, out code);
            try { p = MiniJson.Parse(text) as Dictionary<string, object>; }
            catch { p = null; } // malformed JSON: treat like an unreachable upstream (see header notes)
            status = (long)code;
        }
        catch (Exception e) { p = null; status = e; }

        bool missing = p == null || !p.ContainsKey("model_path");
        if (missing && (KindIsOpenAi() || p == null || !(status is long && (long)status == 200)))
        {
            // generic upstreams need no /props at all (FR-9); remote Strata builds 404 it -
            // synthesizing beats relaying a 404 that LM Studio reads as a failed load
            p = SynthProps();
        }

        p["model_path"] = Model; // LM Studio matches the instance by its file
        p["model_alias"] = Model;
        // modalities: the upstream's keys win over the defaults ({"vision":False,...,**upstream})
        Dictionary<string, object> outMods = new Dictionary<string, object>();
        outMods["vision"] = false;
        outMods["video"] = false;
        outMods["audio"] = false;
        object om = MiniJson.Get(p, "modalities");
        if (om is Dictionary<string, object>)
            foreach (KeyValuePair<string, object> kv in (Dictionary<string, object>)om) outMods[kv.Key] = kv.Value;
        p["modalities"] = outMods;
        MiniJson.SetDefault(p, "endpoint_slots", false);
        MiniJson.SetDefault(p, "endpoint_props", false);
        MiniJson.SetDefault(p, "endpoint_metrics", false);
        MiniJson.SetDefault(p, "ui", false);
        MiniJson.SetDefault(p, "ui_settings", new Dictionary<string, object>());
        MiniJson.SetDefault(p, "is_sleeping", false);
        MiniJson.SetDefault(p, "cors_proxy_enabled", false);
        MiniJson.SetDefault(p, "build_info", KindIsOpenAi() ? "generic-openai" : "Strata");
        object nctx = null;
        object dgs = MiniJson.Get(p, "default_generation_settings");
        if (dgs is Dictionary<string, object>) nctx = MiniJson.Get((Dictionary<string, object>)dgs, "n_ctx");
        Log("props: n_ctx=" + PyStr(nctx) + " slots=" + PyStr(MiniJson.Get(p, "total_slots")));
        SendJson(ctx, 200, p);
    }

    bool KindIsOpenAi()
    {
        return MiniJson.Str(Entry, "kind") == "openai";
    }

    // /props for a generic OpenAI upstream that has none (GUFO/Halogen path, FR-9).
    Dictionary<string, object> SynthProps()
    {
        Dictionary<string, object> p = MiniJson.Copy(MiniJson.Get(Entry, "props") as Dictionary<string, object>);
        if (!p.ContainsKey("default_generation_settings"))
        {
            Dictionary<string, object> params_ = new Dictionary<string, object>();
            params_["temperature"] = 0.8;
            params_["top_k"] = 40L;
            params_["top_p"] = 0.95;
            params_["min_p"] = 0.05;
            params_["n_predict"] = -1L;
            Dictionary<string, object> dgs = new Dictionary<string, object>();
            dgs["n_ctx"] = MiniJson.Num(p, "context_length", 4096);
            dgs["params"] = params_;
            p["default_generation_settings"] = dgs;
        }
        MiniJson.SetDefault(p, "total_slots", 1L);
        MiniJson.SetDefault(p, "chat_template", "{{ }}");
        return p;
    }

    void DoPost(HttpListenerContext ctx)
    {
        long n = ctx.Request.ContentLength64;
        byte[] body = new byte[n];
        if (n > 0) ReadFull(ctx.Request.InputStream, body, (int)n);
        string path = ctx.Request.Url.AbsolutePath;
        if (path == "/v1/chat/completions")
        {
            Dictionary<string, object> req;
            try { req = MiniJson.Parse(Encoding.UTF8.GetString(body)) as Dictionary<string, object>; }
            catch { req = null; }
            if (req == null) { SendJson(ctx, 400, ErrObj("bad JSON")); return; }

            string serving;
            bool _, rej;
            bool up = UpstreamHealth(out serving, out _, out rej); // upstream answers any name with what it runs
            if (up && !rej && serving != null && serving != Expected)
            {
                Log("refused a chat: " + WrongModel(serving));
                SendJson(ctx, 503, ErrFull(WrongModel(serving), "unavailable_error", 503L));
                return;
            }
            req["model"] = string.IsNullOrEmpty(serving) ? Expected : serving; // the id the upstream serves, not the picker name
            object msgs = MiniJson.Get(req, "messages");
            long msgCount = msgs is IList ? ((IList)msgs).Count : 0;
            object tools = MiniJson.Get(req, "tools");
            StringBuilder sb = new StringBuilder("chat: ");
            sb.Append(msgCount.ToString(CultureInfo.InvariantCulture));
            sb.Append(" messages stream=").Append(PyStr(MiniJson.Get(req, "stream")));
            sb.Append(" max_tokens=").Append(PyStr(MiniJson.Get(req, "max_tokens")));
            if (tools is IList && ((IList)tools).Count > 0)
                sb.Append(" tools=").Append(((IList)tools).Count.ToString(CultureInfo.InvariantCulture));
            Log(sb.ToString());
            Chat(ctx, ctx.Request.Url.PathAndQuery, Encoding.UTF8.GetBytes(MiniJson.Serialize(req)));
            return;
        }
        Proxy(ctx, "POST", ctx.Request.Url.PathAndQuery, body);
    }

    static void ReadFull(Stream s, byte[] b, int n)
    {
        int off = 0;
        while (off < n)
        {
            int got = s.Read(b, off, n - off);
            if (got <= 0) break;
            off += got;
        }
    }

    static byte[] ReadAll(Stream s)
    {
        MemoryStream ms = new MemoryStream();
        byte[] buf = new byte[65536];
        int got;
        while ((got = s.Read(buf, 0, buf.Length)) > 0) ms.Write(buf, 0, got);
        return ms.ToArray();
    }

    static readonly byte[] NLB = new byte[] { 10, 10 }; // "\n\n"

    static byte[] Concat(byte[] a, byte[] b)
    {
        byte[] r = new byte[a.Length + b.Length];
        Array.Copy(a, 0, r, 0, a.Length);
        Array.Copy(b, 0, r, a.Length, b.Length);
        return r;
    }

    static int IndexOfPair(byte[] b, int start, int len)
    {
        int end = start + len;
        for (int i = start; i + 1 < end; i++)
            if (b[i] == 10 && b[i + 1] == 10) return i;
        return -1;
    }

    static string Preview(byte[] data, int from, int to)
    {
        if (data == null) return "";
        if (from > data.Length) from = data.Length;
        if (to > data.Length) to = data.Length;
        if (to <= from) return "";
        return Encoding.UTF8.GetString(data, from, to - from); // replacement chars ~ errors='replace'
    }

    // POST /v1/chat/completions, sent once more when it fails before the reply's first token.
    // The SSE holdback: comment events stream through, everything else is held until the first
    // real token commits (then the held events flush and the rest copies straight through); an
    // error event before the first token triggers one retry.
    void Chat(HttpListenerContext ctx, string path, byte[] body)
    {
        double deadline = NowS() + WaitS;
        bool retried = false, started = false, keyFixed = false;
        HttpListenerResponse resp = ctx.Response;
        while (true)
        {
            HttpWebResponse ur;
            try { ur = OpenUpstream("POST", path, Encoding.UTF8.GetString(body), 3600); }
            catch (Exception e) { ChatError(ctx, started, 502, "upstream not reachable: " + e.Message); return; }

            string ct = ur.ContentType ?? "";
            if (ct.IndexOf("text/event-stream") < 0) // not a stream: relay the whole reply
            {
                byte[] data = ReadAll(ur.GetResponseStream());
                int status = (int)ur.StatusCode;
                ur.Close();
                if (!keyFixed && LooksLikeAuthRejection(status, data))
                {
                    keyFixed = true;
                    if (RefreshKeyFromLaunch())
                    {
                        Log("retry: the upstream rejected the api key; re-read it from Strata's run config and sending once more");
                        continue;
                    }
                    Log("auth: the upstream rejected the api key and no local run config could refresh it");
                    data = AnnotateAuthError(data);
                }
                if ((status == 503 || (status == 500 && !retried)) && NowS() < deadline)
                {
                    if (status == 500) retried = true;
                    Log("retry: upstream answered " + status.ToString(CultureInfo.InvariantCulture) +
                        " before the reply (" + Preview(data, 0, 200) + ")");
                    string why = WaitUntilReady(deadline);
                    if (why != null) { ChatError(ctx, started, 503, why); return; }
                    continue;
                }
                if (started) { ChatError(ctx, true, status, Preview(data, 0, data.Length)); return; }
                resp.StatusCode = status;
                resp.ContentType = !string.IsNullOrEmpty(ct) ? ct : "application/json";
                resp.ContentLength64 = data.Length;
                resp.OutputStream.Write(data, 0, data.Length);
                resp.Close();
                return;
            }

            if (!started)
            {
                resp.StatusCode = 200;
                resp.ContentType = "text/event-stream";
                resp.Headers["Cache-Control"] = "no-cache";
                resp.SendChunked = true; // the listener frames the chunks (Python wrote them by hand)
                started = true;
            }

            List<byte[]> held = new List<byte[]>();
            MemoryStream buf = new MemoryStream();
            byte[] errorEv = null;
            byte[] carry = new byte[0]; // bytes after the last complete event
            bool committed = false;
            try
            {
                Stream us = ur.GetResponseStream();
                byte[] chunk = new byte[65536];
                while (true)
                {
                    int got = us.Read(chunk, 0, chunk.Length);
                    if (got <= 0) break;
                    if (committed)
                    {
                        resp.OutputStream.Write(chunk, 0, got);
                        resp.OutputStream.Flush();
                        continue;
                    }
                    buf.Write(chunk, 0, got);
                    byte[] all = buf.ToArray();
                    buf.SetLength(0);
                    int off = 0;
                    while (!committed && errorEv == null)
                    {
                        int sep = IndexOfPair(all, off, all.Length - off);
                        if (sep < 0) break;
                        byte[] ev = new byte[sep - off];
                        Array.Copy(all, off, ev, 0, ev.Length);
                        off = sep + 2;
                        string kind = SseKind(ev);
                        if (kind == "comment") WriteChunk(resp, Concat(ev, NLB)); // keep-alives while the upstream reads the prompt
                        else if (kind == "error") errorEv = ev;
                        else
                        {
                            held.Add(Concat(ev, NLB));
                            committed = kind == "token";
                        }
                    }
                    carry = new byte[all.Length - off];
                    Array.Copy(all, off, carry, 0, carry.Length);
                    if (errorEv != null) break;
                    if (committed)
                    {
                        List<byte> outb = new List<byte>();
                        foreach (byte[] h in held) outb.AddRange(h);
                        outb.AddRange(carry);
                        WriteChunk(resp, outb.ToArray());
                        held.Clear();
                        carry = new byte[0];
                    }
                }
            }
            catch (Exception) // LM Studio stopped the stream: drop the upstream so it cancels the request
            {
                Log("client went away; closing the upstream request");
                try { ur.Close(); } catch { }
                try { resp.Abort(); } catch { }
                return;
            }
            ur.Close();

            if (errorEv != null && !keyFixed && NowS() < deadline)
            {
                string ep = Preview(errorEv, 6, 300);
                if (ep.Contains("api key") || ep.Contains("authentication_error"))
                {
                    keyFixed = true;
                    if (RefreshKeyFromLaunch())
                    {
                        Log("retry: the upstream's error event was an api-key rejection; re-read the key and sending once more");
                        continue;
                    }
                    Log("auth: the upstream rejected the api key (error event) and no local run config could refresh it");
                }
            }
            if (errorEv != null && !retried && NowS() < deadline)
            {
                retried = true;
                Log("retry: upstream's reply failed before its first token (" + Preview(errorEv, 6, 300) + ")");
                string why = WaitUntilReady(deadline);
                if (why != null) { ChatError(ctx, started, 503, why); return; }
                continue;
            }
            try
            {
                List<byte> fin = new List<byte>();
                foreach (byte[] h in held) fin.AddRange(h);
                if (errorEv != null)
                {
                    fin.AddRange(errorEv);
                    fin.AddRange(Encoding.UTF8.GetBytes("\n\ndata: [DONE]\n\n"));
                }
                fin.AddRange(carry);
                WriteChunk(resp, fin.ToArray());
            }
            catch { }
            try { resp.Close(); } catch { } // ends the chunked stream
            return;
        }
    }

    void ChatError(HttpListenerContext ctx, bool started, int code, string message)
    {
        if (!started)
        {
            SendJson(ctx, code, ErrFull(message, "server_error", (long)code));
            return;
        }
        try
        {
            Dictionary<string, object> inner = new Dictionary<string, object>();
            inner["message"] = message;
            inner["type"] = "server_error";
            Dictionary<string, object> outer = new Dictionary<string, object>();
            outer["error"] = inner;
            byte[] b = Encoding.UTF8.GetBytes("data: " + MiniJson.Serialize(outer) + "\n\ndata: [DONE]\n\n");
            WriteChunk(ctx.Response, b);
            ctx.Response.Close();
        }
        catch { }
    }

    // ------------------------------------------------------------------------------------- proxy
    void Proxy(HttpListenerContext ctx, string method, string path, byte[] body)
    {
        bool keyFixed = false;
        HttpWebResponse ur;
        while (true)
        {
            try
            {
                ur = OpenUpstream(method, path, body == null ? null : Encoding.UTF8.GetString(body), 3600);
            }
            catch (Exception e)
            {
                SendJson(ctx, 502, ErrObj("upstream not reachable: " + e.Message));
                return;
            }
            // An api-key rejection (401, or Strata's 405 with an authentication_error body) on a
            // plain answer: try the live key from Strata's run config and send once more, else
            // relay with the fix hint appended. Streams are never checked (a rejection is not one).
            int st = (int)ur.StatusCode;
            string pct = ur.ContentType ?? "";
            if (!keyFixed && (st == 401 || st == 405) && pct.IndexOf("text/event-stream") < 0)
            {
                byte[] edata = ReadAll(ur.GetResponseStream());
                ur.Close();
                if (LooksLikeAuthRejection(st, edata))
                {
                    if (RefreshKeyFromLaunch())
                    {
                        Log("retry: the upstream rejected the api key (proxied request); re-read it from Strata's run config");
                        keyFixed = true;
                        continue;
                    }
                    Log("auth: the upstream rejected the api key (proxied request) and no local run config could refresh it");
                    edata = AnnotateAuthError(edata);
                }
                RelayPlain(ctx, st, pct, edata);
                return;
            }
            HttpListenerResponse resp = ctx.Response;
            resp.StatusCode = st;
            foreach (string hk in ur.Headers.AllKeys)
            {
                if (hk == null) continue;
                string lk = hk.ToLowerInvariant();
                if (lk == "transfer-encoding" || lk == "connection" || lk == "content-length" ||
                    lk == "server" || lk == "date" || lk == "content-type") continue;
                try { resp.Headers[hk] = ur.Headers[hk]; } catch { }
            }
            string ct = ur.ContentType;
            if (!string.IsNullOrEmpty(ct)) resp.ContentType = ct;
            if (ct != null && ct.IndexOf("text/event-stream") >= 0)
            {
                resp.SendChunked = true;
                try
                {
                    Stream us = ur.GetResponseStream();
                    byte[] chunk = new byte[65536];
                    while (true)
                    {
                        int got = us.Read(chunk, 0, chunk.Length);
                        if (got <= 0) break;
                        resp.OutputStream.Write(chunk, 0, got);
                        resp.OutputStream.Flush();
                    }
                }
                catch { Log("client went away; closing the upstream request"); }
                finally { ur.Close(); }
                try { resp.Close(); } catch { }
                return;
            }
            byte[] data = ReadAll(ur.GetResponseStream());
            ur.Close();
            try
            {
                resp.ContentLength64 = data.Length;
                resp.OutputStream.Write(data, 0, data.Length);
                resp.Close();
            }
            catch { }
            return;
        }
    }

    // Relay a plain (non-stream) upstream answer: status, content type, body.
    void RelayPlain(HttpListenerContext ctx, int code, string ct, byte[] data)
    {
        HttpListenerResponse resp = ctx.Response;
        resp.StatusCode = code;
        if (!string.IsNullOrEmpty(ct)) resp.ContentType = ct;
        try
        {
            resp.ContentLength64 = data.Length;
            resp.OutputStream.Write(data, 0, data.Length);
            resp.Close();
        }
        catch { }
    }

    // Wait (at least a second) until the upstream serves this model, loaded.
    // Returns null when it does, else why not.
    string WaitUntilReady(double deadline)
    {
        Thread.Sleep(1000);
        while (NowS() < deadline)
        {
            string serving;
            bool loaded;
            bool rejected;
            bool up = UpstreamHealth(out serving, out loaded, out rejected);
            if (rejected) return KeyRejectedMsg();
            if (up && serving != null && serving != Expected) return WrongModel(serving);
            if (up && loaded) return null;
            Thread.Sleep(1000);
        }
        return "the upstream was not ready again in time to send the request once more";
    }

    // ------------------------------------------------------------------------------------- SSE classification
    // An SSE event of a chat reply: 'comment', 'error', 'token' (the reply has begun) or 'other'.
    static string SseKind(byte[] ev)
    {
        StringBuilder data = new StringBuilder();
        string text = Encoding.UTF8.GetString(ev);
        foreach (string line in text.Split('\n'))
        {
            string t = line.TrimEnd('\r');
            if (t.StartsWith("data:")) data.Append(t.Substring(5).Trim());
        }
        string ds = data.ToString();
        if (ds.Length == 0) return "comment";
        if (ds == "[DONE]") return "other";
        object c;
        try { c = MiniJson.Parse(ds); }
        catch { return "token"; }
        Dictionary<string, object> cd = c as Dictionary<string, object>;
        if (cd == null) return "token";
        if (cd.ContainsKey("error")) return "error";
        if (MiniJson.IsTruthy(MiniJson.Get(cd, "usage"))) return "token";
        IList chs = cd["choices"] as IList;
        if (chs != null)
        {
            string[] keys = { "content", "reasoning_content", "reasoning", "tool_calls" };
            foreach (object cho in chs)
            {
                Dictionary<string, object> ch = cho as Dictionary<string, object>;
                if (ch == null) continue;
                bool token = MiniJson.IsTruthy(MiniJson.Get(ch, "finish_reason"));
                Dictionary<string, object> d = ch["delta"] as Dictionary<string, object>;
                if (!token && d != null)
                {
                    for (int ki = 0; ki < keys.Length && !token; ki++)
                        token = MiniJson.IsTruthy(MiniJson.Get(d, keys[ki]));
                }
                if (token) return "token";
            }
        }
        return "other";
    }
}