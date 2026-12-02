#nullable enable
using Godot;
using Gde;
using Gde.BoxLN;
using System;
using System.Collections.Generic;
using Dictionary = Godot.Collections.Dictionary;
using JointType = Gde.Box2DNative.JointType;

internal sealed partial class Box2DLevelCases
{
    private void Joints(Box2DNative api, long world)
    {
        api.WorldSetGravity(world, Vector2.Zero);
        (long fixedBody, _) = PolygonBody(api, world, Vector2.Zero, new Vector2(0.3f, 0.3f), false);
        (long bob, _) = CircleBody(api, world, new Vector2(3, 0), 0.3f);
        (JointType Type, Func<Dictionary> Defaults, Func<long, Dictionary, long> Create)[] families =
        {
            (JointType.Distance, api.DefaultDistanceJointDef, api.DistanceJointCreate),
            (JointType.Filter, api.DefaultFilterJointDef, api.FilterJointCreate),
            (JointType.Motor, api.DefaultMotorJointDef, api.MotorJointCreate),
            (JointType.Mover, api.DefaultMoverJointDef, api.MoverJointCreate),
            (JointType.Pogo, api.DefaultPogoJointDef, api.PogoJointCreate),
            (JointType.Prismatic, api.DefaultPrismaticJointDef, api.PrismaticJointCreate),
            (JointType.Revolute, api.DefaultRevoluteJointDef, api.RevoluteJointCreate),
            (JointType.Weld, api.DefaultWeldJointDef, api.WeldJointCreate),
            (JointType.Wheel, api.DefaultWheelJointDef, api.WheelJointCreate),
            (JointType.MotionLock, api.DefaultMotionLockJointDef, api.MotionLockJointCreate),
        };
        foreach (var (type, defaults, create) in families)
        {
            Dictionary def = defaults();
            def["body_id_a"] = fixedBody;
            def["body_id_b"] = bob;
            def["local_frame_a"] = new Transform2D(0, new Vector2(type == JointType.Distance ? 0 : 3, 0));
            if (type == JointType.Distance) def["length"] = 3f;
            long joint = create(world, def);
            bool valid = api.JointIsValid(joint);
            _check($"joint {type}: creates correct type, world and body identities", valid &&
                api.JointGetType(joint) == type && api.JointGetBodyA(joint) == fixedBody &&
                api.JointGetBodyB(joint) == bob && api.JointGetWorld(joint) == world);
            if (!valid) continue;
            api.JointSetUserData(joint, 700 + (int)type);
            _check($"joint {type}: stores user data and appears on the body",
                api.JointGetUserData(joint) == 700 + (int)type && api.BodyGetJointCount(bob) == 1);
            if (type == JointType.Distance)
            {
                api.DistanceJointSetRestLength(joint, 3);
                api.DistanceJointSetSpringHertz(joint, 6);
                api.DistanceJointSetSpringDampingRatio(joint, 0.75f);
                api.DistanceJointEnableSpring(joint, true);
                api.DistanceJointSetLimits(joint, 2.85f, 3.15f);
                api.DistanceJointEnableLimit(joint, true);
                _check("distance joint: spring and limits round trip", api.DistanceJointIsSpringEnabled(joint) &&
                    api.DistanceJointIsLimitEnabled(joint) && Near(api.DistanceJointGetRestLength(joint), 3) &&
                    Near(api.DistanceJointGetSpringHertz(joint), 6) && Near(api.DistanceJointGetSpringDampingRatio(joint), 0.75f) &&
                    Near(api.DistanceJointGetLowerLimit(joint), 2.85f) && Near(api.DistanceJointGetUpperLimit(joint), 3.15f));
                api.BodyApplyLinearImpulseToCenter(bob, new Vector2(2, 0));
                for (int i = 0; i < 60; i++) api.WorldStep(world, Step);
                _check("distance joint: solver resists displacement", Near(api.DistanceJointGetCurrentLength(joint), 3, 0.07f));
            }
            api.JointDestroy(joint);
            _check($"joint {type}: destruction invalidates it and detaches it", !api.JointIsValid(joint) &&
                api.BodyGetJointCount(bob) == 0);
            api.BodySetTransform(bob, new Vector2(3, 0), 0);
            api.BodySetLinearVelocity(bob, Vector2.Zero);
        }
    }

