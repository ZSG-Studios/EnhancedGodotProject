#nullable enable
using Godot;
using Gde;
using System;
using System.Linq;
using Dictionary = Godot.Collections.Dictionary;
using JointType = Gde.Box2DNative.JointType;
using ShapeType = Gde.Box2DNative.ShapeType;
using TOIState = Gde.Box2DNative.TOIState;

internal sealed partial class Box2DLevelCases
{
    private void FailureBoundaries(Box2DNative api, long world)
    {
        api.WorldSetGravity(world, Vector2.Zero);
        (long anchor, _) = PolygonBody(api, world, Vector2.Zero, new Vector2(20, 20), false);
        (long body, long shape) = CircleBody(api, world, new Vector2(200, 0), 20);
        Dictionary def = api.DefaultDistanceJointDef();
        def["body_id_a"] = anchor;
        def["body_id_b"] = body;
        def["length"] = 200;
        long joint = api.DistanceJointCreate(world, def);
        _check("ownership: native body enumerates its shape and attached joint", api.BodyGetWorld(body) == world &&
            api.BodyGetShapes(body).SequenceEqual(new[] { shape }) && api.BodyGetJoints(body).SequenceEqual(new[] { joint }));
        _check("type boundary: wrong-family reads return empty or zero",
            api.ShapeGetCapsule(shape).Count == 0 && api.RevoluteJointGetMaxMotorTorque(joint) == 0);
        api.ShapeSetCapsule(shape, new Dictionary { ["center1"] = Vector2.Left, ["center2"] = Vector2.Right, ["radius"] = 2 });
        api.RevoluteJointSetMaxMotorTorque(joint, 1234);
        _check("type boundary: wrong-family writes preserve the real shape and joint",
            api.ShapeGetType(shape) == ShapeType.Circle && Near(Number(api.ShapeGetCircle(shape), "radius"), 20) &&
            api.JointGetType(joint) == JointType.Distance && Near(api.DistanceJointGetRestLength(joint), 200));

        byte[] image = api.WorldGetSnapshot(world);
        _check("snapshot boundary: the image has a header to validate", image.Length > 0);
        if (image.Length > 0)
        {
            image[0] ^= 0xff;
            long hash = api.WorldGetStateHash(world);
            Vector2 pose = api.BodyGetPosition(body);
            _check("snapshot boundary: empty and corrupt images cannot restore or create a world",
                !api.WorldRestoreFromSnapshot(world, System.Array.Empty<byte>()) &&
                !api.WorldRestoreFromSnapshot(world, image) && api.WorldCreateFromSnapshot(image) == 0 &&
                api.WorldCreateFromSnapshot(System.Array.Empty<byte>()) == 0);
            _check("snapshot boundary: rejection preserves the live world and all handles",
                api.WorldGetStateHash(world) == hash && api.BodyGetPosition(body) == pose &&
                api.BodyIsValid(body) && api.ShapeIsValid(shape) && api.JointIsValid(joint));
        }

        api.BodyDestroy(body);
        _check("ownership: removing the parent invalidates its shape and joint",
            !api.BodyIsValid(body) && !api.ShapeIsValid(shape) && !api.JointIsValid(joint) &&
            api.BodyGetJointCount(anchor) == 0);
        (long replacement, long newShape) = CircleBody(api, world, new Vector2(140, 0), 15);
        api.BodyDestroy(body);
        api.ShapeDestroy(shape);
        api.JointDestroy(joint);
        _check("ownership: stale destroys cannot reach the replacement",
            replacement != body && newShape != shape && api.BodyIsValid(replacement) && api.ShapeIsValid(newShape) &&
            api.BodyGetShapes(replacement).SequenceEqual(new[] { newShape }));
        Vector2 start = api.BodyGetPosition(replacement);
        api.BodySetLinearVelocity(replacement, new Vector2(120, 0));
        api.WorldStep(world, 0);
        api.WorldStep(world, -Step);
        _check("step boundary: nonpositive time steps leave a moving body in place",
            api.BodyGetPosition(replacement) == start);
        api.WorldStep(world, Step);
        _check("step boundary: a valid step after rejected time steps advances the body",
            api.BodyGetPosition(replacement).X > start.X);
        _check("invalid world: casts return no hit and snapshots stay empty",
            !api.WorldCastRayClosest(0, Vector2.Zero, Vector2.Right)["hit"].AsBool() &&
            api.WorldGetSnapshot(0).Length == 0);
    }

