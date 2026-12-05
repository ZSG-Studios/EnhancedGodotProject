#nullable enable
using System;
using System.IO;
using System.Linq;
using Gde;
using Gde.Tests;
using Godot;
using Array = Godot.Collections.Array;
using Dictionary = Godot.Collections.Dictionary;

internal static partial class Box3DLevelFixtures
{
    public static int CheckAdvancedNativeApi(EgpTestContext context)
    {
        using var native = new Box3DNative();
        using var worldDef = native.DefaultWorldDef();
        long world = native.CreateWorld(worldDef);
        context.Require(native.WorldIsValid(world), "advanced native fixture allocates its world");
        try
        {
            CheckTuning(context, native, world);
            CheckPoweredJoints(context, native, world);
            int hits = CheckCastsAndEvents(context, native, world);
            CheckGeometry(context, native, worldDef);
            return hits;
        }
        finally
        {
            native.DestroyWorld(world);
        }
    }

    private static void CheckTuning(EgpTestContext context, Box3DNative native, long world)
    {
        native.WorldSetGravity(world, Vector3.Zero);
        native.WorldEnableSleeping(world, true);
        native.WorldEnableContinuous(world, false);
        native.WorldEnableWarmStarting(world, false);
        context.Check("native world reads back sleep, continuous and warm-start toggles",
            native.WorldIsSleepingEnabled(world) && !native.WorldIsContinuousEnabled(world) &&
            !native.WorldIsWarmStartingEnabled(world) && native.WorldGetGravity(world) == Vector3.Zero);
        native.WorldEnableContinuous(world, true);
        native.WorldEnableWarmStarting(world, true);
        context.Check("native world restores continuous collision and warm starting",
            native.WorldIsContinuousEnabled(world) && native.WorldIsWarmStartingEnabled(world));
        native.WorldSetRestitutionThreshold(world, 1.25f);
        native.WorldSetRestitutionIterations(world, 3);
        native.WorldSetHitEventThreshold(world, 0.75f);
        native.WorldSetMaximumLinearSpeed(world, 35f);
        native.WorldSetContactTuning(world, 45f, 0.5f, 2f);
        native.WorldSetContactRecycleDistance(world, 0.05f);
        native.WorldSetUserData(world, 918);
        context.Check("native world round-trips restitution, hit and velocity tuning",
            Near(native.WorldGetRestitutionThreshold(world), 1.25f) && native.WorldGetRestitutionIterations(world) == 3 &&
            Near(native.WorldGetHitEventThreshold(world), 0.75f) && Near(native.WorldGetMaximumLinearSpeed(world), 35f) &&
            Near(native.WorldGetContactRecycleDistance(world), 0.05f) && native.WorldGetUserData(world) == 918);
        native.WorldSetWorkerCount(world, 2);
        context.Check("native world configures two solver workers", native.WorldGetWorkerCount(world) == 2);
        native.WorldSetWorkerCount(world, 1);

        using var shapeDef = native.DefaultShapeDef();
        long body = NewNativeBody(native, world, new Vector3(50, 0, 0));
        long shape = AddSphere(native, body, shapeDef);
        context.Require(native.ShapeIsValid(shape), "tuning fixture attaches a live sphere");
        try
        {
            native.BodySetName(body, "tuning fixture");
            native.BodySetUserData(body, 813);
            native.BodySetLinearDamping(body, 0.3f);
            native.BodySetAngularDamping(body, 0.4f);
            native.BodySetGravityScale(body, 0.5f);
            native.BodySetSleepThreshold(body, 0.15f);
            native.BodySetBullet(body, true);
            native.BodyEnableContactRecycling(body, true);
            context.Check("managed body setters round-trip identity, damping, sleep, gravity and flags",
                native.BodyGetName(body) == "tuning fixture" && native.BodyGetUserData(body) == 813 &&
                Near(native.BodyGetLinearDamping(body), 0.3f) && Near(native.BodyGetAngularDamping(body), 0.4f) &&
                Near(native.BodyGetGravityScale(body), 0.5f) && Near(native.BodyGetSleepThreshold(body), 0.15f) &&
                native.BodyIsBullet(body) && native.BodyIsContactRecyclingEnabled(body));

            float shapeMass = native.BodyGetMass(body);
            using var mass = native.BodyGetMassData(body);
            mass["mass"] = 4f;
            native.BodySetMassData(body, mass);
            context.Check("body mass override updates both mass and inverse mass",
                Near(native.BodyGetMass(body), 4f) && Near(native.BodyGetInverseMass(body), 0.25f));
            native.BodyApplyMassFromShapes(body);
            context.Check("mass can be recomputed from the attached shape",
                shapeMass > 0f && Near(native.BodyGetMass(body), shapeMass));
            native.BodySetAwake(body, false);
            context.Check("native body enters the sleeping set", !native.BodyIsAwake(body));
            native.BodyApplyForceToCenter(body, Vector3.Right, true);
            native.BodyApplyTorque(body, Vector3.Up, true);
            native.WorldStep(world, Step, 4);
            context.Check("force and torque wake the body and change both velocities",
                native.BodyIsAwake(body) && native.BodyGetLinearVelocity(body).X > 0f && native.BodyGetAngularVelocity(body).Y > 0f);
            native.BodySetLinearVelocity(body, Vector3.Right * 3f);
            bool moved = false;
            for (int i = 0; i < 5; i++)
            {
                native.WorldStep(world, Step, 4);
                Vector3 livePosition = native.BodyGetPosition(body);
                using var moves = native.WorldGetBodyEvents(world);
                using var entries = moves["move_events"].AsGodotArray();
                moved |= livePosition.X > 50f && AnyEntry(entries, entry => entry["body_id"].AsInt64() == body &&
                    entry["user_data"].AsInt64() == 813 && entry["transform"].AsTransform3D().Origin.IsEqualApprox(livePosition));
            }
            context.Check("movement event carries the body's ID, user data and moved transform", moved);
        }
        finally
        {
            native.DestroyBody(body);
        }
        context.Check("destroyed body and shape IDs fail validity and stale world lookup",
            !native.BodyIsValid(body) && !native.ShapeIsValid(shape) && native.BodyGetWorld(body) == 0);
    }

