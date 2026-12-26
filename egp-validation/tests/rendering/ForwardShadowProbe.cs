#nullable enable
using Godot;
using System;

/// <summary>Explicit diagnostic entry for the isolated Vulkan Forward+ shadow fixture.</summary>
public partial class ForwardShadowProbe : Node
{
    private const int CaptureFailed = 1;
    private const int DiagnosticOnly = 2;
    private static readonly TimeSpan ReadbackDeadline = TimeSpan.FromSeconds(10);

    [Export]
    public PackedScene? Fixture { get; set; }

    public override async void _Ready()
    {
        var tree = GetTree();
        int exitCode;
        try
        {
            await ToSignal(tree, SceneTree.SignalName.ProcessFrame);
            var driver = new ForwardShadowPhases
            {
                Fixture = Fixture ?? throw new InvalidOperationException("Assign res://forward_shadow.tscn to the probe."),
            };

            try
            {
                AddChild(driver);
                var observations = await ForwardShadowHarness.CaptureAsync(driver, ReadbackDeadline);
                foreach (var result in observations)
                {
                    var observation = result.Observation;
                    GD.Print($"FORWARD_SHADOW_OBSERVATION phase={observation.Producer.Phase} " +
                        $"frame={observation.ColorFrameIndex} missing={result.Missing}");
                }
            }
            finally
            {
                // The harness task includes observer drain. Keep the tree alive until the driver exits.
                bool insideTree = driver.IsInsideTree();
                driver.QueueFree();
                if (insideTree)
                    await ToSignal(driver, Node.SignalName.TreeExited);
            }

            GD.Print("FORWARD_SHADOW_DIAGNOSTIC_COMPLETE acceptance=blocked");
            exitCode = DiagnosticOnly;
        }
        catch (Exception error)
        {
            GD.PushError($"FORWARD_SHADOW_DIAGNOSTIC_FAILED {error}");
            exitCode = CaptureFailed;
        }

        tree.Quit(exitCode);
    }
}
