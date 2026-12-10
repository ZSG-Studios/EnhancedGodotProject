using System;
using Godot;

// The project leaves physics/2d and physics/3d/physics_engine at DEFAULT and has the Box2D and
// Box3D addons installed. DEFAULT must still resolve to the built-in Jolt Physics servers (they
// register at a higher priority than any addon), and they must work. The "PhysicsServer2D" and
// "PhysicsServer3D" singletons are thread-safe wrappers; the Jolt servers themselves are the
// "JoltPhysicsServer2D" and "JoltPhysicsServer3D" singletons.
public partial class BoxDefaultPhysics : Node
{
    private int passed, failed;

    private void Check(string name, bool ok)
    {
        if (ok) passed++; else failed++;
        GD.Print("BOX_DEFAULT_CHECK " + name + " " + (ok ? "pass" : "FAIL"));
    }

    public override void _Ready()
    {
        string server2D = Engine.HasSingleton("JoltPhysicsServer2D") ? Engine.GetSingleton("JoltPhysicsServer2D").GetClass() : "none";
        string server3D = Engine.HasSingleton("JoltPhysicsServer3D") ? Engine.GetSingleton("JoltPhysicsServer3D").GetClass() : "none";
        Check("server-2d-is-jolt", server2D == "JoltPhysicsServer2D");
        Check("server-3d-is-jolt", server3D == "JoltPhysicsServer3D");

        // The dummy servers report no shapes; a working server reports the one added.
        Rid space2D = PhysicsServer2D.SpaceCreate();
        Rid body2D = PhysicsServer2D.BodyCreate();
        Rid shape2D = PhysicsServer2D.CircleShapeCreate();
        try
        {
            PhysicsServer2D.SpaceSetActive(space2D, true);
            PhysicsServer2D.BodySetSpace(body2D, space2D);
            PhysicsServer2D.ShapeSetData(shape2D, 4.0f);
            PhysicsServer2D.BodyAddShape(body2D, shape2D, Transform2D.Identity);
            Check("jolt2d-body-holds-shape", PhysicsServer2D.BodyGetShapeCount(body2D) == 1);
        }
        finally
        {
            PhysicsServer2D.FreeRid(body2D);
            PhysicsServer2D.FreeRid(shape2D);
            PhysicsServer2D.FreeRid(space2D);
        }

        Rid space3D = PhysicsServer3D.SpaceCreate();
        Rid body3D = PhysicsServer3D.BodyCreate();
        Rid shape3D = PhysicsServer3D.SphereShapeCreate();
        try
        {
            PhysicsServer3D.SpaceSetActive(space3D, true);
            PhysicsServer3D.BodySetSpace(body3D, space3D);
            PhysicsServer3D.ShapeSetData(shape3D, 0.5f);
            PhysicsServer3D.BodyAddShape(body3D, shape3D, Transform3D.Identity);
            Check("jolt3d-body-holds-shape", PhysicsServer3D.BodyGetShapeCount(body3D) == 1);
        }
        finally
        {
            PhysicsServer3D.FreeRid(body3D);
            PhysicsServer3D.FreeRid(shape3D);
            PhysicsServer3D.FreeRid(space3D);
        }

        GD.Print($"EGP_BOX_DEFAULT_PHYSICS server2d={server2D} server3d={server3D} passed={passed} failed={failed}");
        GetTree().Quit(failed == 0 ? 0 : 1);
    }
}
