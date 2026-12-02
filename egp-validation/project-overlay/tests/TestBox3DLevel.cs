#nullable enable
using System;
using System.Threading.Tasks;
using Gde;
using Gde.BoxLN;
using Gde.Tests;
using Godot;

public partial class TestBox3DLevel : Node3D
{
    private Label _status = null!;

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "box3d-level", RunLevel);

    private async Task<string> RunLevel(EgpTestContext context)
    {
        context.Require(Box3DPhysics.IsAvailable, "Box3D is the active 3D physics server");
        int nativeContacts = Box3DLevelFixtures.CheckNativeWorlds(context);
        int advancedHits = Box3DLevelFixtures.CheckAdvancedNativeApi(context);
        Box3DLevelFixtures.CheckLoadedJointsAndMeshMaterials(context);
        int treeHits = Box3DLevelFixtures.CheckDynamicTree(context);
        var (retiredBodies, churnEnd) = Box3DLevelFixtures.CheckSnapshot(context);
        BoxLNEcsSimulationChecks.Run3D(context.Check);

        BuildView();
        var floor = new StaticBody3D();
        AddBody(floor, new BoxShape3D { Size = new Vector3(12, 1, 6) },
            new BoxMesh { Size = new Vector3(12, 1, 6) }, new Vector3(0, -0.5f, 0), new Color("27374b"));
        var sphere = new RigidBody3D { ContactMonitor = true, MaxContactsReported = 4 };
        int floorContacts = 0;
        sphere.BodyEntered += body => { if (body is StaticBody3D) floorContacts++; };
        AddBody(sphere, new SphereShape3D { Radius = 0.5f }, new SphereMesh { Radius = 0.5f, Height = 1 },
            new Vector3(-3.5f, 4, 0), new Color("52c5bb"));
        var capsule = new RigidBody3D();
        AddBody(capsule, new CapsuleShape3D { Radius = 0.4f, Height = 1.6f },
            new CapsuleMesh { Radius = 0.4f, Height = 1.6f }, new Vector3(-0.5f, 3, 0), new Color("f7ac57"));

        var anchor = new StaticBody3D { Name = "JointAnchor", Position = new Vector3(3, 4, 0) };
        AddChild(anchor);
        var pendulum = new RigidBody3D { Name = "Pendulum", AngularDamp = 1 };
        AddBody(pendulum, new BoxShape3D { Size = Vector3.One }, new BoxMesh { Size = Vector3.One },
            new Vector3(3, 2, 0), new Color("93a5f4"));
        var pin = new PinJoint3D
        {
            Position = anchor.Position,
            NodeA = new NodePath("../JointAnchor"),
            NodeB = new NodePath("../Pendulum"),
        };
        AddChild(pin);
        pendulum.ApplyCentralImpulse(new Vector3(2, 0, 0));

        for (int tick = 0; tick < 150; tick++)
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

        context.Check("Godot sphere and capsule settle on the Box3D floor",
            Mathf.Abs(sphere.Position.Y - 0.5f) < 0.08f && capsule.Position.Y is > 0.3f and < 0.9f);
        context.Check("Godot emits one floor contact entry for the sphere", floorContacts == 1);
        Vector3 pivot = pendulum.ToGlobal(new Vector3(0, 2, 0));
        context.Check("Godot pin joint keeps its anchor under impulse",
            pivot.DistanceTo(anchor.GlobalPosition) < 0.12f && pendulum.Position.Y > 1.5f);
        using var ray = PhysicsRayQueryParameters3D.Create(new Vector3(-3.5f, 3, 0), new Vector3(-3.5f, -1, 0));
        using var hit = GetWorld3D().DirectSpaceState.IntersectRay(ray);
        bool hasRid = hit.TryGetValue("rid", out Variant rid);
        bool hitSphere;
        using (rid)
            hitSphere = hasRid && rid.AsRid() == sphere.GetRid();
        context.Check("Godot ray query returns the original sphere RID", hitSphere);
        Box3DLevelFixtures.CheckMoverExclusions(context, GetWorld3D().DirectSpaceState, floor.GetRid());

        _status.Text = "Box3D test level\nCollision shapes, contact event, pin joint and ray query checked.\nSee Output for the fixture results.";
        return FormattableString.Invariant(
            $"box3d:native-contacts={nativeContacts},scene-contacts={floorContacts},tree-hits={treeHits},advanced-hits={advancedHits},ray-hit={hitSphere},retired={retiredBodies},churn-x={churnEnd.X:F3},churn-y={churnEnd.Y:F3}");
    }

    private void AddBody(PhysicsBody3D body, Shape3D shape, Mesh mesh, Vector3 position, Color color)
    {
        body.Position = position;
        body.AddChild(new CollisionShape3D { Shape = shape });
        body.AddChild(new MeshInstance3D
        {
            Mesh = mesh,
            MaterialOverride = new StandardMaterial3D { AlbedoColor = color },
        });
        AddChild(body);
    }

    private void BuildView()
    {
        var camera = new Camera3D { Position = new Vector3(8, 7, 14), Current = true, Fov = 46 };
        AddChild(camera);
        camera.LookAt(new Vector3(0, 1.2f, 0));
        AddChild(new DirectionalLight3D { RotationDegrees = new Vector3(-55, -35, 0), ShadowEnabled = true });
        var overlay = new CanvasLayer();
        _status = new Label { Position = new Vector2(16, 16), Text = "Box3D test level\nChecking contacts and constraints…" };
        overlay.AddChild(_status);
        AddChild(overlay);
    }
}
