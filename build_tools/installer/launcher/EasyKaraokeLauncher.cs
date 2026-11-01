// EasyKaraoke.exe — starts the installed app exactly like `python src/main.py`
// in the dev venv, using the runtime the installer downloaded.
//
// Everything stays inside the install folder: FFmpeg goes first on PATH and the
// model caches point to models\. Keep the env vars in sync with
// ..\setup_runtime.cmd.
//
// Built by build_tools/build_windows_installer.py with the csc.exe that ships
// with Windows (.NET Framework 4).
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("EasyKaraoke")]
[assembly: System.Reflection.AssemblyProduct("EasyKaraoke")]

static class EasyKaraokeLauncher
{
    [STAThread]
    static int Main(string[] args)
    {
        string app = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        string pythonw = Path.Combine(app, @"runtime\venv\Scripts\pythonw.exe");
        string mainScript = Path.Combine(app, @"src\main.py");

        if (!File.Exists(pythonw) || !File.Exists(mainScript))
        {
            MessageBox.Show(
                "La instalación de EasyKaraoke está incompleta.\n\n" +
                "Vuelve a ejecutar EasyKaraokeInstaller.exe para completarla.",
                "EasyKaraoke",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
            return 1;
        }

        var start = new ProcessStartInfo(pythonw)
        {
            Arguments = string.Join(" ", new[] { mainScript }.Concat(args).Select(Quote)),
            WorkingDirectory = app,
            UseShellExecute = false,
        };
        var env = start.EnvironmentVariables;
        env["PATH"] = Path.Combine(app, "ffmpeg") + ";" + env["PATH"];
        env["PYTHONPATH"] = app;
        env["PYTHONUTF8"] = "1";
        env["HF_HOME"] = Path.Combine(app, @"models\huggingface");
        env["TORCH_HOME"] = Path.Combine(app, @"models\torch");
        env["EASYKARAOKE_SEPARATION_MODELS"] = Path.Combine(app, @"models\separation");
        env["HF_HUB_DISABLE_SYMLINKS"] = "1";

        try
        {
            Process.Start(start);
        }
        catch (Exception exc)
        {
            MessageBox.Show(
                "No se pudo iniciar EasyKaraoke:\n\n" + exc.Message,
                "EasyKaraoke",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }

    static string Quote(string arg)
    {
        return "\"" + arg.Replace("\"", "\\\"") + "\"";
    }
}
