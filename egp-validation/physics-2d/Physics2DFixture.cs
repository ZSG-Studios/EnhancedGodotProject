using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Godot;
using Godot.Collections;

// Scene parity fixtures for the built-in Jolt Physics 2D server (PLAN-B 9.2, P1 to P11).
// Every case builds its own nodes or server objects, runs on real physics frames and frees what it made.
// One line per check: "PHYS2D_CHECK <case> <label> pass|FAIL [detail]". The last lines are the
// T-DET state hash and "EGP_PHYSICS_2D passed=<n> failed=<n> cases=<n>".
public partial class Physics2DFixture : Node
{
    private const float Step = 1.0f / 60.0f;
    private const float Gravity = 980.0f;

    // The run expects exactly these two ERROR lines (P10 nested space_step, P8 damaged snapshot).
    public const string NestedStepError = "space_step cannot run inside a step or a physics callback.";
    public const string DamagedSnapshotError = "Damaged Jolt Physics 2D snapshot: its checksum does not match.";

    private int passed, failed, cases;
    private string current = "setup";
    private GodotObject jolt = null!;

    private void Check(string label, bool ok, object? detail = null)
    {
        if (ok) passed++; else failed++;
        GD.Print($"PHYS2D_CHECK {current} {label} {(ok ? "pass" : "FAIL")}{(ok || detail is null ? "" : " " + detail)}");
    }

    private static bool Near(float a, float b, float tolerance) => Mathf.Abs(a - b) <= tolerance;
    private static bool Near(Vector2 a, Vector2 b, float tolerance) => a.DistanceTo(b) <= tolerance;

    private SignalAwaiter Frame() => ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

    private async Task Frames(int count)
    {
        for (int i = 0; i < count; i++) await Frame();
    }

    public override async void _Ready()
    {
        Check("jolt-server-singleton", Engine.HasSingleton("JoltPhysicsServer2D"));
        if (!Engine.HasSingleton("JoltPhysicsServer2D"))
        {
            Finish();
            return;
        }
        jolt = Engine.GetSingleton("JoltPhysicsServer2D");
        Check("jolt-server-class", jolt.GetClass() == "JoltPhysicsServer2D", jolt.GetClass());

        var all = new (string Name, Func<Node2D, Task> Run)[]
        {
            ("P1-character", CharacterCase),
            ("P2-tilemap-one-way", TileMapOneWayCase),
            ("P3-rigid-body", RigidBodyCase),
            ("P4-area", AreaCase),
            ("P5-ray-and-shape-cast", CastCase),
            ("P6-joints", JointCase),
            ("P7-layer-filtering", LayerFilterCase),
            ("P8-rollback", RollbackCase),
            ("P9-shared-shape", SharedShapeCase),
            ("P10-free-and-one-way", FreeAndOneWayCase),
            ("P11-shape-order", ShapeOrderCase),
            ("T-DET", DeterminismCase),
        };
        foreach (var (name, run) in all)
        {
            current = name;
            cases++;
            var world = new Node2D { Name = name };
            AddChild(world);
            try
            {
                await Frame();
                await run(world);
            }
            catch (Exception error)
            {
                Check("unexpected-managed-exception", false, error.GetType().Name + ": " + error.Message);
            }
            world.QueueFree();
            await Frames(2);
        }
        current = "end";
        Finish();
    }

    private void Finish()
    {
        GD.Print($"EGP_PHYSICS_2D passed={passed} failed={failed} cases={cases}");
        GetTree().Quit(failed == 0 ? 0 : 1);
    }

    // ---- Node helpers ----

    private static StaticBody2D AddStatic(Node parent, Vector2 position, Shape2D shape, float rotation = 0.0f, bool oneWay = false)
    {
        var body = new StaticBody2D { Position = position, Rotation = rotation };
        body.AddChild(new CollisionShape2D { Shape = shape, OneWayCollision = oneWay });
        parent.AddChild(body);
        return body;
    }

    private static T AddBody<T>(Node parent, T body, Vector2 position, Shape2D shape) where T : PhysicsBody2D
    {
        body.Position = position;
        body.AddChild(new CollisionShape2D { Shape = shape });
        parent.AddChild(body);
        return body;
    }

    private static RectangleShape2D Rect(float width, float height) => new() { Size = new Vector2(width, height) };
    private static CircleShape2D Circle(float radius) => new() { Radius = radius };

    private static CharacterBody2D AddCharacter(Node parent, Vector2 position)
    {
        var character = AddBody(parent, new CharacterBody2D(), position, Rect(20, 40));
        character.FloorMaxAngle = Mathf.DegToRad(50.0f);
        return character;
    }

    // One move_and_slide with gravity, as a platformer's _PhysicsProcess does it.
    private static void Move(CharacterBody2D character, float x)
    {
        Vector2 velocity = character.Velocity;
        velocity.X = x;
        velocity.Y = character.IsOnFloor() ? 0.0f : velocity.Y + Gravity * Step;
        character.Velocity = velocity;
        character.MoveAndSlide();
    }

    // ---- P1 CharacterBody2D platformer ----

