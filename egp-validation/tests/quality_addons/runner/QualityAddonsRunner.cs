using Godot;
using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using System.Threading.Tasks;
using Environment = System.Environment;

namespace QualityAddons;

public partial class QualityAddonsRunner : Node
{
    public override async void _Ready()
    {
        var checks = new List<Dictionary<string, object>>();
        var selected = (Environment.GetEnvironmentVariable("EGP_QUALITY_ADDONS_CASES") ?? "ownership,glaze")
            .Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        var allowed = new Dictionary<string, string> {
            ["ownership"] = "QualityAddons.OwnershipCases",
            ["glaze"] = "EGP.Tests.QualityAddons.GlazeBomCases",
            ["box2d"] = "QualityAddons.Box2DCases",
            ["gpui"] = "EGP.Tests.QualityAddons.GpuiCanvasCases"
        };
        void Check(string name, bool passed)
        {
            checks.Add(new() { ["name"] = name, ["passed"] = passed });
            GD.Print($"QUALITY_ADDONS {(passed ? "PASS" : "FAIL")} {name}");
        }
        foreach (string suite in selected.Distinct())
        {
            int before = checks.Count;
            try
            {
                if (!allowed.TryGetValue(suite, out string? className))
                    throw new ArgumentException($"Unknown suite: {suite}");
                Type type = Assembly.GetExecutingAssembly().GetType(className, throwOnError: true)!;
                Action<string, bool> report = (name, passed) => Check(suite + "/" + name, passed);
                MethodInfo? asynchronous = type.GetMethod("Run", BindingFlags.Public | BindingFlags.Static,
                    null, new[] { typeof(Node), typeof(Func<Task>), typeof(Action<string, bool>) }, null);
                if (asynchronous != null)
                {
                    Func<Task> nextFrame = async () => { await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame); };
                    await (Task)asynchronous.Invoke(null, new object[] { this, nextFrame, report })!;
                    if (checks.Count == before) Check(suite + "/no_checks_executed", false);
                    continue;
                }
                if (suite == "gpui")
                {
                    if (!OperatingSystem.IsWindows() || DisplayServer.GetName() == "headless" ||
                        Environment.GetEnvironmentVariable("EGP_QUALITY_ADDONS_GPU_GUARDED") != "1")
                        throw new InvalidOperationException("GPUI requires explicit guarded physical Windows GPU admission");
                    string pixelPath = Environment.GetEnvironmentVariable("EGP_QUALITY_ADDONS_PIXELS")
                        ?? throw new InvalidOperationException("GPUI requires an owned absolute pixel evidence path");
                    Func<Task> nextFrame = async () => { await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame); };
                    MethodInfo gpuMethod = type.GetMethod("Run", BindingFlags.Public | BindingFlags.Static)!;
                    await (Task)gpuMethod.Invoke(null, new object[] { this, nextFrame, report, pixelPath })!;
                    if (checks.Count == before) Check(suite + "/no_checks_executed", false);
                    continue;
                }
                MethodInfo method = type.GetMethod("Run", BindingFlags.Public | BindingFlags.Static,
                    null, new[] { typeof(Action<string, bool>) }, null)
                    ?? throw new MissingMethodException(type.FullName, "Run(Action<string,bool>)");
                method.Invoke(null, new object[] { report });
                if (checks.Count == before) Check(suite + "/no_checks_executed", false);
            }
            catch (Exception error)
            {
                GD.PrintErr(error is TargetInvocationException invocation ? invocation.InnerException : error);
                Check(suite + "/unhandled_exception", false);
            }
        }
        if (selected.Length == 0) Check("runner/no_suites_selected", false);
        string resultPath = Environment.GetEnvironmentVariable("EGP_QUALITY_ADDONS_RESULT")
            ?? throw new InvalidOperationException("EGP_QUALITY_ADDONS_RESULT must name an owned result file");
        int failed = checks.Count(c => !(bool)c["passed"]);
        System.IO.File.WriteAllText(resultPath, JsonSerializer.Serialize(new
        {
            schema = "egp-quality-addons-runtime-1", selected, checks, failed,
            framework = System.Runtime.InteropServices.RuntimeInformation.FrameworkDescription,
            runtime = Environment.Version.ToString()
        }, new JsonSerializerOptions { WriteIndented = true }) + "\n");
        GetTree().Quit(failed == 0 ? 0 : 1);
    }
}
