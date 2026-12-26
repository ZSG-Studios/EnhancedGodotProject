using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Security.Cryptography;
using System.Security;
using System.Text;
using System.Text.Json;

namespace GodotTools.Build
{
    // No Godot calls: the same policy can be exercised by a standalone nearest consumer.
    public static class NuGetPackagePolicy
    {
        // Reserve 109 characters for NuGet/MSBuild paths under the context (including staging names).
        private const int MaxWindowsContextLength = 150;

        public static void Configure(ProcessStartInfo info, string feed, string cacheRoot, string expectedVersion)
        {
            feed = Path.GetFullPath(feed);
            cacheRoot = Path.GetFullPath(cacheRoot);
            string manifestPath = Path.Combine(feed, "egp-package-inputs.json");
            byte[] manifestBytes = File.ReadAllBytes(manifestPath);
            using JsonDocument manifest = JsonDocument.Parse(manifestBytes);
            JsonElement root = manifest.RootElement;
            if (root.GetProperty("schema").GetInt32() != 1 ||
                root.GetProperty("framework").GetString() != "net11.0" ||
                root.GetProperty("sdk").GetString() != "11.0.101" ||
                root.GetProperty("runtime").GetString() != "11.0.1" ||
                root.GetProperty("version").GetString() != expectedVersion)
                throw new InvalidDataException("Godot .NET 11 package manifest contract mismatch.");

            string targetsHash = root.GetProperty("sdk_targets_sha256").GetString()!;
            var packages = root.GetProperty("packages").EnumerateArray().ToArray();
            string[] ids = { "Godot.NET.Sdk", "Godot.SourceGenerators", "GodotSharp", "GodotSharpEditor" };
            if (packages.Length != ids.Length || !packages.Select(p => p.GetProperty("id").GetString()).OrderBy(x => x)
                    .SequenceEqual(ids.OrderBy(x => x)))
                throw new InvalidDataException("Exactly the four matching Godot packages are required.");
            foreach (var package in packages)
            {
                string file = package.GetProperty("file").GetString()!;
                string id = package.GetProperty("id").GetString()!;
                if (file != id + "." + expectedVersion + ".nupkg" || Path.GetFileName(file) != file)
                    throw new InvalidDataException("Unexpected Godot package filename.");
                Verify(Path.Combine(feed, file), package.GetProperty("sha256").GetString()!);
            }
            using (var archive = ZipFile.OpenRead(Path.Combine(feed, "Godot.NET.Sdk." + expectedVersion + ".nupkg")))
            {
                var entry = archive.GetEntry("Sdk/Sdk.targets") ?? throw new InvalidDataException("Missing SDK targets.");
                using var stream = entry.Open();
                if (!Digest(stream).Equals(targetsHash, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("New SDK targets do not match the manifest.");
            }

            string manifestHash = Convert.ToHexString(SHA256.HashData(manifestBytes)).ToLowerInvariant();
            string context = Path.Combine(cacheRoot, manifestHash);
            if (OperatingSystem.IsWindows() && context.Length > MaxWindowsContextLength)
            {
                string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
                if (!Path.IsPathFullyQualified(localAppData))
                    throw new IOException("A user LocalApplicationData directory is required for the private Godot package cache.");

                // Use one full digest to keep both the project and manifest in the cache identity.
                string identity = Path.TrimEndingDirectorySeparator(cacheRoot) + "\n" + manifestHash;
                string key = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(identity))).ToLowerInvariant();
                context = Path.Combine(localAppData, "EGP", "m", key);
                if (context.Length > MaxWindowsContextLength)
                    throw new PathTooLongException("The local private Godot package cache path is too long: " + context);
            }

            Directory.CreateDirectory(context);
            // A process lock serializes first-use initialization without changing any global cache.
            using var lease = new FileStream(Path.Combine(context, "policy.lock"), FileMode.OpenOrCreate,
                FileAccess.ReadWrite, FileShare.None);
            string packageCache = Path.Combine(context, "packages");
            Directory.CreateDirectory(packageCache);
            foreach (string name in new[] { "http", "plugins", "fallback", "cli", "scratch", "config" })
                Directory.CreateDirectory(Path.Combine(context, name));
            info.Environment["NUGET_PACKAGES"] = packageCache;
            info.Environment["NUGET_HTTP_CACHE_PATH"] = Path.Combine(context, "http");
            info.Environment["NUGET_PLUGINS_CACHE_PATH"] = Path.Combine(context, "plugins");
            info.Environment["NUGET_FALLBACK_PACKAGES"] = Path.Combine(context, "fallback");
            info.Environment["NUGET_SCRATCH"] = Path.Combine(context, "scratch");
            info.Environment["DOTNET_GENERATE_ASPNET_CERTIFICATE"] = "false";
            info.Environment["NuGetFallbackFolder"] = Path.Combine(context, "fallback");
            info.Environment["RestoreFallbackFolders"] = Path.Combine(context, "fallback");
            string config = Path.Combine(context, "NuGet.Config");
            File.WriteAllText(config, "<configuration><packageSources><clear/><add key=\"sealed\" value=\"" +
                SecurityElement.Escape(feed) + "\"/></packageSources><fallbackPackageFolders><clear/></fallbackPackageFolders>" +
                "<packageSourceMapping><clear/><packageSource key=\"sealed\"><package pattern=\"*\"/></packageSource></packageSourceMapping></configuration>");
            info.Environment["RestorePackagesPath"] = packageCache;
            info.Environment["RestoreAdditionalProjectFallbackFolders"] = "";

            bool exists = packages.Any(p => Directory.Exists(Path.Combine(packageCache,
                p.GetProperty("id").GetString()!.ToLowerInvariant(), expectedVersion.ToLowerInvariant())));
            if (exists)
                VerifyCache(); // Reject partial/corrupt private caches instead of repairing or silently reusing them.
            else
            {
                string bootstrap = Path.Combine(context, "Bootstrap.csproj");
                File.WriteAllText(bootstrap, "<Project Sdk=\"Godot.NET.Sdk/" + SecurityElement.Escape(expectedVersion) +
                    "\"><PropertyGroup><TargetFramework>net11.0</TargetFramework><NuGetAudit>false</NuGetAudit>" +
                    "<RestoreFallbackFolders></RestoreFallbackFolders></PropertyGroup></Project>");
                Run("restore", bootstrap, "--configfile", config, "--disable-build-servers", "-p:NuGetAudit=false");
                Run("msbuild", bootstrap, "-t:CheckGodotDotNet11", "-p:RestoreConfigFile=" + config, "-m:1");
                VerifyCache();
            }

            void VerifyCache()
            {
                foreach (var package in packages)
                {
                    string id = package.GetProperty("id").GetString()!;
                    string dir = Path.Combine(packageCache, id.ToLowerInvariant(), expectedVersion.ToLowerInvariant());
                    Verify(Path.Combine(dir, id.ToLowerInvariant() + "." + expectedVersion.ToLowerInvariant() + ".nupkg"),
                        package.GetProperty("sha256").GetString()!);
                    using var archive = ZipFile.OpenRead(Path.Combine(feed, package.GetProperty("file").GetString()!));
                    foreach (var entry in archive.Entries)
                    {
                        if (entry.FullName.EndsWith("/", StringComparison.Ordinal) || entry.FullName == ".signature.p7s" ||
                            entry.FullName == "[Content_Types].xml" || entry.FullName.StartsWith("_rels/", StringComparison.Ordinal) ||
                            entry.FullName.StartsWith("package/services/metadata/", StringComparison.Ordinal)) continue;
                        string relative = entry.FullName.EndsWith(".nuspec", StringComparison.OrdinalIgnoreCase)
                            ? entry.FullName.ToLowerInvariant() : entry.FullName;
                        string path = Path.GetFullPath(Path.Combine(dir, relative));
                        if (!path.StartsWith(dir + Path.DirectorySeparatorChar, StringComparison.Ordinal))
                            throw new InvalidDataException("Unsafe package entry.");
                        using var stream = entry.Open();
                        Verify(path, Digest(stream));
                    }
                }
                Verify(Path.Combine(packageCache, "godot.net.sdk", expectedVersion.ToLowerInvariant(), "Sdk", "Sdk.targets"), targetsHash);
            }
            void Run(params string[] arguments)
            {
                var child = new ProcessStartInfo(info.FileName) { WorkingDirectory = context, UseShellExecute = false,
                    RedirectStandardOutput = true, RedirectStandardError = true };
                foreach (var pair in info.Environment) child.Environment[pair.Key] = pair.Value;
                // Restrict only SDK seeding. The requested project keeps its sources, config and credentials.
                child.Environment["RestoreConfigFile"] = config;
                child.Environment["RestoreSources"] = feed;
                child.Environment["RestoreAdditionalProjectSources"] = "";
                child.Environment["DOTNET_CLI_HOME"] = Path.Combine(context, "cli");
                child.Environment["NUGET_PLUGIN_PATHS"] = "";
                child.Environment["NUGET_NETCORE_PLUGIN_PATHS"] = "";
                child.Environment["NUGET_NETFX_PLUGIN_PATHS"] = "";
                foreach (string argument in info.ArgumentList) child.ArgumentList.Add(argument);
                foreach (string argument in arguments) child.ArgumentList.Add(argument);
                using var process = Process.Start(child) ?? throw new InvalidOperationException("NuGet bootstrap did not start.");
                var stdout = process.StandardOutput.ReadToEndAsync();
                var stderr = process.StandardError.ReadToEndAsync();
                if (!process.WaitForExit(120000))
                {
                    process.Kill(entireProcessTree: true);
                    process.WaitForExit();
                    throw new TimeoutException("Private Godot package bootstrap timed out.");
                }
                if (process.ExitCode != 0)
                    throw new InvalidOperationException("Private Godot package bootstrap failed: " + stdout.GetAwaiter().GetResult() + stderr.GetAwaiter().GetResult());
            }
        }
        // Call only after build/publish and custom arguments have been added.
        public static void ProtectRestoreArguments(ProcessStartInfo info)
        {
            string packages = info.Environment["RestorePackagesPath"] ??
                throw new InvalidOperationException("Configure the private Godot cache before protecting restore arguments.");
            string fallback = info.Environment["NUGET_FALLBACK_PACKAGES"] ??
                throw new InvalidOperationException("Missing private fallback context.");
            info.ArgumentList.Add("-p:RestorePackagesPath=" + packages);
            info.ArgumentList.Add("-p:NuGetPackageRoot=" + packages + Path.DirectorySeparatorChar);
            info.ArgumentList.Add("-p:RestoreFallbackFolders=" + fallback);
            info.ArgumentList.Add("-p:RestoreAdditionalProjectFallbackFolders=");
            info.ArgumentList.Add("-p:NuGetFallbackFolder=" + fallback);
            info.ArgumentList.Add("-p:DisableImplicitNuGetFallbackFolder=true");
        }

        private static string Digest(Stream stream) => Convert.ToHexString(SHA256.HashData(stream)).ToLowerInvariant();
        private static void Verify(string path, string expected)
        {
            using var stream = File.OpenRead(path);
            if (!Digest(stream).Equals(expected, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Godot package content mismatch: " + path);
        }
    }
}
