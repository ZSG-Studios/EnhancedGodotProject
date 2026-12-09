#nullable enable
using System;
using System.Threading.Tasks;
using Gde.Generated;
using Gde.Tests;
using Godot;

namespace EGP.Tests;

public partial class GameplayLibraryLevel : Node
{
    [Export] public string Scenario { get; set; } = "";

    private Label? _result;
    private Control? _graph;
    private float[] _samples = [];

    public override void _Ready()
    {
        if (!DisplayServer.GetName().Equals("headless", StringComparison.OrdinalIgnoreCase))
            BuildView();

        EgpTestHarness.RunReplicated(this, Scenario, async context =>
        {
            await context.NextFrame();
            if (GameplayLibraries.IsOptional(Scenario) && !GameplayLibraries.IsAvailable(Scenario))
            {
                if (_result != null) _result.Text = "Optional addon unavailable";
                context.Skip($"{Scenario} optional addon unavailable");
                return "unavailable";
            }

            int passed = 0, failed = 0;
            string outcome = GameplayLibraries.Run(this, Scenario, context.Seed, (name, ok) =>
            {
                context.Check(name, ok);
                if (ok) passed++;
                else failed++;
            }, ShowSamples);
            if (_result != null)
                _result.Text = $"{passed} passed · {failed} failed\n{outcome}";
            return outcome;
        });
    }

    private void BuildView()
    {
        var margin = new MarginContainer();
        AddChild(margin);
        margin.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        margin.AddThemeConstantOverride("margin_left", 28);
        margin.AddThemeConstantOverride("margin_right", 28);
        margin.AddThemeConstantOverride("margin_top", 24);
        margin.AddThemeConstantOverride("margin_bottom", 24);
        var column = new VBoxContainer();
        column.AddThemeConstantOverride("separation", 16);
        margin.AddChild(column);
        string name = Scenario switch
        {
            "limboai" => "LimboAI state transitions",
            "opus" => "Opus codec round trip",
            "glaze" => "Glaze JSON round trip",
            "fastnoise2" => "FastNoise2 terrain samples",
            _ => Scenario,
        };
        var title = new Label { Text = name };
        title.AddThemeFontSizeOverride("font_size", 28);
        column.AddChild(title);
        _result = new Label { Text = "Running fixture…" };
        column.AddChild(_result);
        if (Scenario is "limboai" or "opus" or "fastnoise2")
        {
            _graph = new Control { CustomMinimumSize = new Vector2(560, 180) };
            _graph.Draw += DrawSamples;
            column.AddChild(_graph);
        }
    }

    private void ShowSamples(float[] samples)
    {
        _samples = samples;
        _graph?.QueueRedraw();
    }

    private void DrawSamples()
    {
        if (_graph == null || _samples.Length < 2) return;
        Vector2 size = _graph.Size;
        _graph.DrawRect(new Rect2(Vector2.Zero, size), new Color("#16242f"));
        _graph.DrawLine(new Vector2(0, size.Y / 2), new Vector2(size.X, size.Y / 2), new Color("#557082"));
        var curve = new Vector2[_samples.Length];
        for (int i = 0; i < _samples.Length; i++)
            curve[i] = new Vector2(size.X * i / (_samples.Length - 1),
                size.Y * (0.5f - 0.44f * Math.Clamp(_samples[i], -1, 1)));
        _graph.DrawPolyline(curve, new Color("#68e1c4"), 2, true);
    }
}