    private async Task CharacterCase(Node2D world)
    {
        AddStatic(world, new Vector2(0, 510), Rect(3000, 20));

        // Flat floor.
        var character = AddCharacter(world, new Vector2(-1200, 440));
        await Frame();
        for (int i = 0; i < 60; i++) { Move(character, 0); await Frame(); }
        Check("flat-floor-on-floor", character.IsOnFloor());
        Check("flat-floor-normal", Near(character.GetFloorNormal(), Vector2.Up, 0.01f), character.GetFloorNormal());
        Check("flat-floor-rest-height", Near(character.Position.Y, 480, 2.0f), character.Position);

        // Wall.
        AddStatic(world, new Vector2(-990, 400), Rect(20, 200));
        for (int i = 0; i < 90; i++) { Move(character, 200); await Frame(); }
        Check("wall-on-wall", character.IsOnWall());
        Check("wall-stops-at-face", Near(character.Position.X, -1010, 2.0f), character.Position);
        Check("wall-still-on-floor", character.IsOnFloor());

        // Ceiling.
        AddStatic(world, new Vector2(-700, 410), Rect(200, 20));
        character.Position = new Vector2(-700, 480);
        character.Velocity = Vector2.Zero;
        for (int i = 0; i < 5; i++) { Move(character, 0); await Frame(); }
        character.Velocity = new Vector2(0, -400);
        bool hitCeiling = false;
        for (int i = 0; i < 20 && !hitCeiling; i++)
        {
            character.Velocity += new Vector2(0, Gravity * Step);
            character.MoveAndSlide();
            hitCeiling = character.IsOnCeiling();
            await Frame();
        }
        Check("ceiling-on-ceiling", hitCeiling);
        Check("ceiling-head-below-ceiling", character.Position.Y >= 440 - 2.0f, character.Position);

        // A 45-degree slope: its surface runs from (-200, 300) down to (0, 500).
        var slope = new ConvexPolygonShape2D { Points = new[] { new Vector2(-200, 300), new Vector2(0, 500), new Vector2(-200, 500) } };
        AddStatic(world, Vector2.Zero, slope);
        character.Position = new Vector2(-100, 340);
        character.Velocity = Vector2.Zero;
        character.FloorStopOnSlope = true;
        character.FloorConstantSpeed = true;
        character.FloorSnapLength = 12;
        for (int i = 0; i < 60; i++) { Move(character, 0); await Frame(); }
        Check("slope-on-floor", character.IsOnFloor());
        Check("slope-normal", Near(character.GetFloorNormal(), new Vector2(1, -1).Normalized(), 0.02f), character.GetFloorNormal());
        Vector2 rest = character.Position;
        for (int i = 0; i < 60; i++) { Move(character, 0); await Frame(); }
        Check("slope-stop-on-slope", Near(character.Position, rest, 1.0f), character.Position - rest);
        Vector2 before = character.Position;
        for (int i = 0; i < 10; i++) { Move(character, 100); await Frame(); }
        float travelled = character.Position.DistanceTo(before);
        Check("slope-constant-speed", Near(travelled, 100 * 10 * Step, 2.5f), travelled);

        // Floor snap down an 8-pixel step.
        AddStatic(world, new Vector2(400, 400), Rect(200, 20));
        AddStatic(world, new Vector2(600, 408), Rect(200, 20));
        character.Position = new Vector2(360, 370);
        character.Velocity = Vector2.Zero;
        character.FloorSnapLength = 16;
        for (int i = 0; i < 20; i++) { Move(character, 0); await Frame(); }
        int framesOffFloor = 0;
        for (int i = 0; i < 80; i++)
        {
            Move(character, 150);
            if (!character.IsOnFloor()) framesOffFloor++;
            await Frame();
        }
        Check("snap-down-step-stays-on-floor", framesOffFloor == 0 && character.Position.X > 520, $"off={framesOffFloor} x={character.Position.X}");

        // A moving platform (AnimatableBody2D with sync_to_physics).
        var platform = AddBody(world, new AnimatableBody2D { SyncToPhysics = true }, new Vector2(1200, 300), Rect(200, 20));
        character.Position = new Vector2(1200, 260);
        character.Velocity = Vector2.Zero;
        for (int i = 0; i < 30; i++) { Move(character, 0); await Frame(); }
        float startX = character.Position.X;
        float platformStart = platform.Position.X;
        Vector2 platformVelocity = Vector2.Zero;
        for (int i = 0; i < 40; i++)
        {
            platform.Position += new Vector2(60 * Step, 0);
            Move(character, 0);
            platformVelocity = character.GetPlatformVelocity();
            await Frame();
        }
        Check("platform-on-floor", character.IsOnFloor());
        Check("platform-velocity", Near(platformVelocity.X, 60, 6.0f) && Mathf.Abs(platformVelocity.Y) < 6.0f, platformVelocity);
        float carried = character.Position.X - startX, moved = platform.Position.X - platformStart;
        Check("platform-carries-character", Near(carried, moved, 4.0f), $"carried={carried} moved={moved}");
    }

    // ---- P2 TileMapLayer with one-way tiles ----

