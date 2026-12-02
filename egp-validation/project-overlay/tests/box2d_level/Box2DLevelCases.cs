#nullable enable
using Godot;
using Gde;
using Gde.BoxLN;
using System;
using Dictionary = Godot.Collections.Dictionary;
using Array = Godot.Collections.Array;
using BodyType = Gde.Box2DNative.BodyType;
using ShapeType = Gde.Box2DNative.ShapeType;

internal sealed partial class Box2DLevelCases(Action<string, bool> check)
{
    internal const float Step = 1f / 60;
    // The live GDE configures Box2D defaults for Godot's pixel-sized bodies.
    internal const float ArenaUnit = 100;
    private readonly Action<string, bool> _check = check;

    internal ulong Run(int seed)
    {
        using var api = new Box2DNative();
        _check("native Box2D reports version 3", Int(api.GetVersion(), "major") == 3);
        WithWorld(api, "world", world => WorldLifecycle(api, world));
        WithWorld(api, "shape/query", world => ShapesAndQueries(api, world));
        WithWorld(api, "events", world => Events(api, world));
        WithWorld(api, "joints", world => Joints(api, world));
        WithWorld(api, "failure boundaries", world => FailureBoundaries(api, world));
        WithWorld(api, "mover", world => Mover(api, world));
        WithWorld(api, "joint motors", world => JointMotors(api, world));
        DynamicTree();
        ServerShapeIdReuse(api);
        ServerRollback(api);
        ServerQueries();
        BoxLNEcsSimulationChecks.Run2D((label, passed) => _check("ECS/BoxLN: " + label, passed));
        ulong trace = 0;
        WithWorld(api, "stress", world => trace = Stress(api, world, seed));
        return trace;
    }

    private void WithWorld(Box2DNative api, string name, Action<long> run)
    {
        long world = api.WorldCreate();
        _check($"{name}: creates a valid native world", api.WorldIsValid(world));
        if (!api.WorldIsValid(world)) return;
        try { run(world); }
        finally { api.WorldDestroy(world); }
        _check($"{name}: destroy invalidates the world handle", !api.WorldIsValid(world));
    }

    private static int Int(Dictionary value, string key) => value[key].AsInt32();
    private static float Number(Dictionary value, string key) => value[key].AsSingle();
    private static Array Hits(Dictionary value) => value["hits"].AsGodotArray();
    private static bool Near(float a, float b, float tolerance = 0.001f) => MathF.Abs(a - b) <= tolerance;

    private static long Body(Box2DNative api, long world, Vector2 position, BodyType type)
    {
        Dictionary def = api.DefaultBodyDef();
        def["position"] = position;
        def["type"] = (int)type;
        return api.BodyCreate(world, def);
    }

    private static Dictionary Circle(float radius) => new() { ["center"] = Vector2.Zero, ["radius"] = radius };

    internal static (long Body, long Shape) PolygonBody(Box2DNative api, long world, Vector2 position,
        Vector2 halfSize, bool dynamicBody, Dictionary? shapeDef = null)
    {
        long body = Body(api, world, position, dynamicBody ? BodyType.Dynamic : BodyType.Static);
        return (body, api.ShapeCreatePolygon(body, shapeDef ?? api.DefaultShapeDef(), api.MakeBox(halfSize.X, halfSize.Y)));
    }

    internal static (long Body, long Shape) CircleBody(Box2DNative api, long world, Vector2 position,
        float radius, Dictionary? shapeDef = null)
    {
        long body = Body(api, world, position, BodyType.Dynamic);
        return (body, api.ShapeCreateCircle(body, shapeDef ?? api.DefaultShapeDef(), Circle(radius)));
    }

