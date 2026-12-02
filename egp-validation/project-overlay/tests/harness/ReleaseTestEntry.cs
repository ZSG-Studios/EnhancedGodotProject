using System;
using Godot;

public partial class ReleaseTestEntry : Node
{
    private const string SceneArgument = "--egp-test-scene=";

    public override void _Ready()
    {
        foreach (string argument in OS.GetCmdlineUserArgs())
        {
            if (!argument.StartsWith(SceneArgument, StringComparison.Ordinal))
                continue;

            string scene = argument[SceneArgument.Length..];
            Callable.From(() => OpenTest(scene)).CallDeferred();
            return;
        }
    }

    private void OpenTest(string scene)
    {
        if (!scene.StartsWith("res://tests/", StringComparison.Ordinal) ||
            !scene.EndsWith(".tscn", StringComparison.Ordinal) ||
            scene.Contains("..", StringComparison.Ordinal) || scene.Contains('\\') ||
            GetTree().ChangeSceneToFile(scene) != Error.Ok)
        {
            GD.PushError($"The test package could not open {scene}.");
            GetTree().Quit(1);
        }
    }
}
