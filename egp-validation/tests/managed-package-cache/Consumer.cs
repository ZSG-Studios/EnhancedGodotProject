// Compile alongside NuGetPackagePolicy.cs in the standalone net11.0 consumer.
// Usage: Consumer <matching dotnet executable> <editor nupkgs directory> <short scratch directory>
using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using GodotTools.Build;

if (args.Length != 3)
    throw new ArgumentException("Expected dotnet executable, editor nupkgs directory, and short scratch directory.");

string dotnet = Path.GetFullPath(args[0]);
string feed = Path.GetFullPath(args[1]);
string scratch = Path.GetFullPath(args[2]);
byte[] manifest = File.ReadAllBytes(Path.Combine(feed, "egp-package-inputs.json"));
using var document = JsonDocument.Parse(manifest);
string version = document.RootElement.GetProperty("version").GetString()!;
string manifestHash = Convert.ToHexString(SHA256.HashData(manifest)).ToLowerInvariant();
string run = Path.Combine(scratch, Guid.NewGuid().ToString("N")[..8]);
string shortRoot = Path.Combine(run, "short");
string deepRoot = Path.Combine(run, new string('p', 110));
string metadata = Path.Combine(".godot", "mono", "metadata", "dotnet11-packages");
string firstRoot = Path.Combine(deepRoot, "first", metadata);
string secondRoot = Path.Combine(deepRoot, "second", metadata);

if (OperatingSystem.IsWindows() && Path.Combine(shortRoot, manifestHash).Length > 150)
    throw new ArgumentException("Use a shorter scratch directory to exercise the project-local Windows cache.");

string shortCache = Configure(dotnet, shortRoot);
Require(shortCache == ProjectCache(shortRoot), "Short project uses the existing private cache layout.");

string firstCache = Configure(dotnet, firstRoot);
if (OperatingSystem.IsWindows())
{
    string appCache = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "EGP", "m");
    Require(IsBelow(firstCache, appCache), "Deep project uses the LocalApplicationData cache.");
    Require(!Directory.Exists(firstRoot), "The oversized project cache was never created.");
    string secondCache = Configure(dotnet, secondRoot);
    Require(IsBelow(secondCache, appCache) && !string.Equals(firstCache, secondCache, StringComparison.OrdinalIgnoreCase),
        "Deep projects with the same feed use separate caches.");
}
else
{
    Require(firstCache == ProjectCache(firstRoot), "Linux deep project uses the existing private cache layout.");
}

// A nonexistent executable proves a warm cache is verified and reused without bootstrapping.
string missingDotnet = Path.Combine(run, "missing-dotnet");
Require(Configure(missingDotnet, firstRoot) == firstCache, "Warm cache retains its identity.");
Console.WriteLine("PASS private package cache path selection and reuse");

string Configure(string executable, string cacheRoot)
{
    var info = new ProcessStartInfo(executable);
    NuGetPackagePolicy.Configure(info, feed, cacheRoot, version);
    return info.Environment["NUGET_PACKAGES"]!;
}

string ProjectCache(string cacheRoot) => Path.Combine(cacheRoot, manifestHash, "packages");

static bool IsBelow(string path, string directory) =>
    path.StartsWith(directory + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase);

static void Require(bool condition, string message)
{
    if (!condition)
        throw new InvalidOperationException(message);
}