    private void WorldLifecycle(Box2DNative api, long world)
    {
        api.WorldSetGravity(world, new Vector2(0, 9));
        api.WorldSetUserData(world, 267);
        api.WorldEnableSleeping(world, false);
        api.WorldEnableContinuous(world, false);
        api.WorldEnableWarmStarting(world, false);
        api.WorldSetMaxLinearSpeed(world, 85);
        api.WorldSetRestitutionThreshold(world, 3);
        api.WorldSetHitEventThreshold(world, 2);
        api.WorldSetContactRecycleDistance(world, 0.05f);
        _check("world: gravity and user-data round trip", api.WorldGetGravity(world) == new Vector2(0, 9) &&
            api.WorldGetUserData(world) == 267);
        _check("world: sleeping, CCD and warm-starting toggles round trip", !api.WorldIsSleepingEnabled(world) &&
            !api.WorldIsContinuousEnabled(world) && !api.WorldIsWarmStartingEnabled(world));
        _check("world: speed, restitution, event and recycle thresholds round trip",
            Near(api.WorldGetMaxLinearSpeed(world), 85) && Near(api.WorldGetRestitutionThreshold(world), 3) &&
            Near(api.WorldGetHitEventThreshold(world), 2) && Near(api.WorldGetContactRecycleDistance(world), 0.05f));

        (long body, long shape) = CircleBody(api, world, Vector2.Zero, 1);
        api.BodySetName(body, "box-level");
        api.BodySetUserData(body, 42);
        api.BodySetGravityScale(body, 2);
        api.BodySetLinearDamping(body, 0.2f);
        api.BodySetAngularDamping(body, 0.3f);
        api.BodySetTransform(body, new Vector2(2, 0), 0.25f);
        api.BodySetLinearVelocity(body, new Vector2(3, 0));
        api.BodySetAngularVelocity(body, 1.5f);
        _check("body: creates a dynamic body with a valid ID", api.BodyIsValid(body) && api.BodyGetType(body) == BodyType.Dynamic);
        _check("body: name round trips", api.BodyGetName(body) == "box-level");
        _check("body: user data round trips", api.BodyGetUserData(body) == 42);
        _check("shape: associated world is the creating world", api.ShapeGetWorld(shape) == world);
        _check("body: position and approximate angle round trip",
            api.BodyGetPosition(body).IsEqualApprox(new Vector2(2, 0)) && Near(api.BodyGetRotation(body), 0.25f, 0.006f));
        _check("body: local and world point transforms are inverses",
            api.BodyGetLocalPoint(body, api.BodyGetWorldPoint(body, Vector2.One)).DistanceTo(Vector2.One) < 0.002f);
        _check("body: explicit linear and angular velocities round trip",
            api.BodyGetLinearVelocity(body).IsEqualApprox(new Vector2(3, 0)) && Near(api.BodyGetAngularVelocity(body), 1.5f));
        _check("body: damping, gravity scale, mass and inertia are observable",
            Near(api.BodyGetLinearDamping(body), 0.2f) && Near(api.BodyGetAngularDamping(body), 0.3f) &&
            Near(api.BodyGetGravityScale(body), 2) && api.BodyGetMass(body) > 0 && api.BodyGetRotationalInertia(body) > 0);
        api.BodyDisable(body);
        _check("body: disabling removes it from simulation", !api.BodyIsEnabled(body));
        api.BodyEnable(body);
        api.BodySetLinearVelocity(body, Vector2.Zero);
        api.BodySetAngularVelocity(body, 0);
        float x = api.BodyGetPosition(body).X;
        api.BodyApplyLinearImpulseToCenter(body, new Vector2(5, 0));
        api.BodyApplyAngularImpulse(body, 1);
        _check("body: impulses change linear and angular velocities",
            api.BodyGetLinearVelocity(body).X > 0 && api.BodyGetAngularVelocity(body) > 0);
        api.WorldStep(world, Step);
        _check("body: a re-enabled moving body steps and emits a move record", api.BodyIsEnabled(body) &&
            api.BodyGetPosition(body).X > x && api.WorldGetBodyEvents(world).Count != 0);
        _check("world: bounds, profile, counters and debug draw report simulated content",
            api.WorldGetBounds(world).HasArea() && api.WorldGetProfile(world).Count != 0 &&
            Int(api.WorldGetCounters(world), "body_count") == 1 && api.WorldDraw(world).Count != 0);
        api.ShapeDestroy(shape);
        api.BodyDestroy(body);
        _check("body: destruction invalidates body and shape IDs", !api.BodyIsValid(body) &&
            !api.ShapeIsValid(shape) && Int(api.WorldGetCounters(world), "body_count") == 0);
    }

