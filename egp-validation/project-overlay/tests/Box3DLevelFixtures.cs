#nullable enable
using System;
using System.Collections.Generic;
using System.Linq;
using Gde;
using Gde.Tests;
using Godot;
using Dictionary = Godot.Collections.Dictionary;

internal static partial class Box3DLevelFixtures
{
    private const float Step = 1f / 60f;
    private const int RecordedFrames = 120;
    private const int ChurnRounds = 64;
    private const int ChurnBatch = 16;

    public static int CheckNativeWorlds(EgpTestContext context)
    {
        using var native = new Box3DNative();
        using var definition = native.DefaultWorldDef();
        long world = native.CreateWorld(definition);
        long other = native.CreateWorld(definition);
        long floorHull = native.MakeBoxHull(8, 0.5f, 8);
        long recording = native.CreateRecording(4 * 1024 * 1024);
        try
        {
            context.Require(native.WorldIsValid(world) && native.WorldIsValid(other) && world != other,
                "native worlds have separate live IDs");
            context.Require(floorHull != 0 && recording != 0, "native hull and recording allocate");
            native.WorldEnableSleeping(world, false);
            native.WorldSetGravity(world, new Vector3(0, -10, 0));
            native.WorldSetGravity(other, Vector3.Zero);
            long floor = NewNativeBody(native, world, new Vector3(0, -0.5f, 0), false);
            using var shapeDef = native.DefaultShapeDef();
            shapeDef["enable_contact_events"] = true;
            long floorShape = native.CreateHullShape(floor, shapeDef, floorHull);
            long ball = NewNativeBody(native, world, new Vector3(0, 3, 0));
            long ballShape = AddSphere(native, ball, shapeDef);
            long otherBall = NewNativeBody(native, other, new Vector3(0, 3, 0));
            AddSphere(native, otherBall, shapeDef);
            context.Require(native.ShapeIsValid(floorShape) && native.ShapeIsValid(ballShape),
                "native hull and sphere produce valid shapes");

            context.Require(native.WorldStartRecording(world, recording), "native world starts in-memory recording");
            int beginCount = 0;
            try
            {
                using var recordedFilter = native.DefaultQueryFilter();
                using var recordedRay = native.WorldCastRayClosest(world, new Vector3(0, 5, 0),
                    new Vector3(0, -6, 0), recordedFilter);
                context.Check("recorded first-frame ray hits the airborne ball",
                    recordedRay["hit"].AsBool() && recordedRay["shape_id"].AsInt64() == ballShape);
                for (int frame = 0; frame < RecordedFrames; frame++)
                {
                    native.WorldStep(world, Step, 4);
                    using var events = native.WorldGetContactEvents(world);
                    using var begins = events["begin_events"].AsGodotArray();
                    foreach (Variant item in begins)
                    {
                        using var contact = item.AsGodotDictionary();
                        long a = contact["shape_id_a"].AsInt64();
                        long b = contact["shape_id_b"].AsInt64();
                        if ((a == ballShape && b == floorShape) || (a == floorShape && b == ballShape))
                            beginCount++;
                    }
                }
            }
            finally
            {
                native.WorldStopRecording(world);
            }

            context.Check("native contact begins once for the expected floor and ball shapes", beginCount == 1);
            context.Check("explicit stepping settles the ball within the expected height",
                Math.Abs(native.BodyGetPosition(ball).Y - 0.5f) < 0.04f);
            context.Check("stepping one native world leaves the other world untouched",
                native.BodyGetWorld(otherBall) == other && native.BodyGetPosition(otherBall) == new Vector3(0, 3, 0));
            using var filter = native.DefaultQueryFilter();
            using var ray = native.WorldCastRayClosest(world, new Vector3(0, 3, 0), new Vector3(0, -4, 0), filter);
            context.Check("native ray returns the ball before the floor", ray["hit"].AsBool() && ray["shape_id"].AsInt64() == ballShape);
            using var overlap = native.WorldOverlapAabb(world, new Aabb(new Vector3(-1, 0.2f, -1), new Vector3(2, 1, 2)), filter, 8);
            context.Check("native AABB query includes the ball", overlap["shape_ids"].AsInt64Array().Contains(ballShape));
            CheckDistanceJoint(context, native, other);

            byte[] bytes = native.RecordingGetData(recording);
            using var replay = new Box3DReplayPlayer();
            context.Require(bytes.Length > 0 && replay.Create(bytes), "Box3D replay loads the fresh recording bytes");
            try
            {
                context.Check("replay contains the expected frames and bodies",
                    replay.GetFrameCount() == RecordedFrames && replay.GetBodyCount() == 2 && replay.GetFrame() == 0);
                int advanced = 0;
                // The replay may consume its end marker on the call after the final physics step.
                for (int call = 0; call <= RecordedFrames && !replay.IsAtEnd(); call++)
                    if (replay.StepFrame()) advanced++;
                context.Check($"replay reaches the end after {advanced} steps with divergence frame {replay.GetDivergeFrame()}",
                    replay.IsAtEnd() && advanced == RecordedFrames && replay.GetFrame() == RecordedFrames && !replay.HasDiverged());
                replay.Restart();
                context.Check("replay restarts at frame zero", replay.GetFrame() == 0);
                CheckReplayOperations(context, native, replay, recording, bytes);
            }
            finally
            {
                replay.Destroy();
            }

            return beginCount;
        }
        finally
        {
            if (native.WorldIsValid(world)) native.DestroyWorld(world);
            if (native.WorldIsValid(other)) native.DestroyWorld(other);
            if (floorHull != 0) native.DestroyHull(floorHull);
            if (recording != 0) native.DestroyRecording(recording);
        }
    }

