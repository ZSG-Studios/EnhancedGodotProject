using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Diagnostics.CodeAnalysis;
using System.IO;
using System.Text;
using OS = GodotTools.Utils.OS;

namespace GodotTools.Build
{
    public static class DotNetFinder
    {
        public static readonly Version MinimumSdkVersion = new Version(11, 0, 101);

        public static ProcessStartInfo CreateSdkProcessStartInfo()
        {
            string? executable = FindDotNetExe();
            if (executable == null || !TryFindDotNetSdk(executable, MinimumSdkVersion, out _, out string? sdkPath))
                throw new InvalidOperationException("A stable .NET SDK 11.0.1xx (11.0.101/latestPatch) is required.");

            using (var runtime = new Process())
            {
                runtime.StartInfo = new ProcessStartInfo(executable, "--list-runtimes")
                {
                    UseShellExecute = false,
                    RedirectStandardOutput = true
                };
                runtime.StartInfo.EnvironmentVariables["DOTNET_GENERATE_ASPNET_CERTIFICATE"] = "false";
                runtime.Start();
                string output = runtime.StandardOutput.ReadToEnd();
                runtime.WaitForExit();
                bool admitted = false;
                foreach (string line in output.Split('\n'))
                {
                    string[] parts = line.Trim().Split(' ', 3, StringSplitOptions.RemoveEmptyEntries);
                    if (parts.Length == 3 && parts[0] == "Microsoft.NETCore.App" &&
                        Version.TryParse(parts[1], out var candidate) && candidate.Major == 11 &&
                        candidate >= new Version(11, 0, 1))
                        admitted = true;
                }
                if (runtime.ExitCode != 0 || !admitted)
                    throw new InvalidOperationException("The selected dotnet executable requires stable .NET runtime 11.0.1 or newer within major 11.");
            }

            string cli = Path.Combine(sdkPath, "dotnet.dll");
            if (!File.Exists(cli))
                throw new FileNotFoundException("The .NET 11 SDK CLI is missing.", cli);

            // Execute the admitted SDK directly instead of PATH/global.json selecting another major.
            var info = new ProcessStartInfo(executable);
            info.ArgumentList.Add("exec");
            info.ArgumentList.Add(cli);
            info.EnvironmentVariables["MSBuildSDKsPath"] = Path.Combine(sdkPath, "Sdks");
            info.EnvironmentVariables["DOTNET_ROLL_FORWARD"] = "LatestPatch";
            info.EnvironmentVariables["DOTNET_GENERATE_ASPNET_CERTIFICATE"] = "false";
            NuGetPackagePolicy.Configure(info,
                Path.Combine(GodotTools.Internals.GodotSharpDirs.DataEditorToolsDir, "nupkgs"),
                Path.Combine(Godot.ProjectSettings.GlobalizePath(GodotTools.Internals.GodotSharpDirs.ResMetadataDir), "dotnet11-packages"),
                GodotTools.Shared.GeneratedGodotNupkgsVersions.GodotNETSdk);
            return info;
        }

        public static string? FindDotNetExe()
        {
            // In the future, this method may do more than just search in PATH. We could look in
            // known locations or use Godot's linked nethost to search from the hostfxr location.

            return OS.PathWhich("dotnet");
        }

        public static bool TryFindDotNetSdk(
            Version expectedVersion,
            [NotNullWhen(true)] out Version? version,
            [NotNullWhen(true)] out string? path
        ) => TryFindDotNetSdk(FindDotNetExe(), expectedVersion, out version, out path);

        private static bool TryFindDotNetSdk(
            string? dotNetExe,
            Version expectedVersion,
            [NotNullWhen(true)] out Version? version,
            [NotNullWhen(true)] out string? path
        )
        {
            version = null;
            path = null;
            if (expectedVersion.Major != 11 || string.IsNullOrEmpty(dotNetExe))
                return false;

            using Process process = new Process();
            process.StartInfo = new ProcessStartInfo(dotNetExe, "--list-sdks")
            {
                UseShellExecute = false,
                RedirectStandardOutput = true
            };

            if (OperatingSystem.IsWindows())
            {
                process.StartInfo.StandardOutputEncoding = Encoding.UTF8;
            }

            process.StartInfo.EnvironmentVariables["DOTNET_CLI_UI_LANGUAGE"] = "en-US";
            process.StartInfo.EnvironmentVariables["DOTNET_GENERATE_ASPNET_CERTIFICATE"] = "false";

            var lines = new List<string>();

            process.OutputDataReceived += (_, e) =>
            {
                if (!string.IsNullOrWhiteSpace(e.Data))
                    lines.Add(e.Data);
            };

            try
            {
                process.Start();
            }
            catch
            {
                return false;
            }

            process.BeginOutputReadLine();
            process.WaitForExit();
            if (process.ExitCode != 0)
                return false;

            Version? latestVersionMatch = null;
            string? matchPath = null;

            foreach (var line in lines)
            {
                string[] sdkLineParts = line.Trim()
                    .Split(' ', 2, StringSplitOptions.TrimEntries);

                if (sdkLineParts.Length < 2)
                    continue;

                if (!Version.TryParse(sdkLineParts[0], out var lineVersion))
                    continue;

                // Keep the same stable 11.0.1xx feature band as global.json/latestPatch.
                if (lineVersion.Major != 11 || lineVersion.Minor != 0 ||
                    lineVersion.Build < 101 || lineVersion.Build >= 200 || lineVersion.Revision != -1 ||
                    lineVersion < expectedVersion)
                    continue;

                if (latestVersionMatch != null && lineVersion < latestVersionMatch)
                    continue;

                latestVersionMatch = lineVersion;
                matchPath = sdkLineParts[1].TrimStart('[').TrimEnd(']');
            }

            if (latestVersionMatch == null)
                return false;

            version = latestVersionMatch;
            path = Path.Combine(matchPath!, version.ToString());

            return true;
        }
    }
}
