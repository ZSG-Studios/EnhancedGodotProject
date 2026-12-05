#nullable enable
using System;
using System.IO;
using System.Text.Json;
using Godot;

public partial class TestLevelIndex : Control
{
    private Label status = null!;
    internal const string PackagedManifest = "res://tests/index/test-matrix.json";
    private const string WorkspaceManifest = "../egp-tools/test-matrix.json";

    public override void _Ready()
    {
        status = GetNode<Label>("%Status");
        var levels = GetNode<VBoxContainer>("%Levels");
        try
        {
            using var manifest = ReadManifest();
            if (manifest.RootElement.GetProperty("version").GetInt32() != 1)
                throw new InvalidDataException("Unsupported test matrix version.");

            foreach (JsonElement entry in manifest.RootElement.GetProperty("cases").EnumerateArray())
            {
                string id = entry.GetProperty("id").GetString() ?? "";
                string scene = entry.GetProperty("scene").GetString() ?? "";
                bool optional = entry.GetProperty("optional").GetBoolean();
                string? extension = entry.TryGetProperty("extension", out JsonElement field) ? field.GetString() : null;
                if (string.IsNullOrWhiteSpace(id) || !scene.StartsWith("res://", StringComparison.Ordinal))
                    throw new InvalidDataException("The test matrix contains an invalid scene entry.");

                bool sceneExists = ResourceLoader.Exists(scene, "PackedScene");
                bool extensionLoaded = extension == null || GDExtensionManager.IsExtensionLoaded(extension);
                string reason = !sceneExists ? "Scene resource is missing" :
                    !extensionLoaded ? (optional ? "Optional extension is unavailable" : "Required extension is unavailable") : "";
                var button = new Button
                {
                    Text = id + (reason.Length == 0 ? "" : $" ({reason})"),
                    Disabled = reason.Length != 0,
                    TooltipText = extension == null ? scene : $"{scene}\n{extension}",
                    SizeFlagsHorizontal = SizeFlags.ExpandFill
                };
                button.Pressed += () => Launch(id, scene);
                levels.AddChild(button);
            }
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or JsonException or
                                          InvalidOperationException or System.Collections.Generic.KeyNotFoundException or FormatException)
        {
            status.Text = $"Could not load test levels. {exception.Message}";
        }
    }

    internal static JsonDocument ReadManifest()
    {
        using var packed = Godot.FileAccess.Open(PackagedManifest, Godot.FileAccess.ModeFlags.Read);
        if (packed != null)
            return JsonDocument.Parse(packed.GetAsText());

        if (!OS.HasFeature("editor"))
            throw new FileNotFoundException($"The QA export is missing {PackagedManifest}.");

        string projectDirectory = ProjectSettings.GlobalizePath("res://");
        return JsonDocument.Parse(File.ReadAllText(Path.Combine(projectDirectory, WorkspaceManifest)));
    }

    private void Launch(string id, string scene)
    {
        Error result = GetTree().ChangeSceneToFile(scene);
        if (result != Error.Ok)
            status.Text = $"Could not open {id}. {result}";
    }
}