    private static void CheckDistanceJoint(EgpTestContext context, Box3DNative native, long world)
    {
        native.WorldSetGravity(world, new Vector3(0, -10, 0));
        long anchor = NewNativeBody(native, world, new Vector3(5, 5, 0), false);
        long load = NewNativeBody(native, world, new Vector3(6, 5, 0));
        using var shapeDef = native.DefaultShapeDef();
        AddSphere(native, load, shapeDef);
        using var definition = native.DefaultDistanceJointDef();
        definition["body_id_a"] = anchor;
        definition["body_id_b"] = load;
        definition["length"] = 1f;
        long joint = native.CreateDistanceJoint(world, definition);
        context.Require(native.JointIsValid(joint), "native distance joint allocates");
        context.Check("native distance joint binds the intended bodies",
            native.JointGetBodyA(joint) == anchor && native.JointGetBodyB(joint) == load);
        for (int frame = 0; frame < 35; frame++)
            native.WorldStep(world, Step, 4);
        context.Check("native distance joint constrains the moving load",
            Mathf.Abs(native.DistanceJointGetCurrentLength(joint) - 1) < 0.04f &&
            native.BodyGetPosition(load).Y < 4.5f);
        native.DestroyJoint(joint, true);
        context.Check("destroying a native joint invalidates its ID", !native.JointIsValid(joint));
    }

    public static int CheckDynamicTree(EgpTestContext context)
    {
        using var tree = new Box3DDynamicTree();
        context.Require(tree.Create(16), "standalone Box3D dynamic tree allocates");
        var region = new Aabb(Vector3.Zero, new Vector3(2, 2, 2));
        int first = tree.CreateProxy(region, 1, 11);
        int second = tree.CreateProxy(region, 2, 22);
        try
        {
            context.Require(first >= 0 && second >= 0 && first != second, "dynamic tree allocates distinct proxies");
            using var query = tree.Query(region, 2, false);
            using var hits = query["hits"].AsGodotArray();
            using var entry = hits.Count == 1 ? hits[0].AsGodotDictionary() : new Dictionary();
            context.Check("tree category mask returns only the second proxy",
                entry.TryGetValue("user_data", out Variant payload) && payload.AsInt64() == 22);
            using var closest = tree.QueryClosest(Vector3.One, 2, false);
            context.Check("tree nearest query returns second proxy's payload",
                closest["found"].AsBool() && closest["user_data"].AsInt64() == 22);
            context.Check("tree moves a proxy", tree.MoveProxy(second, new Aabb(Vector3.One * 20, region.Size)));
            using var after = tree.Query(region, 2, false);
            using var afterHits = after["hits"].AsGodotArray();
            context.Check("the old region no longer finds the moved proxy", afterHits.Count == 0);
            context.Check("tree destroys a proxy and preserves its sibling",
                tree.DestroyProxy(first) && tree.GetProxyCount() == 1 && tree.GetUserData(second) == 22);
            tree.Rebuild();
            context.Check("rebuilt tree passes native validation", tree.Validate());
            CheckTreeOperations(context, tree, second, region);
            return hits.Count;
        }
        finally
        {
            tree.Destroy();
        }
    }

    public static (int Retired, Vector3 EndPosition) CheckSnapshot(EgpTestContext context)
    {
        GodotObject server = Engine.GetSingleton("Box3DPhysicsServer3D");
        Rid space = PhysicsServer3D.SpaceCreate();
        Rid other = PhysicsServer3D.SpaceCreate();
        Rid shape = PhysicsServer3D.SphereShapeCreate();
        Rid body = PhysicsServer3D.BodyCreate();
        Rid added = default;
        try
        {
            PhysicsServer3D.SpaceSetActive(space, false);
            PhysicsServer3D.SpaceSetActive(other, false);
            PhysicsServer3D.ShapeSetData(shape, 0.5f);
            PhysicsServer3D.BodySetMode(body, PhysicsServer3D.BodyMode.Rigid);
            PhysicsServer3D.BodyAddShape(body, shape);
            PhysicsServer3D.BodySetSpace(body, space);
            PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.Transform,
                new Transform3D(Basis.Identity, new Vector3(0, 5, 0)));
            PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.LinearVelocity, new Vector3(2, 0, 0));
            server.Call("space_step", space, Step).Dispose();
            using var native = new Box3DNative();
            long originalId = native.BodyIdFromRid(body);
            Transform3D before = ReadPose(body);
            using Variant snapshot = server.Call("space_snapshot", space);
            context.Require(snapshot.AsGodotObject() != null, "Godot space captures a live Box3D snapshot");
            StepSpace(server, space);
            Transform3D target = ReadPose(body);
            context.Check("manual space steps move the body beyond the captured pose", target.Origin.DistanceTo(before.Origin) > 0.2f);
            context.Check("a different space refuses the snapshot", !Restore(server, other, snapshot));
            context.Require(Restore(server, space, snapshot), "the original space restores its snapshot");
            context.Check("restore preserves the original Godot RID and native body ID",
                ReadPose(body).IsEqualApprox(before) && originalId != 0 && native.BodyIdFromRid(body) == originalId);
            StepSpace(server, space);
            context.Check("manual replay reaches the same pose after restoring", ReadPose(body).IsEqualApprox(target));