    private void Mover(Box2DNative api, long world)
    {
        PolygonBody(api, world, new Vector2(500, 0), new Vector2(25, 180), false);
        Dictionary capsule = new() { ["center1"] = new Vector2(0, -30), ["center2"] = new Vector2(0, 30), ["radius"] = 25 };
        float hit = api.WorldCastMover(world, Vector2.Zero, capsule, new Vector2(600, 0));
        _check("mover: the wall truncates the capsule cast near its geometric collision",
            Near(hit, 0.75f, 0.03f) && Near(api.WorldCastMover(world, new Vector2(0, 400), capsule, new Vector2(600, 0)), 1));
        var planes = api.WorldCollideMover(world, new Vector2(455, 0), capsule);
        _check("mover: the overlapping wall supplies a left-facing contact plane",
            planes.Any(value => value.AsGodotDictionary()["hit"].AsBool() &&
                value.AsGodotDictionary()["normal"].AsVector2().X < -0.99f));

        Godot.Collections.Array wall = new() { new Dictionary { ["normal"] = Vector2.Left, ["offset"] = 0f } };
        Dictionary resolved = api.SolvePlanes(new Vector2(10, -4), wall);
        Vector2 delta = resolved["delta"].AsVector2();
        Vector2 clipped = api.ClipVector(new Vector2(10, -4), resolved["planes"].AsGodotArray());
        // Box2D retains a small linear slop in the position correction.
        _check("mover: plane solve and velocity clip preserve motion parallel to the wall",
            delta.X >= -0.01f && delta.X < 1 && Near(delta.Y, -4) && Near(clipped.X, 0) && Near(clipped.Y, -4));

        Dictionary proxy = api.MakeProxy(new[] { Vector2.Zero }, 20);
        Dictionary stationary = new() { ["c1"] = Vector2.Zero, ["c2"] = Vector2.Zero };
        Dictionary approaching = new() { ["c1"] = new Vector2(100, 0), ["c2"] = Vector2.Zero };
        Dictionary toi = api.ComputeTimeOfImpact(proxy, proxy, stationary, approaching);
        _check("time of impact: approaching circles collide between the endpoints",
            Int(toi, "state") == (int)TOIState.Hit && Number(toi, "fraction") > 0.45f && Number(toi, "fraction") < 0.75f &&
            api.GetSweepTransform(approaching, 0.5f).Origin.DistanceTo(new Vector2(50, 0)) < 0.01f);
        Dictionary invalid = api.ComputeTimeOfImpact(new Dictionary(), proxy, stationary, approaching);
        _check("time of impact: an empty proxy produces the explicit failed state", Int(invalid, "state") == (int)TOIState.Failed);
    }

