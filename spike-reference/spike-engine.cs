// Spike engine for LM Studio on Windows: proves a hand-built engine exe is accepted and launched.
// Answers /health and /props, echoes chat completions, logs every invocation and request.
// C# 5 compatible (built with the .NET Framework csc.exe that ships with Windows).
using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;

class SpikeEngine
{
    static string Dir = AppDomain.CurrentDomain.BaseDirectory;

    static void Log(string msg)
    {
        try
        {
            using (StreamWriter w = new StreamWriter(Path.Combine(Dir, "spike-invocations.log"), true))
                w.WriteLine("[" + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "] " + msg);
        }
        catch { }
    }

    static string Opt(string[] args, string name, string def)
    {
        for (int i = 0; i < args.Length - 1; i++)
            if (args[i] == name) return args[i + 1];
        return def;
    }

    static void Main(string[] argv)
    {
        Log("INVOKED argv=" + string.Join(" ", argv));
        string model = Opt(argv, "--model", "?");
        string host = Opt(argv, "--host", "127.0.0.1");
        int port;
        try { port = int.Parse(Opt(argv, "--port", "0")); } catch { port = 0; }
        if (port == 0) { Log("no --port; exiting"); return; }

        string props =
            "{\"model_path\":\"" + model + "\"," +
            "\"model_alias\":\"spike-model\"," +
            "\"model_info\":{\"vocab_length\":128,\"context_length\":4096}," +
            "\"default_generation_settings\":{\"n_ctx\":4096,\"params\":{\"temperature\":0.8,\"top_k\":40,\"top_p\":0.95,\"min_p\":0.05,\"n_predict\":-1}}," +
            "\"total_slots\":1," +
            "\"chat_template\":\"{{ }} spike\"}";

        HttpListener listener = new HttpListener();
        try
        {
            listener.Prefixes.Add("http://127.0.0.1:" + port + "/");
            listener.Prefixes.Add("http://localhost:" + port + "/");
            listener.Start();
        }
        catch (Exception e)
        {
            Log("LISTEN FAILED: " + e);
            return;
        }
        Log("listening on " + host + ":" + port);

        while (listener.IsListening)
        {
            HttpListenerContext ctx;
            try { ctx = listener.GetContext(); }
            catch { break; }
            try
            {
                string path = ctx.Request.Url.AbsolutePath;
                string body = "";
                using (StreamReader r = new StreamReader(ctx.Request.InputStream, Encoding.UTF8))
                {
                    if (ctx.Request.ContentLength64 > 0) body = r.ReadToEnd();
                }
                Log(ctx.Request.HttpMethod + " " + path + " body[:300]=" + (body.Length > 300 ? body.Substring(0, 300) : body));

                int code = 200;
                string resp;
                if (path == "/health") resp = "{\"status\":\"ok\"}";
                else if (path == "/props") resp = props;
                else if (path == "/v1/chat/completions")
                    resp = "{\"id\":\"spike-1\",\"object\":\"chat.completion\",\"created\":" +
                        DateTimeOffset.Now.ToUnixTimeSeconds() + ",\"model\":\"spike-model\"," +
                        "\"choices\":[{\"index\":0,\"message\":{\"role\":\"assistant\",\"content\":\"spike engine replied\"},\"finish_reason\":\"stop\"}]," +
                        "\"usage\":{\"prompt_tokens\":0,\"completion_tokens\":0,\"total_tokens\":0}}";
                else { code = 404; resp = "{\"error\":\"no route " + path + "\"}"; }

                byte[] outb = Encoding.UTF8.GetBytes(resp);
                ctx.Response.StatusCode = code;
                ctx.Response.ContentType = "application/json";
                ctx.Response.ContentLength64 = outb.Length;
                ctx.Response.OutputStream.Write(outb, 0, outb.Length);
                ctx.Response.Close();
            }
            catch (Exception e) { Log("HANDLER ERROR: " + e); }
        }
        Log("server loop ended");
    }
}