    private static void CheckPoweredJoints(EgpTestContext context, Box3DNative native, long world)
    {
        long anchor = NewNativeBody(native, world, new Vector3(25, 0, 0), false);
        long rotor = NewNativeBody(native, world, new Vector3(25, 0, 0));
        using var shapeDef = native.DefaultShapeDef();
        AddSphere(native, rotor, shapeDef);
        try
        {
            using var definition = native.DefaultRevoluteJointDef();
            definition["body_id_a"] = anchor;
            definition["body_id_b"] = rotor;
            long joint = native.CreateRevoluteJoint(world, definition);
            context.Require(native.JointIsValid(joint), "managed revolute joint allocates");
            native.RevoluteJointEnableMotor(joint, true);
            native.RevoluteJointSetMotorSpeed(joint, 2f);
            native.RevoluteJointSetMaxMotorTorque(joint, 20f);
            native.RevoluteJointSetLimits(joint, -0.4f, 0.4f);
            native.RevoluteJointEnableLimit(joint, true);
            native.JointSetUserData(joint, 261);
            native.JointSetTorqueThreshold(joint, 0.01f);
            context.Check("revolute motor, limits and user data round-trip",
                native.RevoluteJointIsMotorEnabled(joint) && native.RevoluteJointIsLimitEnabled(joint) &&
                Near(native.RevoluteJointGetMotorSpeed(joint), 2f) && Near(native.RevoluteJointGetMaxMotorTorque(joint), 20f) &&
                Near(native.RevoluteJointGetLowerLimit(joint), -0.4f) && Near(native.RevoluteJointGetUpperLimit(joint), 0.4f) &&
                native.JointGetUserData(joint) == 261);
            bool reported = false;
            float maxAngle = 0f;
            for (int i = 0; i < 60; i++)
            {
                native.WorldStep(world, Step, 4);
                maxAngle = Math.Max(maxAngle, Math.Abs(native.RevoluteJointGetAngle(joint)));
                using var events = native.WorldGetJointEvents(world);
                using var entries = events["joint_events"].AsGodotArray();
                reported |= AnyEntry(entries, entry => entry["joint_id"].AsInt64() == joint && entry["user_data"].AsInt64() == 261);
            }
            context.Check($"revolute motor changes the angle while respecting its limits (max {maxAngle:F3})",
                maxAngle is > 0.08f and < 0.48f);
            context.Check("joint threshold event retains configured joint ID and user data", reported);
            native.DestroyJoint(joint, true);

            using var slideDef = native.DefaultPrismaticJointDef();
            slideDef["body_id_a"] = anchor;
            slideDef["body_id_b"] = rotor;
            long slide = native.CreatePrismaticJoint(world, slideDef);
            context.Require(native.JointIsValid(slide), "managed prismatic joint allocates");
            native.PrismaticJointEnableMotor(slide, true);
            native.PrismaticJointSetMotorSpeed(slide, 1.5f);
            native.PrismaticJointSetMaxMotorForce(slide, 10f);
            context.Check("prismatic motor speed and force round-trip",
                native.PrismaticJointIsMotorEnabled(slide) && Near(native.PrismaticJointGetMotorSpeed(slide), 1.5f) &&
                Near(native.PrismaticJointGetMaxMotorForce(slide), 10f));
            native.DestroyJoint(slide, true);
        }
        finally
        {
            native.DestroyBody(rotor);
            native.DestroyBody(anchor);
        }
    }

