#nullable enable
using System.Threading.Tasks;
using Example;
using Gde.Tests;
using Godot;

public partial class FrifloMainScene : Node
{
    public override void _Ready() => EgpTestHarness.RunReplicated(this, "friflo-main-scene", Run);

    private async Task<string> Run(EgpTestContext context)
    {
        const string path = "res://demos/friflo_ecs/test_multi_mesh.tscn";
        context.Require(ResourceLoader.Exists(path, "PackedScene"), "the legacy Friflo demo fixture is available");
        var scene = GD.Load<PackedScene>(path).Instantiate<Node3D>();
        GetTree().Root.AddChild(scene);
        try
        {
            var mesh = scene.GetNode<MoveDrones>("MultiMeshInstance3D-Cube");
            var count = scene.GetNode<Label>("Panel/Info/Entities");
            var fps = scene.GetNode<Label>("Panel/Info/FPS");
            await context.NextFrame();
            await context.NextFrame();
            CheckCount(context, mesh, count, 1024);
            context.Check("main scene hides its initial plane and runs its frame callback",
                !scene.GetNode<Node3D>("Plane").Visible && fps.Text.StartsWith("fps ", System.StringComparison.Ordinal));

            Press(scene, "Inc");
            await context.NextFrame();
            await context.NextFrame();
            CheckCount(context, mesh, count, 2048);

            foreach (string button in new[] { "Cube", "Ring", "Rings", "Plane" })
            {
                context.Require(scene.GetNode<Button>("Panel/VBoxContainer/" + button)
                    .IsConnected(BaseButton.SignalName.Pressed, new Callable(mesh, "SetTarget" + button)),
                    $"the shipped {button} button is wired to its shape callback");
                Press(scene, button);
                await context.NextFrame();
                CheckCount(context, mesh, count, 2048);
            }

            Press(scene, "Dec");
            await context.NextFrame();
            await context.NextFrame();
            CheckCount(context, mesh, count, 1024);
            GD.Print($"[friflo-scene] role={context.Role} seed={context.Seed} scene={path} counts=1024,2048,1024 selection=cube,ring,rings,plane");
            return "legacy-friflo-fixture;initialize;increase;shape-controls;decrease";
        }
        finally
        {
            scene.QueueFree();
        }
    }

    private static void Press(Node scene, string name) =>
        scene.GetNode<Button>("Panel/VBoxContainer/" + name).EmitSignal(BaseButton.SignalName.Pressed);

    private static void CheckCount(EgpTestContext context, MultiMeshInstance3D mesh, Label label, int count) =>
        context.Check($"scene renders and labels {count} active drones",
            mesh.Multimesh.InstanceCount == count && label.Text == $"Entities {count}");
}
