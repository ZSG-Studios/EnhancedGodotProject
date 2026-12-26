using System;
using Godot;

namespace QualityAddons;

public static class JoltCases
{
    private const float Step = 1.0f / 60;

    public static void Run(Action<string, bool> check)
    {
        Check2D(check);
        Check3D(check);
    }

    private static void Check2D(Action<string, bool> check)
    {
        GodotObject server = Engine.GetSingleton("JoltPhysicsServer2D")
            ?? throw new InvalidOperationException("The Jolt Physics 2D server is required.");
        Rid space = PhysicsServer2D.SpaceCreate();
        Rid shape = PhysicsServer2D.CircleShapeCreate();
        Rid body = PhysicsServer2D.BodyCreate();
        bool freeRequested = false;
        try
        {
            PhysicsServer2D.SpaceSetActive(space, false);
            PhysicsServer2D.ShapeSetData(shape, 1.0f);
            PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
            PhysicsServer2D.BodyAddShape(body, shape);
            PhysicsServer2D.BodySetParam(body, PhysicsServer2D.BodyParameter.GravityScale, 0.0f);
            PhysicsServer2D.BodySetSpace(body, space);
            PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(10, 0));
            check("2d-shape-attached", PhysicsServer2D.BodyGetShape(body, 0) == shape);
            using Variant first = server.Call("space_step", space, Step);
            check("2d-manual-step", first.AsBool());
            check("2d-body-moved", PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.Transform).AsTransform2D().Origin.X > 0);

            int calls = 0;
            bool attachedInCallback = false;
            PhysicsServer2D.BodySetStateSyncCallback(body, Callable.From<PhysicsDirectBodyState2D>(_ =>
            {
                if (++calls != 1) return;
                PhysicsServer2D.FreeRid(space);
                freeRequested = true;
                attachedInCallback = PhysicsServer2D.BodyGetSpace(body) == space;
            }));
            using Variant second = server.Call("space_step", space, Step);
            check("2d-next-manual-step", second.AsBool());
            check("2d-one-callback", calls == 1);
            check("2d-space-free-deferred", attachedInCallback);
            check("2d-body-detached-after-flush", freeRequested && !PhysicsServer2D.BodyGetSpace(body).IsValid);
        }
        finally
        {
            PhysicsServer2D.BodySetStateSyncCallback(body, default);
            PhysicsServer2D.FreeRid(body);
            PhysicsServer2D.FreeRid(shape);
            if (!freeRequested) PhysicsServer2D.FreeRid(space);
        }
    }

    private static void Check3D(Action<string, bool> check)
    {
        GodotObject server = Engine.GetSingleton("JoltPhysicsServer3D")
            ?? throw new InvalidOperationException("The Jolt Physics 3D server is required.");
        Rid space = PhysicsServer3D.SpaceCreate();
        Rid shape = PhysicsServer3D.SphereShapeCreate();
        Rid body = PhysicsServer3D.BodyCreate();
        try
        {
            PhysicsServer3D.SpaceSetActive(space, false);
            PhysicsServer3D.ShapeSetData(shape, 1.0f);
            PhysicsServer3D.BodySetMode(body, PhysicsServer3D.BodyMode.Rigid);
            PhysicsServer3D.BodyAddShape(body, shape);
            PhysicsServer3D.BodySetParam(body, PhysicsServer3D.BodyParameter.GravityScale, 0.0f);
            PhysicsServer3D.BodySetSpace(body, space);
            PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.LinearVelocity, new Vector3(10, 0, 0));

            Vector3 Position() => PhysicsServer3D.BodyGetState(body, PhysicsServer3D.BodyState.Transform).AsTransform3D().Origin;
            Vector3 start = Position();
            using Variant image = server.Call("space_snapshot", space);
            check("3d-captured-native-state", image.AsByteArray().Length > 0);
            using Variant first = server.Call("space_step", space, Step);
            Vector3 advanced = Position();
            check("3d-manual-step-moved-body", first.AsBool() && advanced.X > start.X);
            using Variant restored = server.Call("space_restore", space, image);
            check("3d-restore-reset-body", restored.AsBool() && Position().IsEqualApprox(start));
            using Variant replay = server.Call("space_step", space, Step);
            check("3d-replay-matched", replay.AsBool() && Position().IsEqualApprox(advanced));
        }
        finally
        {
            PhysicsServer3D.FreeRid(body);
            PhysicsServer3D.FreeRid(shape);
            PhysicsServer3D.FreeRid(space);
        }
    }
}