    private static int CheckCastsAndEvents(EgpTestContext context, Box3DNative native, long world)
    {
        long hull = native.MakeBoxHull(2, 0.5f, 2);
        context.Require(hull != 0, "cast fixture allocates its floor hull");
        long floor = NewNativeBody(native, world, new Vector3(-12, -0.5f, 0), false);
        long ball = NewNativeBody(native, world, new Vector3(-12, 3, 0));
        long sensor = NewNativeBody(native, world, new Vector3(8, 0, 0), false);
        long visitor = NewNativeBody(native, world, new Vector3(8, 0, 0));
        try
        {
            using var shapeDef = native.DefaultShapeDef();
            using var groundFilter = native.DefaultFilter();
            groundFilter["category_bits"] = 1L;
            shapeDef["filter"] = groundFilter;
            long groundShape = native.CreateHullShape(floor, shapeDef, hull);
            long ballShape = AddSphere(native, ball, shapeDef);
            long visitorShape = AddSphere(native, visitor, shapeDef);
            native.ShapeEnableSensorEvents(visitorShape, true);
            shapeDef["is_sensor"] = true;
            shapeDef["enable_sensor_events"] = true;
            long sensorShape = AddSphere(native, sensor, shapeDef);
            context.Require(native.ShapeIsValid(groundShape) && native.ShapeIsValid(ballShape) &&
                native.ShapeIsValid(visitorShape) && native.ShapeIsSensor(sensorShape), "cast fixture attaches ground, movers and sensor");
            native.ShapeEnableHitEvents(ballShape, true);
            native.BodySetLinearVelocity(ball, new Vector3(0, -7, 0));
            native.WorldStep(world, Step, 4);
            context.Check("sensor begin event carries the exact sensor and visitor IDs",
                HasSensorEvent(native, world, "begin_events", sensorShape, visitorShape));
            native.BodySetTransform(visitor, new Vector3(11, 0, 0), Quaternion.Identity);
            native.WorldStep(world, Step, 4);
            context.Check("sensor end event carries the same shape IDs after separation",
                HasSensorEvent(native, world, "end_events", sensorShape, visitorShape));

            bool validHit = false;
            for (int i = 0; i < 45; i++)
            {
                native.WorldStep(world, Step, 4);
                using var contacts = native.WorldGetContactEvents(world);
                using var reported = contacts["hit_events"].AsGodotArray();
                foreach (Variant entry in reported)
                {
                    using var hit = entry.AsGodotDictionary();
                    long a = hit["shape_id_a"].AsInt64(), b = hit["shape_id_b"].AsInt64();
                    if ((a == ballShape && b == groundShape) || (b == ballShape && a == groundShape))
                    {
                        int[] contactId = hit["contact_id"].AsInt32Array();
                        using var data = native.ContactGetData(contactId);
                        validHit |= hit["approach_speed"].AsSingle() > 1f &&
                            hit["normal"].AsVector3().LengthSquared() > 0.9f && native.ContactIsValid(contactId) &&
                            data["shape_id_a"].AsInt64() == a && data["shape_id_b"].AsInt64() == b;
                    }
                }
            }
            context.Check("impact delivers shape IDs, contact ID, normal and positive approach speed", validHit);
            using var filter = native.DefaultQueryFilter();
            Vector3 origin = new(-12, 4, 0);
            Vector3 down = new(0, -6, 0);
            Vector3[] points = [Vector3.Zero];
            using var cast = native.WorldCastShape(world, origin, points, 0.2f, down, filter, 8, false);
            using var castHits = cast["hits"].AsGodotArray();
            context.Check("multi-hit sphere sweep returns both bodies and normalized fractions",
                AnyEntry(castHits, hit => hit["shape_id"].AsInt64() == ballShape && hit["fraction"].AsSingle() is > 0f and < 1f) &&
                AnyEntry(castHits, hit => hit["shape_id"].AsInt64() == groundShape && hit["fraction"].AsSingle() is > 0f and < 1f));
            using var onlyStatic = native.WorldCastRayStatic(world, origin, down, filter, 8, false);
            using var staticHits = onlyStatic["hits"].AsGodotArray();
            context.Check("static-only ray excludes the dynamic ball", staticHits.Count == 1 &&
                AnyEntry(staticHits, hit => hit["shape_id"].AsInt64() == groundShape));
            using var overlap = native.WorldOverlapShape(world, native.BodyGetPosition(ball), points, 0.2f, filter, 8);
            context.Check("shape overlap identifies the ball at its current pose",
                overlap["shape_ids"].AsInt64Array().Contains(ballShape));
            using var bodyHit = native.BodyCastRay(ball, origin, down, filter, 1f, native.BodyGetTransform(ball));
            context.Check("body ray uses a translated body transform", bodyHit["hit"].AsBool());
            using var category = native.ShapeGetFilter(ballShape);
            category["category_bits"] = 4L;
            native.ShapeSetFilter(ballShape, category, true);
            filter["mask_bits"] = 4L;
            using var filtered = native.WorldCastRay(world, origin, down, filter, 8, false);
            using var selected = filtered["hits"].AsGodotArray();
            context.Check($"query mask returns the updated category and excludes the ground ({selected.Count} hits)", selected.Count == 1 &&
                AnyEntry(selected, hit => hit["shape_id"].AsInt64() == ballShape));
            return castHits.Count;
        }
        finally
        {
            native.DestroyBody(visitor);
            native.DestroyBody(sensor);
            native.DestroyBody(ball);
            native.DestroyBody(floor);
            native.DestroyHull(hull);
        }
    }