    private void ShapesAndQueries(Box2DNative api, long world)
    {
        api.WorldSetGravity(world, Vector2.Zero);
        Dictionary circle = Circle(1);
        Dictionary capsule = new() { ["center1"] = new Vector2(-1, 0), ["center2"] = new Vector2(1, 0), ["radius"] = 0.5f };
        Dictionary segment = new() { ["point1"] = new Vector2(-2, 0), ["point2"] = new Vector2(2, 0) };
        Dictionary hull = api.ComputeHull(new[] { new Vector2(-1, -1), new Vector2(1, -1), new Vector2(1, 1), new Vector2(-1, 1), Vector2.Zero });
        Dictionary polygon = api.MakePolygon(hull);
        _check("geometry: valid convex hull and point containment",
            api.ValidateHull(hull) && api.PointInCircle(circle, Vector2.Zero) &&
            !api.PointInCircle(circle, new Vector2(2, 0)) && api.PointInCapsule(capsule, Vector2.Zero) &&
            api.PointInPolygon(polygon, Vector2.Zero));
        _check("geometry: circle, capsule and polygon mass plus translated bounds",
            Near(Number(api.ComputeCircleMass(circle, 1), "mass"), Mathf.Pi) &&
            Number(api.ComputeCapsuleMass(capsule, 1), "mass") > 0 &&
            Near(Number(api.ComputePolygonMass(polygon, 1), "mass"), 4) &&
            api.ComputeCircleBounds(circle, new Transform2D(0, new Vector2(9, 0))).HasPoint(new Vector2(9, 0)));
        Vector2 origin = new(-5, 0), sweep = new(10, 0);
        _check("geometry: circle, capsule, segment and polygon ray casts hit",
            api.CastRayCircle(circle, origin, sweep)["hit"].AsBool() &&
            api.CastRayCapsule(capsule, origin, sweep)["hit"].AsBool() &&
            api.CastRaySegment(segment, new Vector2(0, -3), new Vector2(0, 6))["hit"].AsBool() &&
            api.CastRayPolygon(polygon, origin, sweep)["hit"].AsBool());
        Dictionary proxy = api.MakeProxy(new[] { Vector2.Zero }, 0.25f);
        _check("geometry: shape cast and pair distance return physical results",
            api.CastShapeCircle(circle, api.MakeProxy(new[] { origin }, 0.25f), sweep)["hit"].AsBool() &&
            Near(Number(api.ComputeShapeDistance(proxy, proxy, new Transform2D(0, new Vector2(3, 0))), "distance"), 2.5f) &&
            Int(api.CollideCircles(circle, circle, new Transform2D(0, Vector2.Right)), "point_count") > 0);

        (long body, long shape) = CircleBody(api, world, Vector2.Zero, 1);
        api.ShapeSetDensity(shape, 2);
        api.ShapeSetFriction(shape, 0.37f);
        api.ShapeSetRestitution(shape, 0.42f);
        api.ShapeSetUserData(shape, 65);
        api.ShapeSetUserMaterial(shape, 9);
        Dictionary shapeFilter = api.DefaultFilter();
        shapeFilter["category_bits"] = 2;
        api.ShapeSetFilter(shape, shapeFilter);
        _check("shape: type, owner, filter and material round trip", api.ShapeGetType(shape) == ShapeType.Circle &&
            api.ShapeGetBody(shape) == body && api.ShapeGetFilter(shape)["category_bits"].AsInt64() == 2 &&
            api.ShapeGetUserMaterial(shape) == 9 && api.ShapeGetUserData(shape) == 65 &&
            Near(api.ShapeGetDensity(shape), 2) && Near(api.ShapeGetFriction(shape), 0.37f) &&
            Near(api.ShapeGetRestitution(shape), 0.42f));
        api.ShapeSetCircle(shape, Circle(0.8f));
        _check("shape: editing the circle updates ray, point and bounds queries",
            Near(Number(api.ShapeGetCircle(shape), "radius"), 0.8f) && api.ShapeTestPoint(shape, Vector2.Zero) &&
            api.ShapeCastRay(shape, origin, sweep)["hit"].AsBool() && api.ShapeGetBounds(shape).HasArea());

        long tube = api.ShapeCreateCapsule(Body(api, world, new Vector2(0, 4), BodyType.Static), api.DefaultShapeDef(), capsule);
        long line = api.ShapeCreateSegment(Body(api, world, new Vector2(0, 7), BodyType.Static), api.DefaultShapeDef(), segment);
        Dictionary chainDef = api.DefaultChainDef();
        chainDef["points"] = new[] { new Vector2(-2, 0), new Vector2(2, 0), new Vector2(2, 2), new Vector2(-2, 2) };
        chainDef["is_loop"] = true;
        long chain = api.ChainCreate(Body(api, world, new Vector2(0, 12), BodyType.Static), chainDef);
        _check("shape: capsule, segment and loop chain retain shape and parent identities", api.ShapeIsValid(tube) &&
            api.ShapeGetType(tube) == ShapeType.Capsule && api.ShapeGetType(line) == ShapeType.Segment &&
            api.ChainIsValid(chain) && api.ChainGetSegmentCount(chain) == 4 &&
            System.Array.TrueForAll(api.ChainGetSegments(chain), id => api.ShapeGetParentChain(id) == chain));
        api.ChainDestroy(chain);
        _check("shape: destroying a chain invalidates it", !api.ChainIsValid(chain));
        api.WorldRebuildStaticTree(world);
        Dictionary filter = api.DefaultQueryFilter();
        filter["mask_bits"] = 2;
        _check("world queries: ray, AABB, shape overlap and sweep find the circle",
            api.WorldCastRayClosest(world, origin, sweep, filter)["hit"].AsBool() &&
            Hits(api.WorldCastRay(world, origin, sweep, filter)).Count == 1 &&
            api.WorldOverlapAabb(world, Vector2.Zero, new Rect2(-1, -1, 2, 2), filter)["shape_ids"].AsInt64Array() is [var aabbId] && aabbId == shape &&
            api.WorldOverlapShape(world, Vector2.Zero, proxy, filter)["shape_ids"].AsInt64Array() is [var overlapId] && overlapId == shape &&
            Hits(api.WorldCastShape(world, origin, proxy, sweep, filter)).Count == 1);
        filter["mask_bits"] = 4;
        _check("world queries: mask excludes otherwise intersecting shapes",
            !api.WorldCastRayClosest(world, origin, sweep, filter)["hit"].AsBool() &&
            api.WorldOverlapShape(world, Vector2.Zero, proxy, filter)["shape_ids"].AsInt64Array().Length == 0);
    }