            added = PhysicsServer3D.BodyCreate();
            PhysicsServer3D.BodySetMode(added, PhysicsServer3D.BodyMode.Rigid);
            PhysicsServer3D.BodyAddShape(added, shape);
            PhysicsServer3D.BodySetSpace(added, space);
            context.Check("a topology change refuses the earlier snapshot without moving the existing body",
                !Restore(server, space, snapshot) && ReadPose(body).IsEqualApprox(target));
            return CheckChurn(context, native);
        }
        finally
        {
            if (added.IsValid) PhysicsServer3D.FreeRid(added);
            PhysicsServer3D.FreeRid(body);
            PhysicsServer3D.FreeRid(shape);
            PhysicsServer3D.FreeRid(other);
            PhysicsServer3D.FreeRid(space);
        }
    }

    private static (int Retired, Vector3 EndPosition) CheckChurn(EgpTestContext context, Box3DNative native)
    {
        var first = RunChurn(native, context.Seed);
        var second = RunChurn(native, context.Seed);
        context.Check("seeded native churn retires every destroyed body and its attached shape",
            first.Retired == ChurnRounds * ChurnBatch && second.Retired == first.Retired);
        context.Check("seeded native churn produces the same trajectory across two fresh worlds",
            first.Positions.Count == ChurnRounds && first.Positions.SequenceEqual(second.Positions) &&
            first.Positions.All(position => position.IsFinite()) && first.Positions[0].Y > first.Positions[^1].Y);
        return (first.Retired, first.Positions[^1]);
    }

    private static (int Retired, List<Vector3> Positions) RunChurn(Box3DNative native, int seed)
    {
        using var worldDef = native.DefaultWorldDef();
        using var shapeDef = native.DefaultShapeDef();
        long world = native.CreateWorld(worldDef);
        var random = new Random(seed);
        var positions = new List<Vector3>(ChurnRounds);
        int retired = 0;
        try
        {
            native.WorldSetGravity(world, new Vector3(0, -10, 0));
            long reference = NewNativeBody(native, world, new Vector3(0, 20, 0));
            AddSphere(native, reference, shapeDef);
            var batch = new (long Body, long Shape)[ChurnBatch];
            for (int round = 0; round < ChurnRounds; round++)
            {
                for (int i = 0; i < batch.Length; i++)
                {
                    long body = NewNativeBody(native, world, new Vector3(3 + i * 2, 4 + random.NextSingle(), 0));
                    batch[i] = (body, AddSphere(native, body, shapeDef));
                }
                float impulse = 0.04f * random.NextSingle() - 0.02f;
                native.BodyApplyLinearImpulseToCenter(reference, Vector3.Right * impulse, true);
                native.WorldStep(world, Step, 4);
                foreach ((long body, long shape) in batch)
                {
                    bool wasLive = native.BodyIsValid(body) && native.ShapeIsValid(shape);
                    native.DestroyBody(body);
                    if (wasLive && !native.BodyIsValid(body) && !native.ShapeIsValid(shape))
                        retired++;
                }
                positions.Add(native.BodyGetPosition(reference));
            }
            return (retired, positions);
        }
        finally
        {
            native.DestroyWorld(world);
        }
    }

    private static long NewNativeBody(Box3DNative native, long world, Vector3 position, bool dynamic = true)
    {
        using var definition = native.DefaultBodyDef();
        definition["type"] = dynamic ? 2 : 0;
        definition["position"] = position;
        return native.CreateBody(world, definition);
    }

    private static long AddSphere(Box3DNative native, long body, Dictionary shapeDef)
    {
        using var sphere = new Dictionary { ["radius"] = 0.5f };
        return native.CreateSphereShape(body, shapeDef, sphere);
    }

    private static Transform3D ReadPose(Rid body)
    {
        using Variant value = PhysicsServer3D.BodyGetState(body, PhysicsServer3D.BodyState.Transform);
        return value.AsTransform3D();
    }

    private static void StepSpace(GodotObject server, Rid space)
    {
        for (int i = 0; i < 30; i++)
            server.Call("space_step", space, Step).Dispose();
    }

    private static bool Restore(GodotObject server, Rid space, Variant snapshot)
    {
        using Variant restored = server.Call("space_restore", space, snapshot);
        return restored.AsBool();
    }
}