    private static bool HasSensorEvent(Box3DNative native, long world, string key, long sensor, long visitor)
    {
        using var events = native.WorldGetSensorEvents(world);
        using var entries = events[key].AsGodotArray();
        return AnyEntry(entries, entry => entry["sensor_shape_id"].AsInt64() == sensor && entry["visitor_shape_id"].AsInt64() == visitor);
    }

    private static void CheckGeometry(EgpTestContext context, Box3DNative native, Dictionary worldDef)
    {
        long world = native.CreateWorld(worldDef), hull = native.MakeBoxHull(1, 0.5f, 1);
        long mesh = native.CreateGridMesh(4, 4, 1f, 1, false);
        long terrain = native.CreateHeightField(new float[16], [], Vector3.One, 4, 4, -1f, 1f, false);
        long compound = 0, restored = 0;
        try
        {
            context.Require(native.WorldIsValid(world) && hull != 0 && mesh != 0 && terrain != 0,
                "geometry fixture builds native hull, grid mesh and heightfield resources");
            using var def = native.DefaultShapeDef();
            long body = NewNativeBody(native, world, Vector3.Zero, false);
            Vector3 offset = new(7, 1, 0);
            long transformed = native.CreateTransformedHullShape(body, def, hull, new Transform3D(Basis.Identity, offset), new Vector3(2, 1, 1));
            long meshShape = native.CreateMeshShape(NewNativeBody(native, world, new Vector3(20, 0, 0), false), def, mesh, Vector3.One);
            long terrainShape = native.CreateHeightFieldShape(NewNativeBody(native, world, new Vector3(40, 0, 0), false), def, terrain);
            context.Require(native.ShapeIsValid(transformed) && native.ShapeIsValid(meshShape) && native.ShapeIsValid(terrainShape),
                "transformed hull, grid mesh and heightfield attach as live shapes");
            Aabb hullBounds = native.ShapeGetAabb(transformed);
            context.Check("transformed hull bounds reflect both translation and non-uniform scale",
                hullBounds.GetCenter().IsEqualApprox(offset) && Mathf.Abs(hullBounds.Size.X - 4) < 0.1f);
            using var meshInfo = native.GetMeshInfo(mesh);
            using var terrainInfo = native.GetHeightFieldInfo(terrain);
            context.Check("geometry resources expose grid and terrain dimensions",
                meshInfo["vertex_count"].AsInt32() > 0 && terrainInfo["column_count"].AsInt32() > 0 &&
                native.ComputeMeshAabb(mesh, Transform3D.Identity, Vector3.One).Size.X > 0 &&
                native.ComputeHeightFieldAabb(terrain, Transform3D.Identity).Size.X > 0);
            using var filter = native.DefaultQueryFilter();
            foreach (long shape in new[] { transformed, meshShape, terrainShape })
            {
                Aabb aabb = native.ShapeGetAabb(shape);
                using var hit = native.WorldCastRayClosest(world, aabb.GetCenter() + Vector3.Up * 5, Vector3.Down * 10, filter);
                context.Check($"geometry shape type {native.ShapeGetType(shape)} participates in world ray casts",
                    hit["hit"].AsBool() && hit["shape_id"].AsInt64() == shape);
            }

            using var first = new Dictionary { ["center"] = Vector3.Left, ["radius"] = 0.4f };
            using var second = new Dictionary { ["center"] = Vector3.Right, ["radius"] = 0.4f };
            using var spheres = new Array { first, second };
            using var compoundDef = new Dictionary { ["spheres"] = spheres };
            compound = native.CreateCompound(compoundDef);
            context.Require(compound != 0, "compound grows from two sphere entries");
            byte[] bytes = native.SerializeCompound(compound);
            CheckMalformedCompound(context, native, bytes);
            restored = native.CompoundFromBytes(bytes);
            context.Require(bytes.Length > 0 && restored != 0, "compound bytes restore a separate resource handle");
            using var info = native.GetCompoundInfo(restored);
            using var child = native.GetCompoundSphere(restored, 1);
            context.Check("compound serialization preserves child count, sphere and bounds",
                info["valid"].AsBool() && info["sphere_count"].AsInt32() == 2 && child["valid"].AsBool() &&
                native.ComputeCompoundAabb(restored, Transform3D.Identity).Size.X > 2.5f);
            long baked = native.CreateBakedCompoundShape(NewNativeBody(native, world, new Vector3(60, 0, 0), false), def, restored);
            context.Require(native.ShapeIsValid(baked), "restored compound bakes into a world shape");
            using var compoundHit = native.WorldCastRayClosest(world, new Vector3(61, 3, 0), Vector3.Down * 6, filter);
            context.Check("baked compound ray reports the compound shape ID",
                compoundHit["hit"].AsBool() && compoundHit["shape_id"].AsInt64() == baked);
        }
        finally
        {
            if (native.WorldIsValid(world)) native.DestroyWorld(world);
            if (restored != 0) native.DestroyCompound(restored);
            if (compound != 0) native.DestroyCompound(compound);
            if (terrain != 0) native.DestroyHeightField(terrain);
            if (mesh != 0) native.DestroyMesh(mesh);
            if (hull != 0) native.DestroyHull(hull);
        }
    }