    private void Events(Box2DNative api, long world)
    {
        api.WorldSetGravity(world, new Vector2(0, 10) * ArenaUnit);
        api.WorldSetHitEventThreshold(world, ArenaUnit);
        Dictionary contact = api.DefaultShapeDef();
        contact["enable_contact_events"] = true;
        contact["enable_hit_events"] = true;
        contact["enable_sensor_events"] = true;
        (long _, long floor) = PolygonBody(api, world, new Vector2(0, 6) * ArenaUnit,
            new Vector2(4, 0.5f) * ArenaUnit, false, contact);
        Dictionary sensor = api.DefaultShapeDef();
        sensor["is_sensor"] = true;
        sensor["enable_sensor_events"] = true;
        (long _, long trigger) = PolygonBody(api, world, new Vector2(10, 2) * ArenaUnit,
            new Vector2(1, 0.8f) * ArenaUnit, false, sensor);
        (long visitorBody, long visitor) = CircleBody(api, world, new Vector2(7, 2) * ArenaUnit, 0.4f * ArenaUnit, contact);
        api.BodySetGravityScale(visitorBody, 0);
        api.BodySetLinearVelocity(visitorBody, new Vector2(3, 0) * ArenaUnit);
        (long body, long ball) = CircleBody(api, world, Vector2.Zero, 0.5f * ArenaUnit, contact);
        _check("events: contact, hit and sensor flags round trip",
            api.ShapeIsSensor(trigger) && api.ShapeAreSensorEventsEnabled(visitor) &&
            api.ShapeAreContactEventsEnabled(ball) && api.ShapeAreHitEventsEnabled(ball));
        int sensorBegin = 0, sensorEnd = 0, contactBegin = 0, hits = 0;
        for (int i = 0; i < 180; i++)
        {
            api.WorldStep(world, Step);
            Dictionary sensors = api.WorldGetSensorEvents(world);
            Dictionary contacts = api.WorldGetContactEvents(world);
            sensorBegin += PairEvents(sensors, "begin_events", "sensor_shape_id", "visitor_shape_id", trigger, visitor);
            sensorEnd += PairEvents(sensors, "end_events", "sensor_shape_id", "visitor_shape_id", trigger, visitor);
            contactBegin += PairEvents(contacts, "begin_events", "shape_id_a", "shape_id_b", floor, ball);
            hits += PairEvents(contacts, "hit_events", "shape_id_a", "shape_id_b", floor, ball);
        }
        _check("events: sensor is non-solid and emits one entry and one exit for the visitor",
            api.BodyGetPosition(visitorBody).X > 14 * ArenaUnit && sensorBegin == 1 && sensorEnd == 1);
        GD.Print($"[box2d-level] sensor begin/end={sensorBegin}/{sensorEnd}, visitor X={api.BodyGetPosition(visitorBody).X:F3}, " +
            $"contact begin/hit={contactBegin}/{hits}, landed Y={api.BodyGetPosition(body).Y:F3}, contacts={api.ShapeGetContactData(ball).Count}");
        if (contactBegin == 0)
            GD.Print($"[box2d-level] gravity={api.WorldGetGravity(world)}, falling velocity={api.BodyGetLinearVelocity(body)}, " +
                $"visitor velocity={api.BodyGetLinearVelocity(visitorBody)}, awake={api.WorldGetAwakeBodyCount(world)}");
        _check("events: fall lands on the floor and generates begin/hit records",
            contactBegin == 1 && hits >= 1 && Near(api.BodyGetPosition(body).Y, 5 * ArenaUnit, 0.08f * ArenaUnit) &&
            api.ShapeGetContactData(ball).Count > 0 && api.ShapeGetSensorData(trigger).Length == 0);
        // The ball has settled and may be asleep. Wake it before moving away from the floor.
        api.BodySetAwake(body, true);
        api.BodySetLinearVelocity(body, Vector2.Up * (4 * ArenaUnit));
        int ends = 0;
        for (int i = 0; i < 10; i++)
        {
            api.WorldStep(world, Step);
            ends += PairEvents(api.WorldGetContactEvents(world), "end_events", "shape_id_a", "shape_id_b", floor, ball);
        }
        _check("events: separation emits an end-contact for the original shapes",
            ends == 1 && api.BodyGetPosition(body).Y < 4.9f * ArenaUnit && api.ShapeGetContactData(ball).Count == 0);
    }

    private static int PairEvents(Dictionary events, string type, string firstKey, string secondKey, long a, long b)
    {
        int count = 0;
        foreach (Variant entry in events[type].AsGodotArray())
        {
            Dictionary hit = entry.AsGodotDictionary();
            long first = hit[firstKey].AsInt64(), second = hit[secondKey].AsInt64();
            if ((first == a && second == b) || (first == b && second == a)) count++;
        }
        return count;
    }
}
