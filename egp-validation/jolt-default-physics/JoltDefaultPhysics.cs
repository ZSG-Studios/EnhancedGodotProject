using System;
using Godot;

// The project leaves both physics engines at DEFAULT. The Jolt singletons
// identify the active servers, and the body/shape checks exercise both wrappers.
public partial class JoltDefaultPhysics : Node
{
    private int passed, failed;

    private void Check(string name, bool ok)
    {
        if (ok) passed++; else failed++;
        GD.Print("JOLT_DEFAULT_CHECK " + name + " " + (ok ? "pass" : "FAIL"));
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

        GD.Print($"EGP_JOLT_DEFAULT_PHYSICS server2d={server2D} server3d={server3D} passed={passed} failed={failed}");
        GetTree().Quit(failed == 0 ? 0 : 1);
    }
}