    private static void CheckTreeOperations(EgpTestContext context, Box3DDynamicTree tree, int proxy, Aabb region)
    {
        context.Check("tree category bits can be changed and read back",
            tree.SetCategoryBits(proxy, 8) && tree.GetCategoryBits(proxy) == 8);
        var expanded = new Aabb(new Vector3(19, 19, 19), new Vector3(5, 5, 5));
        context.Check("tree enlargement and root bounds contain the enlarged proxy",
            tree.EnlargeProxy(proxy, expanded) && tree.GetAabb(proxy).Encloses(expanded) &&
            tree.GetRootBounds().Encloses(expanded));
        tree.Rebuild();
        context.Check("full tree rebuild preserves valid structure, bounds and allocated storage",
            tree.Validate() && tree.GetProxyCount() == 1 && tree.GetRootBounds().Encloses(expanded) &&
            tree.GetByteCount() > 0 && tree.GetHeight() >= 0);
        tree.Rebuild(false);
        context.Check("incremental tree rebuild clears moved state",
            tree.ValidateNoMoved());
        Vector3 origin = new(21, 21, 14);
        using var ray = tree.RayCast(origin, Vector3.Back * 12, 8, false);
        using var rayHits = ray["hits"].AsGodotArray();
        using var box = tree.BoxCast(new Aabb(origin, region.Size * 0.1f), Vector3.Back * 12, 8, false);
        using var boxHits = box["hits"].AsGodotArray();
        context.Check($"tree ray and box casts expose the enlarged proxy payload ({rayHits.Count} ray, {boxHits.Count} box)",
            rayHits.Count == 1 && AnyEntry(rayHits, entry => entry["user_data"].AsInt64() == 22) &&
            boxHits.Count == 1 && AnyEntry(boxHits, entry => entry["user_data"].AsInt64() == 22));

        DirectoryInfo directory = Directory.CreateTempSubdirectory("egp-b3-tree-");
        string path = Path.Combine(directory.FullName, "tree.bin");
        try
        {
            using var loaded = new Box3DDynamicTree();
            context.Require(tree.Save(path) && loaded.Load(path), "tree persists and loads into a separate instance");
            try
            {
                using var query = loaded.Query(expanded, 8, false);
                using var hits = query["hits"].AsGodotArray();
                context.Check("reloaded tree preserves category, bounds and proxy payload",
                    loaded.Validate() && loaded.GetProxyCount() == 1 && loaded.GetRootBounds().Encloses(expanded) &&
                    hits.Count == 1 && AnyEntry(hits, entry => entry["user_data"].AsInt64() == 22));
                CheckMalformedTree(context, loaded, proxy, path);
            }
            finally
            {
                loaded.Destroy();
            }
        }
        finally
        {
            File.Delete(path);
            directory.Delete();
        }
    }