    private void DynamicTree()
    {
        using var tree = new Box2DNativeDynamicTree();
        tree.Create(4);
        try
        {
            Rect2 left = new(-4, -1, 2, 2), right = new(2, -1, 2, 2);
            int a = tree.CreateProxy(left, 1, 101);
            int b = tree.CreateProxy(right, 2, 202);
            Rect2 whole = new(-6, -2, 12, 4);
            _check("dynamic tree: proxies carry distinct masks, bounds and data", tree.IsValid() &&
                tree.GetProxyCount() == 2 && tree.GetUserData(b) == 202 && tree.GetCategoryBits(a) == 1 &&
                tree.GetProxyBounds(b).IsEqualApprox(right));
            _check("dynamic tree: two leaves have height but no non-root internal area",
                tree.GetHeight() > 0 && Near(tree.GetAreaRatio(), 0));
            _check("dynamic tree: filtered and unfiltered overlap counts differ",
                tree.OverlapAabb(whole, 2)["proxies"].AsGodotArray().Count == 1 &&
                tree.OverlapAabbAll(whole)["proxies"].AsGodotArray().Count == 2);
            _check("dynamic tree: ray and box sweep traverse both proxies",
                Hits(tree.CastRay(new Vector2(-6, 0), new Vector2(12, 0))).Count == 2 &&
                Hits(tree.CastBox(new Rect2(-6, -0.25f, 0.5f, 0.5f), new Vector2(12, 0))).Count == 2);
            tree.MoveProxy(b, new Rect2(10, -1, 2, 2));
            tree.SetCategoryBits(a, 4);
            tree.DestroyProxy(a);
            tree.Validate();
            _check("dynamic tree: move and removal update root bounds and overlap",
                tree.GetProxyCount() == 1 && tree.OverlapAabbAll(whole)["proxies"].AsGodotArray().Count == 0 &&
                tree.GetRootBounds().HasPoint(new Vector2(11, 0)) && tree.GetByteCount() > 0);
        }
        finally { tree.Destroy(); }
        _check("dynamic tree: explicit destruction invalidates the tree", !tree.IsValid());
    }

    private void ServerShapeIdReuse(Box2DNative native)
    {
        Rid space = PhysicsServer2D.SpaceCreate();
        Rid body = PhysicsServer2D.BodyCreate();
        Rid shape = PhysicsServer2D.CircleShapeCreate();
        try
        {
            PhysicsServer2D.ShapeSetData(shape, 10f);
            PhysicsServer2D.BodyAddShape(body, shape);
            PhysicsServer2D.BodySetSpace(body, space);
            long original = native.ShapeId(body);
            _check("Godot shape lifetime: attached shape has a native ID", native.ShapeIsValid(original));

            PhysicsServer2D.FreeRid(body);
            body = default;
            PhysicsServer2D.FreeRid(space);
            space = default;

            WithWorld(native, "reused native slot", world =>
            {
                var (replacementBody, replacementShape) = CircleBody(native, world, Vector2.Zero, 10f);
                _check("Godot shape lifetime: new world reuses the retired native shape ID",
                    original == replacementShape && native.ShapeIsValid(replacementShape));

                // The freed body remains queued for deletion. Freeing its shape resource first
                // used to let the retired instance remove the live shape from the new world.
                PhysicsServer2D.FreeRid(shape);
                shape = default;
                _check("Godot shape lifetime: retiring the old shape leaves its replacement attached",
                    native.ShapeIsValid(replacementShape) && native.ShapeGetBody(replacementShape) == replacementBody &&
                    native.BodyGetShapes(replacementBody).Length == 1);
            });
        }
        finally
        {
            if (body.IsValid) PhysicsServer2D.FreeRid(body);
            if (shape.IsValid) PhysicsServer2D.FreeRid(shape);
            if (space.IsValid) PhysicsServer2D.FreeRid(space);
        }
    }