    private async Task TileMapOneWayCase(Node2D world)
    {
        var image = Image.CreateEmpty(32, 32, false, Image.Format.Rgba8);
        var source = new TileSetAtlasSource { Texture = ImageTexture.CreateFromImage(image), TextureRegionSize = new Vector2I(32, 32) };
        source.CreateTile(Vector2I.Zero);
        var tiles = new TileSet { TileSize = new Vector2I(32, 32) };
        tiles.AddPhysicsLayer();
        tiles.SetPhysicsLayerCollisionLayer(0, 1);
        tiles.SetPhysicsLayerCollisionMask(0, 0);
        int sourceId = tiles.AddSource(source);
        TileData data = source.GetTileData(Vector2I.Zero, 0);
        data.AddCollisionPolygon(0);
        data.SetCollisionPolygonPoints(0, 0, new[] { new Vector2(-16, -16), new Vector2(16, -16), new Vector2(16, 16), new Vector2(-16, 16) });
        data.SetCollisionPolygonOneWay(0, 0, true);

        var layer = new TileMapLayer { TileSet = tiles };
        world.AddChild(layer);
        for (int x = -3; x <= 3; x++) layer.SetCell(new Vector2I(x, 10), sourceId, Vector2I.Zero);

        var floor = AddStatic(world, new Vector2(0, 510), Rect(1000, 20));
        floor.CollisionLayer = 2;
        var character = AddCharacter(world, new Vector2(16, 470));
        character.CollisionMask = 1 | 2;
        await Frames(3);

        for (int i = 0; i < 10; i++) { Move(character, 0); await Frame(); }
        Check("starts-below-on-floor", character.IsOnFloor() && Near(character.Position.Y, 480, 2.0f), character.Position);

        // Jump up through the tiles (their top is y=320) and land on top of them.
        character.Velocity = new Vector2(0, -650);
        character.MoveAndSlide();
        await Frame();
        for (int i = 0; i < 120; i++) { Move(character, 0); await Frame(); }
        Check("jumps-through-and-stands-on-top", character.IsOnFloor() && Near(character.Position.Y, 300, 2.0f), character.Position);

        // Drop through by leaving the tiles' layer out of the mask, then take it back.
        character.CollisionMask = 2;
        for (int i = 0; i < 30; i++) { Move(character, 0); await Frame(); }
        character.CollisionMask = 1 | 2;
        for (int i = 0; i < 60; i++) { Move(character, 0); await Frame(); }
        Check("drops-through-to-floor", character.IsOnFloor() && Near(character.Position.Y, 480, 2.0f), character.Position);
    }

    // ---- P3 RigidBody2D ----

    private async Task RigidBodyCase(Node2D world)
    {
        var floor = AddStatic(world, new Vector2(0, 510), Rect(2000, 20));

        var ball = AddBody(world, new CountingBody { ContactMonitor = true, MaxContactsReported = 4, CanSleep = false }, new Vector2(0, 300), Circle(10));
        var entered = new List<Node>();
        ball.BodyEntered += body => entered.Add(body);

        var stat = AddBody(world, new RigidBody2D { Freeze = true, FreezeMode = RigidBody2D.FreezeModeEnum.Static }, new Vector2(200, 300), Rect(20, 20));
        var kinematic = AddBody(world, new RigidBody2D { Freeze = true, FreezeMode = RigidBody2D.FreezeModeEnum.Kinematic }, new Vector2(300, 300), Rect(20, 20));
        var locked = AddBody(world, new RigidBody2D { LockRotation = true, CanSleep = false }, new Vector2(400, 300), Rect(20, 20));
        var free = AddBody(world, new RigidBody2D { CanSleep = false }, new Vector2(500, 300), Rect(20, 20));
        await Frame();
        locked.ApplyImpulse(new Vector2(0, -50), new Vector2(10, 0));
        free.ApplyImpulse(new Vector2(0, -50), new Vector2(10, 0));

        await Frames(90);
        Check("body-entered-floor", entered.Count == 1 && entered[0] == floor, entered.Count);
        int contacts = ball.GetContactCount();
        Check("contact-count", contacts >= 1 && contacts <= 4, contacts);
        Check("colliding-bodies", ball.GetCollidingBodies().Contains(floor));
        Check("integrate-forces-every-frame", ball.Integrations >= 85, ball.Integrations);
        Check("ball-rests-on-floor", Near(ball.Position.Y, 490, 2.0f), ball.Position);
        Check("freeze-static-stays", stat.Position == new Vector2(200, 300), stat.Position);
        Check("freeze-kinematic-stays", kinematic.Position == new Vector2(300, 300), kinematic.Position);
        Check("lock-rotation-holds", Mathf.Abs(locked.Rotation) < 1e-3f, locked.Rotation);
        Check("unlocked-body-turned", Mathf.Abs(free.Rotation) > 0.05f || Mathf.Abs(free.AngularVelocity) > 0.05f, free.Rotation);

        ball.Freeze = true;
        ball.FreezeMode = RigidBody2D.FreezeModeEnum.Kinematic;
        await Frame();
        ball.Position = new Vector2(0, 200);
        await Frames(10);
        Check("frozen-ball-moved-by-hand", Near(ball.Position, new Vector2(0, 200), 0.01f), ball.Position);
    }

    // ---- P4 Area2D ----

