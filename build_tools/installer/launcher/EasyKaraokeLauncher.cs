// EasyKaraoke.exe — starts the installed app exactly like `python src/main.py`
// in the dev venv, using the runtime the installer downloaded.
//
// Before starting it, it checks for updates (see Updater below): only the
// components that changed are downloaded, verified and swapped in place.
//
// Everything stays inside the install folder: FFmpeg goes first on PATH and the
// model caches point to models\. Keep the env vars in sync with
// ..\setup_runtime.cmd.
//
// Built by build_tools/build_windows_installer.py with the csc.exe that ships
// with Windows (.NET Framework 4.x, C# 5: no $"", ?. or => members).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("EasyKaraoke")]
[assembly: System.Reflection.AssemblyProduct("EasyKaraoke")]

static class EasyKaraokeLauncher
{
    public const string Title = "EasyKaraoke";
    public const string SkipUpdateFlag = "--skip-update-check";
    // Keep in sync with src\utils\app_mutex.py and installer_windows.iss.
    public const string AppMutexName = "EasyKaraokeRunningMutex";

    [STAThread]
    static int Main(string[] rawArgs)
    {
        Application.EnableVisualStyles();
        string app = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string exe = Path.Combine(app, "EasyKaraoke.exe");
        TryDelete(exe + ".old");

        bool skipUpdate = rawArgs.Contains(SkipUpdateFlag)
            || Environment.GetEnvironmentVariable("EASYKARAOKE_NO_UPDATE") == "1";
        string[] args = rawArgs.Where(a => a != SkipUpdateFlag).ToArray();

        string pythonw = Path.Combine(app, @"runtime\venv\Scripts\pythonw.exe");
        string mainScript = Path.Combine(app, @"src\main.py");
        if (!File.Exists(pythonw) || !File.Exists(mainScript))
        {
            MessageBox.Show(
                "La instalación de EasyKaraoke está incompleta.\n\n" +
                "Vuelve a ejecutar EasyKaraokeInstaller.exe para completarla.",
                Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }

        if (!skipUpdate)
        {
            bool launcherReplaced = false;
            try
            {
                launcherReplaced = new Updater(app).Run();
            }
            catch (Exception exc)
            {
                // The updater must never keep the app from starting.
                Updater.Log(app, "unexpected: " + exc);
            }
            if (launcherReplaced && File.Exists(exe))
            {
                // Let the new launcher start the app (it may set new env vars).
                return Start(exe, new[] { SkipUpdateFlag }.Concat(args), app, false);
            }
        }

        return Start(pythonw, new[] { mainScript }.Concat(args), app, true);
    }

    static int Start(string fileName, IEnumerable<string> args, string app, bool appEnv)
    {
        var start = new ProcessStartInfo(fileName)
        {
            Arguments = string.Join(" ", args.Select(Quote)),
            WorkingDirectory = app,
            UseShellExecute = false,
        };
        if (appEnv)
        {
            var env = start.EnvironmentVariables;
            env["PATH"] = Path.Combine(app, "ffmpeg") + ";" + env["PATH"];
            env["PYTHONPATH"] = app;
            env["PYTHONUTF8"] = "1";
            env["HF_HOME"] = Path.Combine(app, @"models\huggingface");
            env["TORCH_HOME"] = Path.Combine(app, @"models\torch");
            env["EASYKARAOKE_SEPARATION_MODELS"] = Path.Combine(app, @"models\separation");
            env["HF_HUB_DISABLE_SYMLINKS"] = "1";
        }
        try
        {
            Process.Start(start);
        }
        catch (Exception exc)
        {
            MessageBox.Show(
                "No se pudo iniciar EasyKaraoke:\n\n" + exc.Message,
                Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }

    public static string Quote(string arg)
    {
        return "\"" + arg.Replace("\"", "\\\"") + "\"";
    }

    public static void TryDelete(string path)
    {
        try
        {
            if (File.Exists(path)) File.Delete(path);
        }
        catch (Exception)
        {
            // Still locked; the next start retries.
        }
    }
}

// ---------------------------------------------------------------------------
// Updater
//
// version.json (install folder, written by the installers and by this class):
//   { "version": "1.0.1", "update_url": "https://.../latest.json",
//     "components": { "app": "<sha256>", "ffmpeg": "<sha256>" } }
//
// latest.json (published with each release by build_windows_installer.py):
//   { "version": "1.0.2", "notes": "...",
//     "components": { "app": { "sha256": "<content hash>", "url": "...zip",
//                              "zip_sha256": "...", "size": 123 }, ... } }
//
// A component is downloaded only when its content hash differs from the
// installed one. The "app" zip carries src\, resources\, the launcher, the docs
// and setup\ (setup_runtime.cmd + requirements + prefetch script), which is run
// before swapping so the libraries / models catch up first (it skips whatever
// did not change). Folders are swapped whole, with rollback on failure.
// ---------------------------------------------------------------------------
class Updater
{
    const int CheckEveryHours = 12;
    const int ManifestTimeoutMs = 6000;

    readonly string app;
    readonly string updateDir;
    readonly string stagingDir;
    readonly string versionFile;
    readonly string stateFile;
    readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 1 << 24 };

    public Updater(string app)
    {
        this.app = app;
        updateDir = Path.Combine(app, "update");
        stagingDir = Path.Combine(updateDir, "staging");
        versionFile = Path.Combine(app, "version.json");
        stateFile = Path.Combine(updateDir, "state.json");
    }

    public static void Log(string app, string message)
    {
        try
        {
            string dir = Path.Combine(app, "update");
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "update.log"),
                DateTime.Now.ToString("s", CultureInfo.InvariantCulture) + " " + message + "\r\n");
        }
        catch (Exception)
        {
        }
    }