    private void JointMotors(Box2DNative api, long world)
    {
        api.WorldSetGravity(world, Vector2.Zero);
        api.WorldEnableSleeping(world, false);
        (long anchor, _) = PolygonBody(api, world, Vector2.Zero, new Vector2(10, 10), false);
        (long slider, _) = CircleBody(api, world, Vector2.Zero, 10);
        Dictionary def = api.DefaultPrismaticJointDef();
        def["body_id_a"] = anchor;
        def["body_id_b"] = slider;
        long joint = api.PrismaticJointCreate(world, def);
        api.PrismaticJointSetLimits(joint, -5, 60);
        api.PrismaticJointEnableLimit(joint, true);
        api.PrismaticJointSetTargetMotorSpeed(joint, 120);
        api.PrismaticJointSetMaxMotorForce(joint, 1_000_000);
        api.PrismaticJointEnableMotor(joint, true);
        _check("prismatic motor: limit, speed and maximum force round trip",
            api.PrismaticJointIsLimitEnabled(joint) && api.PrismaticJointIsMotorEnabled(joint) &&
            Near(api.PrismaticJointGetLowerLimit(joint), -5) && Near(api.PrismaticJointGetUpperLimit(joint), 60) &&
            Near(api.PrismaticJointGetTargetMotorSpeed(joint), 120) && Near(api.PrismaticJointGetMaxMotorForce(joint), 1_000_000));
        api.BodyApplyLinearImpulseToCenter(slider, new Vector2(0, 10_000));
        for (int tick = 0; tick < 60; tick++) api.WorldStep(world, Step);
        _check("prismatic motor: moves along the axis and stops at the upper limit",
            Near(api.PrismaticJointGetCurrentTranslation(joint), 60, 1.5f) &&
            Near(api.BodyGetPosition(slider).Y, 0, 1.5f) && MathF.Abs(api.PrismaticJointGetCurrentSpeed(joint)) < 3);
        api.PrismaticJointEnableMotor(joint, false);
        _check("prismatic motor: can be disabled independently of its limit",
            !api.PrismaticJointIsMotorEnabled(joint) && api.PrismaticJointIsLimitEnabled(joint));

        api.JointDestroy(joint);
        api.BodySetTransform(slider, Vector2.Zero, 0);
        api.BodySetLinearVelocity(slider, Vector2.Zero);
        def = api.DefaultRevoluteJointDef();
        def["body_id_a"] = anchor;
        def["body_id_b"] = slider;
        long hinge = api.RevoluteJointCreate(world, def);
        api.RevoluteJointSetLimits(hinge, -0.3f, 0.55f);
        api.RevoluteJointEnableLimit(hinge, true);
        api.RevoluteJointSetTargetMotorSpeed(hinge, 8);
        api.RevoluteJointSetMaxMotorTorque(hinge, 10_000_000);
        api.RevoluteJointEnableMotor(hinge, true);
        _check("revolute motor: angular limit, speed and torque round trip",
            api.RevoluteJointIsLimitEnabled(hinge) && api.RevoluteJointIsMotorEnabled(hinge) &&
            Near(api.RevoluteJointGetLowerLimit(hinge), -0.3f) && Near(api.RevoluteJointGetUpperLimit(hinge), 0.55f) &&
            Near(api.RevoluteJointGetTargetMotorSpeed(hinge), 8) && Near(api.RevoluteJointGetMaxMotorTorque(hinge), 10_000_000));
        for (int tick = 0; tick < 60; tick++) api.WorldStep(world, Step);
        float angle = api.RevoluteJointGetCurrentAngle(hinge);
        float displacement = api.BodyGetPosition(slider).Length();
        _check("revolute motor: reaches its upper limit without translating the anchor",
            Near(angle, 0.55f, 0.05f) && displacement < 0.1f);
    }