    private async Task AreaCase(Node2D world)
    {
        var area = new Area2D { Position = new Vector2(0, 200), Monitorable = true };
        area.AddChild(new CollisionShape2D { Shape = Rect(100, 100) });
        world.AddChild(area);
        var events = new List<string>();
        area.BodyEntered += _ => events.Add("enter");
        area.BodyExited += _ => events.Add("exit");
        area.AreaEntered += _ => events.Add("area");

        AddBody(world, new RigidBody2D { CanSleep = false }, new Vector2(0, 0), Circle(10));
        await Frames(60);
        Check("body-entered-then-exited", events.Count >= 2 && events[0] == "enter" && events.IndexOf("exit") > 0, string.Join(",", events));

        var other = new Area2D { Position = new Vector2(400, 200) };
        other.AddChild(new CollisionShape2D { Shape = Rect(40, 40) });
        world.AddChild(other);
        await Frames(2);
        other.Position = new Vector2(20, 200);
        await Frames(3);
        Check("area-entered", events.Contains("area"), string.Join(",", events));

        // A planet: point gravity replaces the space's gravity inside the area.
        var planet = new Area2D
        {
            Position = new Vector2(2000, 0),
            GravitySpaceOverride = Area2D.SpaceOverride.Replace,
            GravityPoint = true,
            GravityPointCenter = Vector2.Zero,
            Gravity = 500,
        };
        planet.AddChild(new CollisionShape2D { Shape = Circle(400) });
        world.AddChild(planet);
        var moon = AddBody(world, new RigidBody2D { CanSleep = false }, new Vector2(2200, 0), Circle(5));
        await Frames(20);
        Vector2 v = moon.LinearVelocity;
        Check("point-gravity-pulls-to-centre", v.X < -50 && Mathf.Abs(v.Y) < 0.2f * Mathf.Abs(v.X), v);
    }

    // ---- P5 RayCast2D and ShapeCast2D on every shape type ----

    private async Task CastCase(Node2D world)
    {
        // Every shape's top is 20 pixels above its body; each shape has its own collision layer.
        var shapes = new (string Name, Shape2D Shape)[]
        {
            ("circle", Circle(20)),
            ("rectangle", Rect(40, 40)),
            ("capsule", new CapsuleShape2D { Radius = 10, Height = 40 }),
            ("convex", new ConvexPolygonShape2D { Points = new[] { new Vector2(-20, -20), new Vector2(20, -20), new Vector2(20, 20), new Vector2(-20, 20) } }),
            ("concave", new ConcavePolygonShape2D { Segments = new[] { new Vector2(-20, -20), new Vector2(20, -20), new Vector2(20, -20), new Vector2(20, 20), new Vector2(20, 20), new Vector2(-20, 20), new Vector2(-20, 20), new Vector2(-20, -20) } }),
            ("segment", new SegmentShape2D { A = new Vector2(-20, -20), B = new Vector2(20, -20) }),
            ("world-boundary", new WorldBoundaryShape2D { Normal = Vector2.Up, Distance = 20 }),
        };
        var rays = new List<(string, StaticBody2D, RayCast2D, ShapeCast2D, float)>();
        for (int i = 0; i < shapes.Length; i++)
        {
            float x = i * 200;
            var body = AddStatic(world, new Vector2(x, 0), shapes[i].Shape);
            body.CollisionLayer = 1u << i;
            var ray = new RayCast2D { Position = new Vector2(x, -200), TargetPosition = new Vector2(0, 400), CollisionMask = 1u << i };
            var cast = new ShapeCast2D { Position = new Vector2(x, -200), TargetPosition = new Vector2(0, 400), Shape = Circle(5), CollisionMask = 1u << i, MaxResults = 4 };
            world.AddChild(ray);
            world.AddChild(cast);
            rays.Add((shapes[i].Name, body, ray, cast, x));
        }
        await Frames(2);

        foreach (var (name, body, ray, cast, x) in rays)
        {
            ray.ForceRaycastUpdate();
            Check(name + "-ray-hits", ray.IsColliding() && ray.GetCollider() == body);
            Check(name + "-ray-point", Near(ray.GetCollisionPoint(), new Vector2(x, -20), 0.5f), ray.GetCollisionPoint());
            Check(name + "-ray-normal", Near(ray.GetCollisionNormal(), Vector2.Up, 0.01f), ray.GetCollisionNormal());

            cast.ForceShapecastUpdate();
            bool hit = cast.IsColliding() && cast.GetCollisionCount() >= 1 && cast.GetCollider(0) == body;
            Check(name + "-shape-cast-hits", hit, cast.GetCollisionCount());
            Check(name + "-shape-cast-fraction", Near(cast.GetClosestCollisionSafeFraction(), 175.0f / 400.0f, 0.01f), cast.GetClosestCollisionSafeFraction());
            Check(name + "-shape-cast-normal", hit && Near(cast.GetCollisionNormal(0), Vector2.Up, 0.02f), hit ? cast.GetCollisionNormal(0) : Vector2.Zero);
        }
    }

    // ---- P6 Joints ----