    private static void CheckReplayOperations(EgpTestContext context, Box3DNative native, Box3DReplayPlayer replay,
        long recording, byte[] bytes)
    {
        context.Check("native replay validation accepts the recording and rejects empty data",
            native.RecordingGetSize(recording) == bytes.Length && native.ValidateReplay(bytes) && !native.ValidateReplay([]));
        replay.SetWorkerCount(1);
        replay.SetKeyframePolicy(256 * 1024, 2);
        context.Check("replay exposes its active recorded world, body and keyframe settings",
            replay.IsValid && native.WorldIsValid(replay.GetWorldId()) && native.BodyIsValid(replay.GetBodyId(0)) &&
            replay.GetKeyframeBudget() == 256 * 1024 && replay.GetKeyframeMinInterval() == 2 && replay.GetKeyframeInterval() >= 2);
        replay.SubStepFrame();
        context.Check("substep advances a frame without a queued body creation",
            !replay.IsAtPreStep() && replay.GetFrame() == 1 && !replay.HasDiverged());
        replay.Restart();
        context.Check("first replay frame exposes the recorded ray and hit",
            replay.StepFrame() && replay.GetFrameQueryCount() > 0);
        using var query = replay.GetFrameQuery(0);
        using var hit = replay.GetFrameQueryHit(0, 0);
        context.Check("recorded ray preserves origin, translation and fractional hit",
            query["valid"].AsBool() && query["hit_count"].AsInt32() > 0 &&
            query["origin"].AsVector3() == new Vector3(0, 5, 0) &&
            query["translation"].AsVector3() == new Vector3(0, -6, 0) &&
            hit["shape_id"].AsInt64() != 0 && hit["fraction"].AsSingle() is > 0f and < 1f);
        replay.SeekFrame(90);
        context.Check("replay can seek forward and back without divergence", replay.GetFrame() == 90 && !replay.HasDiverged());
        replay.SeekFrame(12);
        context.Check("backward replay seek restores an earlier frame", replay.GetFrame() == 12 && !replay.HasDiverged());

        DirectoryInfo directory = Directory.CreateTempSubdirectory("egp-b3-replay-");
        string path = Path.Combine(directory.FullName, "replay.bin");
        long restored = 0;
        try
        {
            context.Require(native.SaveRecordingToFile(recording, path), "replay recording saves to a fresh file");
            restored = native.LoadRecordingFromFile(path);
            context.Check("reloaded replay file materializes the original recording bytes",
                restored != 0 && native.RecordingGetData(restored).SequenceEqual(bytes));
            CheckMalformedReplay(context, native, bytes, path);
        }
        finally
        {
            if (restored != 0) native.DestroyRecording(restored);
            File.Delete(path);
            directory.Delete();
        }
    }

    private static bool AnyEntry(Array entries, Func<Dictionary, bool> matches)
    {
        foreach (Variant value in entries)
        {
            using var entry = value.AsGodotDictionary();
            if (matches(entry))
                return true;
        }
        return false;
    }

    private static bool Near(float actual, float expected) => Mathf.Abs(actual - expected) < 0.001f;
}