    private void ServerQueries()
    {
        Rid space = PhysicsServer2D.SpaceCreate();
        Rid rectangle = PhysicsServer2D.RectangleShapeCreate();
        Rid first = PhysicsServer2D.BodyCreate(), second = PhysicsServer2D.BodyCreate();
        Rid mover = PhysicsServer2D.BodyCreate();
        using var circle = new CircleShape2D { Radius = 8 };
        try
        {
            PhysicsServer2D.ShapeSetData(rectangle, new Vector2(20, 70));
            Place(first, new Vector2(100, 0), PhysicsServer2D.BodyMode.Static, rectangle);
            Place(second, new Vector2(200, 0), PhysicsServer2D.BodyMode.Static, rectangle);
            Place(mover, new Vector2(0, 250), PhysicsServer2D.BodyMode.Rigid, circle.GetRid());
            var server = Engine.GetSingleton("PhysicsServer2D");
            server.Call("body_set_user_data", mover, 703).Dispose();
            PhysicsServer2D.BodySetState(mover, PhysicsServer2D.BodyState.LinearVelocity, Vector2.Right * 180);
            (Box2DRollbackApi.GetInstance() ?? throw new InvalidOperationException("The Box2D rollback API is required."))
                .SpaceStep(space, Step);
            var records = server.Call("space_get_body_move_events", space).AsGodotArray();
            _check("Godot bodies: user data survives a manual space step", server.Call("body_get_user_data", mover).AsInt32() == 703);
            bool reported = false;
            for (int i = 0; i + 1 < records.Count; i += 2)
                reported |= records[i].AsInt32() == 703 && records[i + 1].AsTransform2D().IsEqualApprox(Pose(mover));
            _check("Godot move events: report the tagged body's stepped transform", reported && Pose(mover).Origin.X > 0);

            var state = PhysicsServer2D.SpaceGetDirectState(space);
            using var query = new PhysicsShapeQueryParameters2D { Shape = circle, Motion = new Vector2(300, 0) };
            Dictionary closest = state.Call("cast_shape", query).AsGodotDictionary();
            var all = state.Call("cast_shape_all", query, 4).AsGodotArray();
            _check("Godot shape casts: report closest and sorted multi-hit RIDs",
                closest.TryGetValue("rid", out Variant hit) && hit.AsRid() == first && all.Count == 2 &&
                all[0].AsGodotDictionary()["rid"].AsRid() == first && all[1].AsGodotDictionary()["rid"].AsRid() == second);
            query.Exclude = new Godot.Collections.Array<Rid> { first };
            Dictionary excluded = state.Call("cast_shape", query).AsGodotDictionary();
            var filtered = state.Call("cast_shape_all", query, 4).AsGodotArray();
            _check("Godot shape casts: closest and all-hit casts honor the same exclusion",
                excluded.TryGetValue("rid", out hit) && hit.AsRid() == second && filtered.Count == 1 &&
                filtered[0].AsGodotDictionary()["rid"].AsRid() == second);
            _check("Godot shape casts: zero cap returns no hits", state.Call("cast_shape_all", query, 0).AsGodotArray().Count == 0);
            query.Transform = new Transform2D(0, new Vector2(100, 0));
            query.Motion = Vector2.Zero;
            _check("Godot shape overlaps: respect the excluded body", state.IntersectShape(query).Count == 0);
            query.Exclude = new Godot.Collections.Array<Rid>();
            var overlap = state.IntersectShape(query);
            _check("Godot shape overlaps: clearing the exclusion reveals the body",
                overlap.Count == 1 && overlap[0]["rid"].AsRid() == first);
            using var ray = PhysicsRayQueryParameters2D.Create(Vector2.Zero, new Vector2(300, 0));
            ray.Exclude = new Godot.Collections.Array<Rid> { first };
            Dictionary rayHit = state.IntersectRay(ray);
            _check("Godot ray casts: the excluded RID does not block the further ray hit",
                rayHit.TryGetValue("rid", out hit) && hit.AsRid() == second);
        }
        finally
        {
            PhysicsServer2D.FreeRid(mover);
            PhysicsServer2D.FreeRid(first);
            PhysicsServer2D.FreeRid(second);
            PhysicsServer2D.FreeRid(rectangle);
            PhysicsServer2D.FreeRid(space);
        }

        void Place(Rid body, Vector2 at, PhysicsServer2D.BodyMode mode, Rid shape)
        {
            PhysicsServer2D.BodySetMode(body, mode);
            PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, new Transform2D(0, at));
            PhysicsServer2D.BodyAddShape(body, shape);
            PhysicsServer2D.BodySetSpace(body, space);
        }
    }
}