    private async Task JointCase(Node2D world)
    {
        // A rope of four links hanging from a pin.
        var anchor = new StaticBody2D { Position = Vector2.Zero };
        world.AddChild(anchor);
        PhysicsBody2D previous = anchor;
        var links = new List<RigidBody2D>();
        for (int i = 1; i <= 4; i++)
        {
            var link = AddBody(world, new RigidBody2D { CanSleep = false }, new Vector2(i * 20, 0), Circle(4));
            var pin = new PinJoint2D { Position = new Vector2(i * 20 - 20, 0) };
            world.AddChild(pin);
            pin.NodeA = pin.GetPathTo(previous);
            pin.NodeB = pin.GetPathTo(link);
            links.Add(link);
            previous = link;
        }

        // A ball on a vertical groove from (300, 0) to (300, 100).
        var grooveBase = new StaticBody2D { Position = new Vector2(300, 0) };
        world.AddChild(grooveBase);
        var slider = AddBody(world, new RigidBody2D { CanSleep = false }, new Vector2(300, 25), Circle(5));
        var groove = new GrooveJoint2D { Position = new Vector2(300, 0), Length = 100, InitialOffset = 25 };
        world.AddChild(groove);
        groove.NodeA = groove.GetPathTo(grooveBase);
        groove.NodeB = groove.GetPathTo(slider);

        // A weight on a damped spring. The joint's second anchor is Length below it, 50 px under the weight's origin, so the
        // weight rests where the spring's pull equals gravity: 20 * (99 - 50) = 980, at y = 49.
        var springBase = new StaticBody2D { Position = new Vector2(600, 0) };
        world.AddChild(springBase);
        var weight = AddBody(world, new RigidBody2D { CanSleep = false }, new Vector2(600, 50), Circle(5));
        var spring = new DampedSpringJoint2D { Position = new Vector2(600, 0), Length = 100, RestLength = 50, Stiffness = 20, Damping = 1 };
        world.AddChild(spring);
        spring.NodeA = spring.GetPathTo(springBase);
        spring.NodeB = spring.GetPathTo(weight);

        await Frames(180);

        Vector2 last = Vector2.Zero;
        bool linked = true;
        foreach (var link in links)
        {
            linked &= Near(link.Position.DistanceTo(last), 20, 3.0f);
            last = link.Position;
        }
        Check("rope-links-hold", linked, string.Join(" ", links.ConvertAll(l => l.Position.ToString())));
        Check("rope-stays-taut", links[3].Position.Length() > 55, links[3].Position);
        Check("groove-keeps-line", Near(slider.Position.X, 300, 2.0f), slider.Position);
        Check("groove-stops-at-end", slider.Position.Y > 90 && slider.Position.Y < 106, slider.Position);
        Check("spring-holds-weight", Near(weight.Position, new Vector2(600, 49), 2.0f), weight.Position);
    }

    // ---- P7 Collision layers are checked both ways ----

    private async Task LayerFilterCase(Node2D world)
    {
        var floor = AddStatic(world, new Vector2(0, 510), Rect(1000, 20));
        floor.CollisionLayer = 2;
        floor.CollisionMask = 4;
        // Only the floor's mask sees the other. A body is stopped by what its own mask sees, and the floor does not move,
        // so this ball falls through, as in Godot.
        var seen = AddBody(world, new RigidBody2D(), new Vector2(0, 400), Circle(10));
        seen.CollisionLayer = 4;
        seen.CollisionMask = 0;
        // Neither mask sees the other's layer: the ball falls through.
        var unseen = AddBody(world, new RigidBody2D(), new Vector2(100, 400), Circle(10));
        unseen.CollisionLayer = 8;
        unseen.CollisionMask = 0;
        // This ball's own mask sees the floor, whose mask sees nothing: it lands.
        var blindFloor = AddStatic(world, new Vector2(2000, 510), Rect(200, 20));
        blindFloor.CollisionLayer = 16;
        blindFloor.CollisionMask = 0;
        var seeing = AddBody(world, new RigidBody2D(), new Vector2(2000, 400), Circle(10));
        seeing.CollisionLayer = 32;
        seeing.CollisionMask = 16;
        await Frames(90);
        Check("floor-mask-alone-does-not-stop-a-ball", seen.Position.Y > 600, seen.Position);
        Check("own-mask-collides", Near(seeing.Position.Y, 490, 2.0f), seeing.Position);
        Check("no-mask-passes-through", unseen.Position.Y > 600, unseen.Position);
    }

    // ---- Server-level helpers (P8 to P11, T-DET) ----