    private void ServerRollback(Box2DNative native)
    {
        Box2DRollbackApi? api = Box2DRollbackApi.GetInstance();
        _check("Godot server: live rollback API available", api?.IsAvailable == true);
        if (api == null || !api.IsAvailable) return;
        Rid space = PhysicsServer2D.SpaceCreate(), other = PhysicsServer2D.SpaceCreate();
        Rid shape = PhysicsServer2D.CircleShapeCreate(), body = PhysicsServer2D.BodyCreate();
        Rid churn = default;
        try
        {
            PhysicsServer2D.ShapeSetData(shape, 10f);
            PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
            PhysicsServer2D.BodyAddShape(body, shape);
            PhysicsServer2D.BodySetSpace(body, space);
            PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, new Transform2D(0, new Vector2(40, -160)));
            PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(80, 0));
            api.SpaceStep(space, Step);
            long originalBody = native.BodyId(body), originalShape = native.ShapeId(body);
            _check("Godot server: RID bridges to the native world, body and shape", native.WorldId(space) != 0 &&
                native.BodyWorldId(body) == native.WorldId(space) && native.BodyIsValid(originalBody) &&
                native.ShapeIsValid(originalShape) && native.BodyShapeIds(body).Length == 1);
            var ring = new BoxLNRollback2D(api, space, 4);
            ring.Capture(10);
            byte[] snapshot = api.SpaceSnapshot(space);
            _check("Godot server: captures opaque nonempty snapshots and holds the ring",
                snapshot.Length > 0 && ring.HasTick(10) && ring.BytesHeld > 0);
            _check("Godot server: snapshot rejects a different space", !api.SpaceRestore(other, snapshot));
            Transform2D anchor = Pose(body);
            for (int i = 0; i < 12; i++) api.SpaceStep(space, Step);
            Transform2D first = Pose(body);
            _check("Godot server: manual steps move the body away from the anchor", first.Origin.DistanceTo(anchor.Origin) > 3);
            _check("Godot server: replay anchor restores", ring.Restore(10) && Pose(body).Origin.DistanceTo(anchor.Origin) < 0.1f);
            bool replayed = ring.Resimulate(10, 22, Step, _ => { });
            _check("Godot server: BoxLN manual replay preserves pose and native IDs", replayed &&
                Pose(body).Origin.DistanceTo(first.Origin) < 0.1f && native.BodyId(body) == originalBody &&
                native.ShapeId(body) == originalShape);