    void Log(string message)
    {
        Log(app, message);
    }

    /// <summary>Returns true when the launcher itself was replaced.</summary>
    public bool Run()
    {
        Dictionary<string, object> installed = ReadJson(versionFile);
        if (installed == null) return false;

        string forcedUrl = Environment.GetEnvironmentVariable("EASYKARAOKE_UPDATE_URL");
        string url = !string.IsNullOrEmpty(forcedUrl) ? forcedUrl : Str(installed, "update_url");
        if (string.IsNullOrEmpty(url)) return false;

        Dictionary<string, object> state = ReadJson(stateFile) ?? new Dictionary<string, object>();
        if (string.IsNullOrEmpty(forcedUrl) && CheckedRecently(state)) return false;
        if (AppIsRunning()) return false;

        Dictionary<string, object> manifest;
        try
        {
            ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072; // TLS 1.2
            manifest = json.Deserialize<Dictionary<string, object>>(DownloadString(url));
        }
        catch (Exception exc)
        {
            Log("manifest unavailable: " + exc.Message);
            return false; // offline: try again next start
        }
        state["last_check"] = DateTime.UtcNow.ToString("o", CultureInfo.InvariantCulture);
        WriteJson(stateFile, state);

        string current = Str(installed, "version");
        string latest = Str(manifest, "version");
        if (!IsNewer(latest, current)) return false;
        if (Str(state, "skipped_version") == latest && string.IsNullOrEmpty(forcedUrl)) return false;

        var installedHashes = Dict(installed, "components");
        var changed = new List<Component>();
        foreach (var pair in Dict(manifest, "components"))
        {
            var c = Component.From(pair.Key, pair.Value as Dictionary<string, object>);
            if (c == null) continue;
            if (Str(installedHashes, c.Name) != c.Sha256) changed.Add(c);
        }

        if (changed.Count == 0)
        {
            // Version bump without file changes.
            SaveInstalledVersion(installed, manifest, changed);
            return false;
        }

        long total = changed.Sum(c => c.Size);
        UpdateChoice choice = Environment.GetEnvironmentVariable("EASYKARAOKE_UPDATE_ASSUME_YES") == "1"
            ? UpdateChoice.Update
            : UpdatePrompt.Ask(current, latest, Str(manifest, "notes"), total);
        if (choice == UpdateChoice.Skip)
        {
            state["skipped_version"] = latest;
            WriteJson(stateFile, state);
            return false;
        }
        if (choice != UpdateChoice.Update) return false;

        var job = new UpdateJob(this, installed, manifest, changed);
        var form = new ProgressForm(job);
        Application.Run(form);
        if (job.Error != null && !job.Cancelled)
        {
            MessageBox.Show(
                "No se pudo actualizar EasyKaraoke:\n\n" + job.Error.Message + "\n\n" +
                "Se abrirá la versión actual. Puedes reintentar más tarde o usar el instalador.",
                EasyKaraokeLauncher.Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
        return job.LauncherReplaced;
    }

    bool CheckedRecently(Dictionary<string, object> state)
    {
        DateTime last;
        string raw = Str(state, "last_check");
        if (!DateTime.TryParse(raw, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind, out last))
            return false;
        return (DateTime.UtcNow - last.ToUniversalTime()).TotalHours < CheckEveryHours;
    }

    static bool AppIsRunning()
    {
        try
        {
            using (Mutex.OpenExisting(EasyKaraokeLauncher.AppMutexName))
            {
                return true;
            }
        }
        catch (WaitHandleCannotBeOpenedException)
        {
            return false;
        }
        catch (UnauthorizedAccessException)
        {
            return true;
        }
    }

    public static bool IsNewer(string candidate, string current)
    {
        Version a, b;
        if (!Version.TryParse(Core(candidate), out a)) return false;
        if (!Version.TryParse(Core(current), out b)) return true;
        return a > b;
    }

    static string Core(string version)
    {
        if (version == null) return "";
        int dash = version.IndexOf('-');
        return dash >= 0 ? version.Substring(0, dash) : version;
    }

    // ------------------------------------------------------------ the work

    class UpdateJob : IUpdateJob
    {
        readonly Updater u;
        readonly Dictionary<string, object> installed;
        readonly Dictionary<string, object> manifest;
        readonly List<Component> changed;
        readonly List<KeyValuePair<string, string>> swapped = new List<KeyValuePair<string, string>>();

        public Exception Error { get; private set; }
        public bool Cancelled { get; private set; }
        public bool LauncherReplaced { get; private set; }
        public volatile bool CancelRequested;
        public bool CanCancel { get; private set; }

        public UpdateJob(Updater u, Dictionary<string, object> installed,
            Dictionary<string, object> manifest, List<Component> changed)
        {
            this.u = u;
            this.installed = installed;
            this.manifest = manifest;
            this.changed = changed;
            CanCancel = true;
        }

        public void RequestCancel()
        {
            if (CanCancel) CancelRequested = true;
        }

        public void Execute(IProgress progress)
        {
            try
            {
                DeleteDir(u.stagingDir);
                Directory.CreateDirectory(u.stagingDir);

                long total = Math.Max(1, changed.Sum(c => c.Size));
                long done = 0;
                foreach (Component c in changed)
                {
                    string zip = Path.Combine(u.stagingDir, c.Name + ".zip");
                    long baseline = done;
                    progress.Report(string.Format("Descargando {0}...", c.Label), "", -1);
                    Download(c.Url, zip, (bytes) =>
                    {
                        if (CancelRequested) throw new OperationCanceledException();
                        progress.Report(null,
                            string.Format("{0:0.0} de {1:0.0} MB", (baseline + bytes) / 1048576.0, total / 1048576.0),
                            (int)(100 * (baseline + bytes) / total));
                    });
                    done += c.Size;
                    progress.Report(string.Format("Verificando {0}...", c.Label), "", -1);
                    if (!string.IsNullOrEmpty(c.ZipSha256) && FileSha256(zip) != c.ZipSha256)
                        throw new InvalidDataException("La descarga de " + c.Label + " está dañada.");
                    ZipFile.ExtractToDirectory(zip, Path.Combine(u.stagingDir, c.Name));
                    File.Delete(zip);
                }

                CanCancel = false;
                string setup = Path.Combine(u.stagingDir, @"app\setup\setup_runtime.cmd");
                if (File.Exists(setup))
                    RunSetup(setup, progress);

                progress.Report("Aplicando la actualización...", "", -1);
                try
                {
                    foreach (Component c in changed)
                        SwapIn(Path.Combine(u.stagingDir, c.Name));
                }
                catch (Exception)
                {
                    Rollback();
                    throw;
                }

                u.SaveInstalledVersion(installed, manifest, changed);
                u.Log("updated to " + Str(manifest, "version") + ": " +
                    string.Join(", ", changed.Select(c => c.Name)));
                DeleteDir(u.stagingDir);
            }
            catch (OperationCanceledException)
            {
                Cancelled = true;
                Error = new OperationCanceledException();
                DeleteDir(u.stagingDir);
            }
            catch (Exception exc)
            {
                Error = exc;
                u.Log("update failed: " + exc);
                DeleteDir(u.stagingDir);
            }
        }

        void RunSetup(string script, IProgress progress)
        {
            string[] labels =
            {
                "Preparando Python (1 de 4)...",
                "Preparando el entorno (2 de 4)...",
                "Actualizando librerías (3 de 4)...",
                "Actualizando modelos de Auto-sync (4 de 4)...",
            };
            var start = new ProcessStartInfo(Environment.GetEnvironmentVariable("ComSpec") ?? "cmd.exe")
            {
                Arguments = "/c \"\"" + script + "\" \"" + u.app + "\" 2>&1\"",
                WorkingDirectory = Path.GetDirectoryName(script),
                UseShellExecute = false,
                RedirectStandardOutput = true,
                CreateNoWindow = true,
                StandardOutputEncoding = Encoding.Default,
            };
            string last = "";
            using (Process p = Process.Start(start))
            {
                string line;
                while ((line = p.StandardOutput.ReadLine()) != null)
                {
                    line = line.Trim();
                    if (line.Length == 0) continue;
                    if (line.StartsWith("@@"))
                    {
                        int step;
                        if (int.TryParse(line.Substring(2), out step) && step >= 1 && step <= 4)
                            progress.Report(labels[step - 1], "", 25 * (step - 1));
                        continue;
                    }
                    last = line;
                    progress.Report(null, line, -2);
                }
                p.WaitForExit();
                if (p.ExitCode != 0)
                    throw new Exception("Falló la preparación de librerías/modelos: " + last);
            }
        }

        // Moves every top-level entry of the extracted component into the
        // install folder; the old one goes to staging\backup (or .old for the
        // running launcher, which Windows lets us rename but not overwrite).
        void SwapIn(string source)
        {
            string backup = Path.Combine(u.stagingDir, "backup");
            Directory.CreateDirectory(backup);
            foreach (string entry in Directory.GetFileSystemEntries(source))
            {
                string name = Path.GetFileName(entry);
                if (name.Equals("setup", StringComparison.OrdinalIgnoreCase)) continue;
                string target = Path.Combine(u.app, name);
                string old = name.Equals("EasyKaraoke.exe", StringComparison.OrdinalIgnoreCase)
                    ? target + ".old"
                    : Path.Combine(backup, name);
                if (File.Exists(old)) File.Delete(old);
                if (Directory.Exists(old)) Directory.Delete(old, true);

                if (Directory.Exists(target)) Directory.Move(target, old);
                else if (File.Exists(target)) File.Move(target, old);
                else old = null;
                swapped.Add(new KeyValuePair<string, string>(target, old));

                if (Directory.Exists(entry)) Directory.Move(entry, target);
                else File.Move(entry, target);
                if (old != null && old.EndsWith(".old")) LauncherReplaced = true;
            }
        }

        void Rollback()
        {
            for (int i = swapped.Count - 1; i >= 0; i--)
            {
                string target = swapped[i].Key;
                string old = swapped[i].Value;
                try
                {
                    if (Directory.Exists(target)) Directory.Delete(target, true);
                    else if (File.Exists(target)) File.Delete(target);
                    if (old != null)
                    {
                        if (Directory.Exists(old)) Directory.Move(old, target);
                        else if (File.Exists(old)) File.Move(old, target);
                    }
                }
                catch (Exception exc)
                {
                    u.Log("rollback " + target + ": " + exc.Message);
                }
            }
            LauncherReplaced = false;
        }
    }

    void SaveInstalledVersion(Dictionary<string, object> installed,
        Dictionary<string, object> manifest, List<Component> changed)
    {
        var hashes = new Dictionary<string, object>(Dict(installed, "components"));
        foreach (Component c in changed) hashes[c.Name] = c.Sha256;
        installed["version"] = Str(manifest, "version");
        installed["components"] = hashes;
        string newUrl = Str(manifest, "update_url");
        if (!string.IsNullOrEmpty(newUrl)) installed["update_url"] = newUrl;
        WriteJson(versionFile, installed);
    }

    // ------------------------------------------------------------ helpers

    class Component
    {
        public string Name, Sha256, Url, ZipSha256;
        public long Size;

        public string Label
        {
            get { return Name == "ffmpeg" ? "FFmpeg" : "EasyKaraoke"; }
        }

        public static Component From(string name, Dictionary<string, object> d)
        {
            if (d == null || string.IsNullOrEmpty(Str(d, "url")) || string.IsNullOrEmpty(Str(d, "sha256")))
                return null;
            long size = 0;
            object raw;
            if (d.TryGetValue("size", out raw) && raw != null)
                size = Convert.ToInt64(raw, CultureInfo.InvariantCulture);
            return new Component
            {
                Name = name,
                Sha256 = Str(d, "sha256").ToLowerInvariant(),
                Url = Str(d, "url"),
                ZipSha256 = Str(d, "zip_sha256").ToLowerInvariant(),
                Size = size,
            };
        }
    }

    static HttpWebRequest Request(string url, int timeoutMs)
    {
        var req = (HttpWebRequest)WebRequest.Create(url);
        req.UserAgent = "EasyKaraoke-Launcher";
        req.Timeout = timeoutMs;
        req.ReadWriteTimeout = 60000;
        req.AllowAutoRedirect = true;
        return req;
    }

    static string DownloadString(string url)
    {
        if (File.Exists(url)) return File.ReadAllText(url); // local testing
        using (var resp = Request(url, ManifestTimeoutMs).GetResponse())
        using (var reader = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
            return reader.ReadToEnd();
    }

    static void Download(string url, string target, Action<long> onBytes)
    {
        if (File.Exists(url))
        {
            File.Copy(url, target, true); // local testing
            onBytes(new FileInfo(target).Length);
            return;
        }
        using (var resp = Request(url, 30000).GetResponse())
        using (var input = resp.GetResponseStream())
        using (var output = File.Create(target))
        {
            var buffer = new byte[1 << 16];
            long total = 0;
            int read;
            while ((read = input.Read(buffer, 0, buffer.Length)) > 0)
            {
                output.Write(buffer, 0, read);
                total += read;
                onBytes(total);
            }
        }
    }

    static string FileSha256(string path)
    {
        using (var sha = SHA256.Create())
        using (var stream = File.OpenRead(path))
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-", "").ToLowerInvariant();
    }

    static void DeleteDir(string dir)
    {
        try
        {
            if (Directory.Exists(dir)) Directory.Delete(dir, true);
        }
        catch (Exception)
        {
            // Cleaned by the next update or by the installer.
        }
    }

    Dictionary<string, object> ReadJson(string path)
    {
        try
        {
            if (!File.Exists(path)) return null;
            return json.Deserialize<Dictionary<string, object>>(File.ReadAllText(path, Encoding.UTF8));
        }
        catch (Exception exc)
        {
            Log("bad json " + path + ": " + exc.Message);
            return null;
        }
    }

    void WriteJson(string path, Dictionary<string, object> data)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        string tmp = path + ".tmp";
        File.WriteAllText(tmp, json.Serialize(data), new UTF8Encoding(false));
        if (File.Exists(path)) File.Delete(path);
        File.Move(tmp, path);
    }

    static string Str(Dictionary<string, object> d, string key)
    {
        object v;
        return d != null && d.TryGetValue(key, out v) && v != null ? Convert.ToString(v, CultureInfo.InvariantCulture) : "";
    }

    static Dictionary<string, object> Dict(Dictionary<string, object> d, string key)
    {
        object v;
        if (d != null && d.TryGetValue(key, out v))
        {
            var inner = v as Dictionary<string, object>;
            if (inner != null) return inner;
        }
        return new Dictionary<string, object>();
    }
}

// ---------------------------------------------------------------------------
// UI
// ---------------------------------------------------------------------------
enum UpdateChoice { Later, Update, Skip }

static class UpdatePrompt
{
    public static UpdateChoice Ask(string current, string latest, string notes, long bytes)
    {
        var choice = UpdateChoice.Later;
        using (var form = new Form())
        {
            form.Text = EasyKaraokeLauncher.Title;
            form.FormBorderStyle = FormBorderStyle.FixedDialog;
            form.MaximizeBox = false;
            form.MinimizeBox = false;
            form.StartPosition = FormStartPosition.CenterScreen;
            form.ClientSize = new Size(460, 260);
            form.Font = SystemFonts.MessageBoxFont;
            form.TopMost = true;

            var header = new Label
            {
                Text = string.Format("Hay una nueva versión de EasyKaraoke: {0}\n(instalada: {1}). Descarga: {2:0.0} MB.",
                    latest, string.IsNullOrEmpty(current) ? "?" : current, bytes / 1048576.0),
                Location = new Point(16, 14),
                Size = new Size(428, 40),
            };
            var notesBox = new TextBox
            {
                Text = string.IsNullOrEmpty(notes) ? "Sin notas de la versión." : notes.Replace("\n", "\r\n"),
                Multiline = true,
                ReadOnly = true,
                ScrollBars = ScrollBars.Vertical,
                Location = new Point(16, 58),
                Size = new Size(428, 146),
            };
            var update = new Button { Text = "Actualizar ahora", Location = new Point(16, 218), Size = new Size(130, 28) };
            var later = new Button { Text = "Más tarde", Location = new Point(156, 218), Size = new Size(110, 28) };
            var skip = new Button { Text = "Omitir esta versión", Location = new Point(304, 218), Size = new Size(140, 28) };
            update.Click += (s, e) => { choice = UpdateChoice.Update; form.Close(); };
            later.Click += (s, e) => { choice = UpdateChoice.Later; form.Close(); };
            skip.Click += (s, e) => { choice = UpdateChoice.Skip; form.Close(); };
            form.Controls.AddRange(new Control[] { header, notesBox, update, later, skip });
            form.AcceptButton = update;
            form.CancelButton = later;
            form.ShowDialog();
        }
        return choice;
    }
}

interface IProgress
{
    // title/detail null = unchanged; percent -1 = indeterminate, -2 = unchanged.
    void Report(string title, string detail, int percent);
}

interface IUpdateJob
{
    bool CanCancel { get; }
    void RequestCancel();
    void Execute(IProgress progress);
}

class ProgressForm : Form, IProgress
{
    readonly IUpdateJob job;
    readonly Label title = new Label();
    readonly Label detail = new Label();
    readonly ProgressBar bar = new ProgressBar();
    readonly Button cancel = new Button();
    bool finished;

    public ProgressForm(IUpdateJob job)
    {
        this.job = job;
        Text = "Actualizando EasyKaraoke";
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        MinimizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(460, 140);
        Font = SystemFonts.MessageBoxFont;

        title.Location = new Point(16, 14);
        title.Size = new Size(428, 20);
        title.Text = "Preparando...";
        bar.Location = new Point(16, 40);
        bar.Size = new Size(428, 20);
        bar.Style = ProgressBarStyle.Marquee;
        detail.Location = new Point(16, 66);
        detail.Size = new Size(428, 32);
        detail.AutoEllipsis = true;
        cancel.Text = "Cancelar";
        cancel.Location = new Point(344, 102);
        cancel.Size = new Size(100, 26);
        cancel.Click += (s, e) => { job.RequestCancel(); cancel.Enabled = false; };
        Controls.AddRange(new Control[] { title, bar, detail, cancel });

        Shown += (s, e) =>
        {
            var worker = new Thread(() =>
            {
                job.Execute(this);
                BeginInvoke(new Action(() => { finished = true; Close(); }));
            });
            worker.IsBackground = true;
            worker.Start();
        };
        FormClosing += (s, e) =>
        {
            if (finished) return;
            e.Cancel = true;
            job.RequestCancel();
        };
    }

    public void Report(string titleText, string detailText, int percent)
    {
        if (!IsHandleCreated) return;
        BeginInvoke(new Action(() =>
        {
            if (titleText != null) title.Text = titleText;
            if (detailText != null) detail.Text = detailText;
            if (percent == -1)
            {
                bar.Style = ProgressBarStyle.Marquee;
            }
            else if (percent >= 0)
            {
                bar.Style = ProgressBarStyle.Continuous;
                bar.Value = Math.Max(0, Math.Min(100, percent));
            }
            cancel.Enabled = job.CanCancel;
        }));
    }
}