    private static Rid ServerSpace(bool active, float gravity)
    {
        Rid space = PhysicsServer2D.SpaceCreate();
        PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.GravityVector, Vector2.Down);
        PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.Gravity, gravity);
        PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.LinearDamp, 0.1f);
        PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.AngularDamp, 1.0f);
        PhysicsServer2D.SpaceSetActive(space, active);
        return space;
    }

    private static Rid ServerBody(Rid space, PhysicsServer2D.BodyMode mode, Transform2D transform, Rid shape)
    {
        Rid body = PhysicsServer2D.BodyCreate();
        PhysicsServer2D.BodySetMode(body, mode);
        PhysicsServer2D.BodyAddShape(body, shape, Transform2D.Identity);
        PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, transform);
        PhysicsServer2D.BodySetSpace(body, space);
        return body;
    }

    private static Rid RectShape(Vector2 halfExtents)
    {
        Rid shape = PhysicsServer2D.RectangleShapeCreate();
        PhysicsServer2D.ShapeSetData(shape, halfExtents);
        return shape;
    }

    private static Rid CircleShape(float radius)
    {
        Rid shape = PhysicsServer2D.CircleShapeCreate();
        PhysicsServer2D.ShapeSetData(shape, radius);
        return shape;
    }

    private static Transform2D Pose(Rid body) => PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.Transform).AsTransform2D();

    private static void FreeAll(List<Rid> rids)
    {
        for (int i = rids.Count - 1; i >= 0; i--) PhysicsServer2D.FreeRid(rids[i]);
        rids.Clear();
    }

    private bool SpaceStep(Rid space, float step = Step) => jolt.Call("space_step", space, step).AsBool();
    private ulong StateHash(Rid space) => jolt.Call("space_get_state_hash", space).AsUInt64();

    // ---- P8 Rollback, user data, move events and shape casts ----

    private async Task RollbackCase(Node2D world)
    {
        var rids = new List<Rid>();
        Rid space = ServerSpace(false, Gravity);
        Rid rectangle = RectShape(new Vector2(10, 35));
        Rid ball = CircleShape(8);
        rids.AddRange(new[] { space, rectangle, ball });
        try
        {
            Rid first = ServerBody(space, PhysicsServer2D.BodyMode.Static, new Transform2D(0, new Vector2(100, 0)), rectangle);
            Rid second = ServerBody(space, PhysicsServer2D.BodyMode.Static, new Transform2D(0, new Vector2(200, 0)), rectangle);
            Rid mover = ServerBody(space, PhysicsServer2D.BodyMode.Rigid, new Transform2D(0, new Vector2(0, 250)), ball);
            rids.AddRange(new[] { first, second, mover });

            jolt.Call("body_set_user_data", mover, 703);
            PhysicsServer2D.BodySetState(mover, PhysicsServer2D.BodyState.LinearVelocity, Vector2.Right * 180);
            Check("space-step", SpaceStep(space));
            var records = jolt.Call("space_get_body_move_events", space).AsGodotArray();
            Check("user-data-survives-step", jolt.Call("body_get_user_data", mover).AsInt32() == 703);
            bool reported = false;
            for (int i = 0; i + 1 < records.Count; i += 2)
                reported |= records[i].AsInt32() == 703 && records[i + 1].AsTransform2D().IsEqualApprox(Pose(mover));
            Check("move-event-reports-tagged-body", reported && records.Count == 2 && Pose(mover).Origin.X > 0, records.Count);

            var state = PhysicsServer2D.SpaceGetDirectState(space);
            Check("direct-state-class", state.GetClass() == "JoltPhysicsDirectSpaceState2D", state.GetClass());
            using var circle = new CircleShape2D { Radius = 8 };
            using var query = new PhysicsShapeQueryParameters2D { Shape = circle, Motion = new Vector2(300, 0) };
            Dictionary closest = state.Call("cast_shape", query).AsGodotDictionary();
            var all = state.Call("cast_shape_all", query, 4).AsGodotArray();
            Check("cast-shape-closest-and-sorted", closest.TryGetValue("rid", out Variant hit) && hit.AsRid() == first && all.Count == 2 &&
                all[0].AsGodotDictionary()["rid"].AsRid() == first && all[1].AsGodotDictionary()["rid"].AsRid() == second, all.Count);
            Check("cast-shape-keys", closest.ContainsKey("point") && closest.ContainsKey("destination") && closest.ContainsKey("normal") &&
                closest.ContainsKey("shape") && closest.ContainsKey("collider_id") && closest.ContainsKey("collider"));
            query.Exclude = new Array<Rid> { first };
            Dictionary excluded = state.Call("cast_shape", query).AsGodotDictionary();
            var filtered = state.Call("cast_shape_all", query, 4).AsGodotArray();
            Check("cast-shape-exclusion", excluded.TryGetValue("rid", out hit) && hit.AsRid() == second && filtered.Count == 1 &&
                filtered[0].AsGodotDictionary()["rid"].AsRid() == second, filtered.Count);
            Check("cast-shape-zero-cap", state.Call("cast_shape_all", query, 0).AsGodotArray().Count == 0);

            // Snapshot, run, restore, run again: the same state.
            PhysicsServer2D.BodySetState(mover, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(60, -300));
            byte[] snapshot = jolt.Call("space_snapshot", space).AsByteArray();
            ulong atSnapshot = StateHash(space);
            for (int i = 0; i < 120; i++) SpaceStep(space);
            ulong afterRun = StateHash(space);
            Transform2D poseAfterRun = Pose(mover);
            jolt.Call("body_set_user_data", mover, 704);
            Check("restore-accepted", jolt.Call("space_restore", space, snapshot).AsBool());
            Check("restore-hash", StateHash(space) == atSnapshot);
            Check("restore-keeps-user-data", jolt.Call("body_get_user_data", mover).AsInt32() == 704);
            for (int i = 0; i < 120; i++) SpaceStep(space);
            Check("replay-hash", StateHash(space) == afterRun && afterRun != atSnapshot, $"{StateHash(space):x16} {afterRun:x16}");
            Check("replay-pose", Pose(mover) == poseAfterRun, Pose(mover).Origin - poseAfterRun.Origin);

            // Refusals: another topology, another space, damaged bytes.
            Rid extra = ServerBody(space, PhysicsServer2D.BodyMode.Rigid, new Transform2D(0, new Vector2(-300, 0)), ball);
            rids.Add(extra);
            ulong withExtra = StateHash(space);
            Check("restore-refuses-added-body", !jolt.Call("space_restore", space, snapshot).AsBool() && StateHash(space) == withExtra);
            Rid other = ServerSpace(false, Gravity);
            rids.Add(other);
            Check("restore-refuses-other-space", !jolt.Call("space_restore", other, snapshot).AsBool());
            byte[] damaged = (byte[])snapshot.Clone();
            damaged[damaged.Length / 2] ^= 0x5a;
            Check("restore-refuses-damaged-bytes", !jolt.Call("space_restore", space, damaged).AsBool() && StateHash(space) == withExtra);
        }
        finally
        {
            FreeAll(rids);
        }
        await Frame();
    }

    // ---- P9 One shape in two spaces, shape_disabled, freeing ----

    private async Task SharedShapeCase(Node2D world)
    {
        var rids = new List<Rid>();
        Rid spaceA = ServerSpace(true, 0), spaceB = ServerSpace(true, 0);
        Rid shape = CircleShape(10);
        rids.AddRange(new[] { spaceA, spaceB, shape });
        Rid bodyA = ServerBody(spaceA, PhysicsServer2D.BodyMode.Static, new Transform2D(0, new Vector2(0, 0)), shape);
        Rid bodyB = ServerBody(spaceB, PhysicsServer2D.BodyMode.Static, new Transform2D(0, new Vector2(0, 0)), shape);
        rids.AddRange(new[] { bodyA, bodyB });
        await Frames(2);

        int Hits(Rid space)
        {
            using var point = new PhysicsPointQueryParameters2D { Position = Vector2.Zero };
            return PhysicsServer2D.SpaceGetDirectState(space).IntersectPoint(point, 4).Count;
        }
        Check("shared-shape-in-both-spaces", Hits(spaceA) == 1 && Hits(spaceB) == 1);
        PhysicsServer2D.ShapeSetData(shape, 20.0f);
        await Frames(2);
        using (var edge = new PhysicsPointQueryParameters2D { Position = new Vector2(15, 0) })
            Check("shape-change-reaches-both", PhysicsServer2D.SpaceGetDirectState(spaceA).IntersectPoint(edge, 4).Count == 1 &&
                PhysicsServer2D.SpaceGetDirectState(spaceB).IntersectPoint(edge, 4).Count == 1);
        PhysicsServer2D.BodySetShapeDisabled(bodyA, 0, true);
        await Frames(2);
        Check("shape-disabled-in-one-body", Hits(spaceA) == 0 && Hits(spaceB) == 1);
        PhysicsServer2D.BodySetShapeDisabled(bodyA, 0, false);
        await Frames(2);
        Check("shape-enabled-again", Hits(spaceA) == 1);
        PhysicsServer2D.FreeRid(bodyB);
        rids.Remove(bodyB);
        await Frames(2);
        Check("freeing-one-body-keeps-the-other", Hits(spaceA) == 1 && Hits(spaceB) == 0);
        FreeAll(rids);
        await Frames(2);
    }

    // ---- P10 Deferred frees, rotated and scaled one-way, nested space_step ----

    private async Task FreeAndOneWayCase(Node2D world)
    {
        var rids = new List<Rid>();
        Rid space = ServerSpace(true, 0);
        Rid shape = CircleShape(5);
        rids.AddRange(new[] { space, shape });
        Rid target = ServerBody(space, PhysicsServer2D.BodyMode.Static, new Transform2D(0, Vector2.Zero), shape);
        await Frames(2);

        int Hits()
        {
            using var point = new PhysicsPointQueryParameters2D { Position = Vector2.Zero };
            return PhysicsServer2D.SpaceGetDirectState(space).IntersectPoint(point, 4).Count;
        }
        Check("before-thread-free", Hits() == 1);
        var thread = new System.Threading.Thread(() => jolt.Call("free_rid", target));
        thread.Start();
        thread.Join();
        await Frames(2);
        Check("thread-free-done-at-flush", Hits() == 0);

        // A body that frees itself from its own state callback.
        Rid self = ServerBody(space, PhysicsServer2D.BodyMode.Rigid, new Transform2D(0, Vector2.Zero), shape);
        PhysicsServer2D.BodySetState(self, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(1, 0));
        int calls = 0;
        PhysicsServer2D.BodySetStateSyncCallback(self, Callable.From((PhysicsDirectBodyState2D _) => { calls++; jolt.Call("free_rid", self); }));
        await Frames(3);
        Check("callback-free-done", calls == 1 && Hits() == 0, calls);

        // space_step from a physics callback is refused (one expected ERROR line).
        Rid manual = ServerSpace(false, 0);
        rids.Add(manual);
        Rid stepper = ServerBody(manual, PhysicsServer2D.BodyMode.Rigid, new Transform2D(0, Vector2.Zero), shape);
        rids.Add(stepper);
        PhysicsServer2D.BodySetState(stepper, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(60, 0));
        int nested = 0, accepted = 0;
        PhysicsServer2D.BodySetStateSyncCallback(stepper, Callable.From((PhysicsDirectBodyState2D _) =>
        {
            nested++;
            if (SpaceStep(manual)) accepted++;
        }));
        Check("outer-space-step", SpaceStep(manual));
        Check("nested-space-step-refused", nested == 1 && accepted == 0, $"{nested} {accepted}");
        Check("one-tick-only", Near(Pose(stepper).Origin.X, 1.0f, 0.01f), Pose(stepper).Origin);
        FreeAll(rids);

        // One-way platforms: turned upside down, and scaled.
        var flipped = AddStatic(world, new Vector2(0, 300), Rect(200, 10), Mathf.Pi, oneWay: true);
        var fromAbove = AddBody(world, new RigidBody2D(), new Vector2(0, 200), Circle(10));
        var fromBelow = AddBody(world, new RigidBody2D { GravityScale = 0, LinearVelocity = new Vector2(0, -200) }, new Vector2(60, 400), Circle(10));
        var scaled = new StaticBody2D { Position = new Vector2(500, 300), Scale = new Vector2(2, 2) };
        scaled.AddChild(new CollisionShape2D { Shape = Rect(40, 10), OneWayCollision = true });
        world.AddChild(scaled);
        var onScaled = AddBody(world, new RigidBody2D(), new Vector2(500, 200), Circle(10));
        await Frames(90);
        Check("flipped-one-way-passes-from-above", fromAbove.Position.Y > 330, fromAbove.Position);
        // Godot stops this ball about 5 px into the platform (y = 314.7), and so does the server.
        Check("flipped-one-way-stops-from-below", Near(fromBelow.Position.Y, 314.7f, 2.5f), fromBelow.Position);
        Check("scaled-one-way-holds-from-above", Near(onScaled.Position.Y, 280, 2.0f), onScaled.Position);
        _ = flipped;
    }

    // ---- P11 Shape order (port of box2d-shape-order) ----

    private async Task ShapeOrderCase(Node2D world)
    {
        const int count = 128, removeIndex = 63;
        const float spacing = 40;
        Rid space = ServerSpace(true, 0);
        Rid shape = CircleShape(5);
        Rid body = ServerBody(space, PhysicsServer2D.BodyMode.Static, Transform2D.Identity, shape);
        try
        {
            for (int index = 1; index < count; index++)
                PhysicsServer2D.BodyAddShape(body, shape, new Transform2D(0, new Vector2(index * spacing, 0)));
            await Frames(3);
            Check("grown-shape-count", PhysicsServer2D.BodyGetShapeCount(body) == count);
            int wrong = 0;
            for (int index = 0; index < count; index++)
                if (HitIndex(space, body, index * spacing) != index) wrong++;
            Check("growth-indices", wrong == 0, wrong);

            PhysicsServer2D.BodyRemoveShape(body, removeIndex);
            await Frames(3);
            Check("removed-shape-count", PhysicsServer2D.BodyGetShapeCount(body) == count - 1);
            wrong = 0;
            for (int index = 0; index < count; index++)
            {
                int expected = index == removeIndex ? -1 : index < removeIndex ? index : index - 1;
                if (HitIndex(space, body, index * spacing) != expected) wrong++;
            }
            Check("removal-shifts-indices", wrong == 0, wrong);
        }
        finally
        {
            PhysicsServer2D.FreeRid(body);
            PhysicsServer2D.FreeRid(shape);
            PhysicsServer2D.FreeRid(space);
        }
    }

    private static int HitIndex(Rid space, Rid body, float x)
    {
        using var query = new PhysicsPointQueryParameters2D { Position = new Vector2(x, 0) };
        var results = PhysicsServer2D.SpaceGetDirectState(space).IntersectPoint(query, 4);
        if (results.Count == 0) return -1;
        return results.Count == 1 && results[0]["rid"].AsRid() == body ? results[0]["shape"].AsInt32() : -2;
    }

    // ---- T-DET State hash of a fixed scene; the gate compares it between runs and platforms ----

    private async Task DeterminismCase(Node2D world)
    {
        var rids = new List<Rid>();
        Rid space = ServerSpace(false, Gravity);
        Rid floor = RectShape(new Vector2(1000, 10));
        Rid circle = CircleShape(12);
        Rid box = RectShape(new Vector2(10, 14));
        rids.AddRange(new[] { space, floor, circle, box });
        try
        {
            rids.Add(ServerBody(space, PhysicsServer2D.BodyMode.Static, new Transform2D(0, new Vector2(0, 600)), floor));
            Rid ramp = RectShape(new Vector2(150, 8));
            rids.Insert(1, ramp);
            rids.Add(ServerBody(space, PhysicsServer2D.BodyMode.Static, new Transform2D(0.3f, new Vector2(250, 450)), ramp));
            Rid platform = ServerBody(space, PhysicsServer2D.BodyMode.Static, new Transform2D(0, new Vector2(-150, 350)), RectShapeTracked(rids, new Vector2(80, 5)));
            PhysicsServer2D.BodySetShapeAsOneWayCollision(platform, 0, true, 1);
            rids.Add(platform);
            for (int row = 0; row < 5; row++)
            {
                for (int column = 0; column < 6; column++)
                {
                    int index = row * 6 + column;
                    var position = new Vector2(-300 + column * 60 + (row % 2) * 17, 100 + row * 50);
                    Rid body = ServerBody(space, PhysicsServer2D.BodyMode.Rigid, new Transform2D(index * 0.13f, position), index % 2 == 0 ? circle : box);
                    PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.LinearVelocity, new Vector2((index * 37) % 200 - 100, (index * 53) % 120 - 60));
                    PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.AngularVelocity, ((index % 7) - 3) * 0.5f);
                    rids.Add(body);
                }
            }
            // Two pinned pairs.
            for (int pair = 0; pair < 2; pair++)
            {
                Rid a = ServerBody(space, PhysicsServer2D.BodyMode.Rigid, new Transform2D(0, new Vector2(100 + pair * 60, 50)), box);
                Rid b = ServerBody(space, PhysicsServer2D.BodyMode.Rigid, new Transform2D(0, new Vector2(100 + pair * 60, 80)), circle);
                rids.Add(a);
                rids.Add(b);
                Rid joint = PhysicsServer2D.JointCreate();
                PhysicsServer2D.JointMakePin(joint, new Vector2(100 + pair * 60, 65), a, b);
                rids.Add(joint);
            }

            for (int i = 0; i < 300; i++) SpaceStep(space);
            ulong hash = StateHash(space);
            Check("state-hash-nonzero", hash != 0);
            GD.Print($"EGP_PHYSICS_2D_STATE_HASH steps=300 hash={hash:x16}");
        }
        finally
        {
            FreeAll(rids);
        }
        await Frame();
    }

    private static Rid RectShapeTracked(List<Rid> rids, Vector2 halfExtents)
    {
        Rid shape = RectShape(halfExtents);
        rids.Insert(1, shape);
        return shape;
    }
}