            churn = PhysicsServer2D.BodyCreate();
            PhysicsServer2D.BodySetSpace(churn, space);
            api.SpaceStep(space, Step);
            Transform2D beforeRejectedRestore = Pose(body);
            _check("Godot server: changed topology refuses restore without touching the live world",
                !api.SpaceRestore(space, snapshot) && Pose(body).IsEqualApprox(beforeRejectedRestore) &&
                PhysicsServer2D.BodyGetSpace(churn) == space);
            PhysicsServer2D.FreeRid(churn);
            churn = default;
            PhysicsServer2D.FreeRid(body);
            body = default;
            PhysicsServer2D.FreeRid(shape);
            shape = default;
            api.SpaceStep(space, Step);
            _check("Godot server: freeing the body then its shape leaves the space step-safe", native.WorldId(space) != 0);
        }
        finally
        {
            if (churn.IsValid) PhysicsServer2D.FreeRid(churn);
            if (body.IsValid) PhysicsServer2D.FreeRid(body);
            if (shape.IsValid) PhysicsServer2D.FreeRid(shape);
            PhysicsServer2D.FreeRid(other);
            PhysicsServer2D.FreeRid(space);
        }
    }

    private static Transform2D Pose(Rid body) => PhysicsServer2D.BodyGetDirectState(body).Transform;

    private ulong Stress(Box2DNative api, long world, int seed)
    {
        const int bodyCount = 64, runTicks = 240, intervals = 30;
        var rng = new Random(seed);
        api.WorldSetGravity(world, new Vector2(0, 10) * ArenaUnit);
        PolygonBody(api, world, new Vector2(0, 12) * ArenaUnit, new Vector2(18, 0.5f) * ArenaUnit, false);
        PolygonBody(api, world, new Vector2(-17, 6) * ArenaUnit, new Vector2(0.5f, 7f) * ArenaUnit, false);
        PolygonBody(api, world, new Vector2(17, 6) * ArenaUnit, new Vector2(0.5f, 7f) * ArenaUnit, false);
        var bodies = new List<long>(bodyCount);
        for (int i = 0; i < bodyCount; i++)
        {
            Vector2 at = new Vector2(-11 + i % 16 * 1.4f, 2 + i / 16 * 1.4f) * ArenaUnit;
            long body = (i & 1) == 0 ? CircleBody(api, world, at, 0.42f * ArenaUnit).Body
                : PolygonBody(api, world, at, new Vector2(0.4f, 0.4f) * ArenaUnit, true).Body;
            api.BodySetLinearVelocity(body, new Vector2(rng.Next(-8, 9) * 0.1f, 0) * ArenaUnit);
            bodies.Add(body);
        }
        byte[] initial = api.WorldGetSnapshot(world);
        long oldHash = api.WorldGetStateHash(world);
        _check("stress: all resident and boundary bodies have shapes before stepping",
            Int(api.WorldGetCounters(world), "shape_count") == bodyCount + 3 &&
            bodies.TrueForAll(body => api.BodyGetShapes(body).Length == 1));
        _check("native snapshot: nonempty state image from a populated world", initial.Length > 0);
        long clone = api.WorldCreateFromSnapshot(initial);
        bool cloneValid = api.WorldIsValid(clone);
        if (cloneValid)
        {
            var cloneCounters = api.WorldGetCounters(clone);
            _check("native snapshot: new world reconstructs bodies and shapes", clone != world &&
                Int(cloneCounters, "body_count") == bodyCount + 3 && Int(cloneCounters, "shape_count") == bodyCount + 3);
        }
        else _check("native snapshot: new world reconstructs bodies and shapes", false);
        if (cloneValid) api.WorldDestroy(clone);

        (ulong first, bool firstValid, int firstChurn) = Replay();
        long firstHash = api.WorldGetStateHash(world);
        _check("stress: moving bodies change the native state hash", firstHash != oldHash);
        bool restored = api.WorldRestoreFromSnapshot(world, initial);
        _check("native snapshot: in-place restore preserves resident body handles",
            restored && bodies.TrueForAll(api.BodyIsValid));
        if (!restored) return 0;
        (ulong second, bool secondValid, int secondChurn) = Replay();
        _check("stress: 64 resident bodies stay finite and bounded through 240 steps", firstValid && secondValid);
        _check("stress: 30 churn bodies per run are destroyed and population returns to baseline",
            firstChurn == intervals && secondChurn == intervals && Int(api.WorldGetCounters(world), "body_count") == bodyCount + 3);
        _check("stress: the settled pile includes at least 64 active contacts",
            Int(api.WorldGetCounters(world), "contact_count") >= bodyCount);
        _check("stress: seeded replay reproduces the whole quantized motion trace", first == second && first != 0);
        _check("stress: restored replay reproduces the exact final native state hash", api.WorldGetStateHash(world) == firstHash);
        return first;

        (ulong Trace, bool Valid, int Churn) Replay()
        {
            ulong trace = 14695981039346656037UL;
            bool valid = true;
            int destroyed = 0;
            for (int tick = 0; tick < runTicks; tick++)
            {
                long spawned = 0;
                if (tick % 8 == 0)
                    spawned = CircleBody(api, world, new Vector2(-13 + tick % 24, 0.2f) * ArenaUnit, 0.38f * ArenaUnit).Body;
                api.WorldStep(world, Step);
                if (spawned != 0)
                {
                    api.BodyDestroy(spawned);
                    if (!api.BodyIsValid(spawned)) destroyed++;
                }
                if ((tick + 1) % 15 != 0) continue;
                foreach (long body in bodies)
                {
                    Vector2 p = api.BodyGetPosition(body) / ArenaUnit;
                    bool bounded = p.IsFinite() && MathF.Abs(p.X) < 18 && p.Y < 13 && p.Y > -10;
                    valid &= bounded;
                    if (!bounded) continue;
                    trace = unchecked((trace ^ (uint)MathF.Round(p.X * 10)) * 1099511628211UL);
                    trace = unchecked((trace ^ (uint)MathF.Round(p.Y * 10)) * 1099511628211UL);
                }
            }
            return (trace, valid, destroyed);
        }
    }
}
