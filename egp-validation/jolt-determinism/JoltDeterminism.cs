using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Godot;
using Godot.Collections;

// R6 Jolt cross-platform determinism (owner decision D1): fixed 2D and 3D scenes (stacking, joints, areas, casts),
// built from a fixed seed and stepped by hand with space_step. After every step each scene's state goes into one
// hash: every body's transform, velocities and sleep state, the area events of that step, and the results of fixed
// ray casts, a shape cast and a shape overlap. Jolt's own space_get_state_hash is kept beside it. One line per step
// goes to the hash file; compare.py holds the Linux file against the Windows file and names the first step that
// differs.
//
// Everything the fixture computes itself uses only + - * / and sqrt, which IEEE 754 rounds the same on every
// platform: no sin, cos, atan2, exp or pow in C# (.NET hands those to the platform's C library).
//
// User arguments (after "--"): --egp-hash-file=<absolute path> (required), --egp-steps=<n> (default 600),
// --egp-seed=<n> (default 1729).
// Output: the hash file, then "EGP_JOLT_DET seed=<s> steps=<n> scenes=<k> chain=<16 hex>" and exit 0,
// or "EGP_JOLT_DET FAIL <reason>" and exit 1.
public partial class JoltDeterminism : Node
{
    public const float Step = 1.0f / 60.0f;

    public override async void _Ready()
    {
        string? path = null;
        int steps = 600;
        ulong seed = 1729;
        foreach (string argument in OS.GetCmdlineUserArgs())
        {
            if (argument.StartsWith("--egp-hash-file=", StringComparison.Ordinal)) path = argument["--egp-hash-file=".Length..];
            else if (argument.StartsWith("--egp-steps=", StringComparison.Ordinal)) steps = int.Parse(argument["--egp-steps=".Length..], System.Globalization.CultureInfo.InvariantCulture);
            else if (argument.StartsWith("--egp-seed=", StringComparison.Ordinal)) seed = ulong.Parse(argument["--egp-seed=".Length..], System.Globalization.CultureInfo.InvariantCulture);
        }
        if (string.IsNullOrEmpty(path) || !System.IO.Path.IsPathRooted(path) || steps < 1)
        {
            Fail("arguments: --egp-hash-file=<absolute path> required and --egp-steps at least 1");
            return;
        }
        if (!Engine.HasSingleton("JoltPhysicsServer2D") || !Engine.HasSingleton("JoltPhysicsServer3D"))
        {
            Fail("the Jolt Physics 2D and 3D servers are not both active");
            return;
        }

        await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);

        var jolt2D = Engine.GetSingleton("JoltPhysicsServer2D");
        var jolt3D = Engine.GetSingleton("JoltPhysicsServer3D");
        // Each scene draws from its own stream, so adding a scene never moves another scene's numbers.
        var scenes = new List<Scene>
        {
            new Stack2D(jolt2D, new Seeded(seed, 1)),
            new Joints2D(jolt2D, new Seeded(seed, 2)),
            new Areas2D(jolt2D, new Seeded(seed, 3)),
            new Stack3D(jolt3D, new Seeded(seed, 4)),
            new Joints3D(jolt3D, new Seeded(seed, 5)),
            new Areas3D(jolt3D, new Seeded(seed, 6)),
        };

        string? failure = null;
        var chain = new Fnv();
        var text = new StringBuilder();
        text.Append("EGP_JOLT_DET_FILE version=1 seed=").Append(seed).Append(" steps=").Append(steps)
            .Append(" scenes=").Append(string.Join(",", scenes.ConvertAll(s => s.Name))).Append('\n');
        try
        {
            foreach (Scene scene in scenes) scene.Build();
            for (int step = 0; step <= steps && failure is null; step++)
            {
                var line = new StringBuilder();
                var all = new Fnv();
                foreach (Scene scene in scenes)
                {
                    if (step > 0 && !scene.StepOnce())
                    {
                        failure = $"space_step refused in {scene.Name} at step {step}";
                        break;
                    }
                    ulong state = scene.StateHash();
                    ulong engine = scene.EngineHash();
                    all.Add(state);
                    all.Add(engine);
                    line.Append(' ').Append(scene.Name).Append('=').Append(state.ToString("x16"))
                        .Append(' ').Append(scene.Name).Append("-jolt=").Append(engine.ToString("x16"));
                }
                if (failure is not null) break;
                string row = $"step={step} all={all.Value:x16}{line}";
                chain.Add(Encoding.ASCII.GetBytes(row));
                text.Append(row).Append('\n');
            }
        }
        catch (Exception error)
        {
            failure = "managed exception " + error.GetType().Name + ": " + error.Message;
        }
        finally
        {
            for (int i = scenes.Count - 1; i >= 0; i--) scenes[i].Free();
        }

        if (failure is not null)
        {
            Fail(failure);
            return;
        }
        File.WriteAllText(path, text.ToString(), new UTF8Encoding(false));
        GD.Print($"EGP_JOLT_DET seed={seed} steps={steps} scenes={scenes.Count} chain={chain.Value:x16}");
        GetTree().Quit(0);
    }

    private void Fail(string reason)
    {
        GD.Print("EGP_JOLT_DET FAIL " + reason);
        GetTree().Quit(1);
    }

    // ---- Exact helpers ----

    // FNV-1a, 64 bits, over the exact bits it is given.
    public sealed class Fnv
    {
        public ulong Value { get; private set; } = 0xcbf29ce484222325UL;

        public void Add(byte[] bytes)
        {
            foreach (byte b in bytes) Value = (Value ^ b) * 0x100000001b3UL;
        }

        public void Add(ulong value)
        {
            for (int i = 0; i < 8; i++) Value = (Value ^ ((value >> (8 * i)) & 0xff)) * 0x100000001b3UL;
        }

        public void Add(float value) => Add((ulong)BitConverter.SingleToUInt32Bits(value));
        public void Add(double value) => Add(BitConverter.DoubleToUInt64Bits(value));
        public void Add(int value) => Add((ulong)(uint)value);
        public void Add(bool value) => Add(value ? 1UL : 0UL);
        public void Add(Vector2 v) { Add(v.X); Add(v.Y); }
        public void Add(Vector3 v) { Add(v.X); Add(v.Y); Add(v.Z); }
        public void Add(Transform2D t) { Add(t.X); Add(t.Y); Add(t.Origin); }
        public void Add(Transform3D t) { Add(t.Basis.X); Add(t.Basis.Y); Add(t.Basis.Z); Add(t.Origin); }
    }

    // SplitMix64 from (seed, stream). Integers only; Unit() is an integer over a power of two, so exact.
    public sealed class Seeded
    {
        private ulong state;

        public Seeded(ulong seed, ulong stream) { state = seed * 0x9E3779B97F4A7C15UL + stream * 0xD1B54A32D192ED03UL; }

        public ulong Next()
        {
            ulong z = state += 0x9E3779B97F4A7C15UL;
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
            return z ^ (z >> 31);
        }

        // A whole number in [low, high].
        public int Range(int low, int high) => low + (int)(Next() % (ulong)(high - low + 1));

        // A multiple of 1/16 in [low, high].
        public float Sixteenths(float low, float high) => Range((int)(low * 16), (int)(high * 16)) / 16.0f;

        // A unit 2D direction or a unit quaternion from small whole numbers, normalized with sqrt only.
        public Vector2 Direction2D()
        {
            int x = Range(-8, 8), y = Range(-8, 8);
            if (x == 0 && y == 0) x = 1;
            return new Vector2(x, y).Normalized();
        }

        public Quaternion Rotation3D()
        {
            int x = Range(-8, 8), y = Range(-8, 8), z = Range(-8, 8), w = Range(1, 8);
            return new Quaternion(x, y, z, w).Normalized();
        }
    }

    // ---- Scenes ----

    public abstract class Scene
    {
        protected readonly GodotObject jolt;
        protected readonly Seeded random;
        protected readonly List<Rid> owned = new();
        protected readonly List<Rid> bodies = new();
        protected readonly System.Collections.Generic.Dictionary<Rid, int> index = new();
        private int areas;
        protected readonly List<(int Status, int Body, int BodyShape, int AreaShape)> events = new();
        protected Rid space;

        protected Scene(string name, GodotObject jolt, Seeded random)
        {
            Name = name;
            this.jolt = jolt;
            this.random = random;
        }

        public string Name { get; }
        public abstract void Build();
        public abstract void Free();
        protected abstract void HashBodies(Fnv hash);
        protected abstract void HashQueries(Fnv hash);

        public bool StepOnce() => jolt.Call("space_step", space, Step).AsBool();
        public ulong EngineHash() => jolt.Call("space_get_state_hash", space).AsUInt64();

        public ulong StateHash()
        {
            var hash = new Fnv();
            HashBodies(hash);
            // Callbacks of one step come in the server's order; the gate compares the set of events, so sort them.
            events.Sort();
            hash.Add(events.Count);
            foreach (var e in events)
            {
                hash.Add(e.Status); hash.Add(e.Body); hash.Add(e.BodyShape); hash.Add(e.AreaShape);
            }
            events.Clear();
            HashQueries(hash);
            return hash.Value;
        }

        // An object the scene made, as a stable number: bodies 0, 1, 2 ... and areas 1000, 1001 ... by creation order;
        // anything else -1.
        protected int Number(Rid rid) => index.TryGetValue(rid, out int n) ? n : -1;

        protected void Record(int status, Rid body, int bodyShape, int areaShape) => events.Add((status, Number(body), bodyShape, areaShape));

        // Every object goes into owned in creation order and is freed in the reverse order, so joints and areas go
        // before their bodies and every shape after the objects that use it.
        protected void Track(Rid body)
        {
            index[body] = bodies.Count;
            bodies.Add(body);
            owned.Add(body);
        }

        protected void TrackArea(Rid area)
        {
            index[area] = 1000 + areas++;
            owned.Add(area);
        }
    }

    public abstract class Scene2D : Scene
    {
        protected Scene2D(string name, GodotObject jolt, Seeded random) : base(name, jolt, random) { }

        protected Rid Rect(float halfX, float halfY)
        {
            Rid shape = PhysicsServer2D.RectangleShapeCreate();
            PhysicsServer2D.ShapeSetData(shape, new Vector2(halfX, halfY));
            owned.Add(shape);
            return shape;
        }

        protected Rid Circle(float radius)
        {
            Rid shape = PhysicsServer2D.CircleShapeCreate();
            PhysicsServer2D.ShapeSetData(shape, radius);
            owned.Add(shape);
            return shape;
        }

        protected void MakeSpace()
        {
            space = PhysicsServer2D.SpaceCreate();
            owned.Add(space);
            PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.GravityVector, new Vector2(0, 1));
            PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.Gravity, 980.0f);
            PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.LinearDamp, 0.1f);
            PhysicsServer2D.AreaSetParam(space, PhysicsServer2D.AreaParameter.AngularDamp, 1.0f);
            PhysicsServer2D.SpaceSetActive(space, false);
        }

        protected static Transform2D Pose(Vector2 direction, Vector2 origin) => new(direction, new Vector2(-direction.Y, direction.X), origin);

        protected Rid Body(PhysicsServer2D.BodyMode mode, Transform2D transform, Rid shape)
        {
            Rid body = PhysicsServer2D.BodyCreate();
            PhysicsServer2D.BodySetMode(body, mode);
            PhysicsServer2D.BodyAddShape(body, shape, Transform2D.Identity);
            PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, transform);
            PhysicsServer2D.BodySetSpace(body, space);
            Track(body);
            return body;
        }

        protected Rid Thrown(Transform2D transform, Rid shape, float speed, float spin)
        {
            Rid body = Body(PhysicsServer2D.BodyMode.Rigid, transform, shape);
            PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(random.Sixteenths(-speed, speed), random.Sixteenths(-speed, speed)));
            PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.AngularVelocity, random.Sixteenths(-spin, spin));
            return body;
        }

        protected Rid Joint()
        {
            Rid joint = PhysicsServer2D.JointCreate();
            owned.Add(joint);
            return joint;
        }

        protected Rid Area(Transform2D transform, Rid shape)
        {
            Rid area = PhysicsServer2D.AreaCreate();
            TrackArea(area);
            PhysicsServer2D.AreaAddShape(area, shape);
            PhysicsServer2D.AreaSetTransform(area, transform);
            PhysicsServer2D.AreaSetSpace(area, space);
            PhysicsServer2D.AreaSetMonitorCallback(area, Callable.From<int, Rid, ulong, int, int>((status, body, _, bodyShape, areaShape) => Record(status, body, bodyShape, areaShape)));
            return area;
        }

        protected override void HashBodies(Fnv hash)
        {
            foreach (Rid body in bodies)
            {
                hash.Add(PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.Transform).AsTransform2D());
                hash.Add(PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.LinearVelocity).AsVector2());
                hash.Add(PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.AngularVelocity).AsDouble());
                hash.Add(PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.Sleeping).AsBool());
            }
        }

        // Fixed queries over the scene's box from (left, top) to (right, bottom): a fan of rays, a circle cast
        // across it and an overlap of a box in its middle, areas included.
        protected abstract (float Left, float Top, float Right, float Bottom) Bounds { get; }

        protected override void HashQueries(Fnv hash)
        {
            var (left, top, right, bottom) = Bounds;
            PhysicsDirectSpaceState2D state = PhysicsServer2D.SpaceGetDirectState(space);
            for (int i = 0; i < 8; i++)
            {
                float x = left + (right - left) * (i + 0.5f) / 8.0f;
                using var down = PhysicsRayQueryParameters2D.Create(new Vector2(x, top), new Vector2(x, bottom));
                down.CollideWithAreas = i % 2 == 1;
                HashRay(hash, state.IntersectRay(down));
                float y = top + (bottom - top) * (i + 0.5f) / 8.0f;
                using var across = PhysicsRayQueryParameters2D.Create(new Vector2(left, y), new Vector2(right, y));
                HashRay(hash, state.IntersectRay(across));
            }
            using var cast = new PhysicsShapeQueryParameters2D
            {
                ShapeRid = probeCircle,
                Transform = new Transform2D(new Vector2(1, 0), new Vector2(0, 1), new Vector2(left, (top + bottom) * 0.5f)),
                Motion = new Vector2(right - left, 0),
            };
            float[] fractions = state.CastMotion(cast);
            hash.Add(fractions.Length);
            foreach (float f in fractions) hash.Add(f);
            using var overlap = new PhysicsShapeQueryParameters2D
            {
                ShapeRid = probeBox,
                Transform = new Transform2D(new Vector2(1, 0), new Vector2(0, 1), new Vector2((left + right) * 0.5f, (top + bottom) * 0.5f)),
                CollideWithAreas = true,
            };
            HashOverlap(hash, state.IntersectShape(overlap, 256));
        }

        protected Rid probeCircle, probeBox;

        protected void MakeProbes(float radius, float halfBox)
        {
            probeCircle = Circle(radius);
            probeBox = Rect(halfBox, halfBox);
        }

        private void HashRay(Fnv hash, Dictionary hit)
        {
            hash.Add(hit.Count > 0);
            if (hit.Count == 0) return;
            hash.Add(hit["position"].AsVector2());
            hash.Add(hit["normal"].AsVector2());
            hash.Add(Number(hit["rid"].AsRid()));
            hash.Add(hit["shape"].AsInt32());
        }

        private void HashOverlap(Fnv hash, Array<Dictionary> hits)
        {
            var found = new List<(int, int)>();
            foreach (Dictionary hit in hits) found.Add((Number(hit["rid"].AsRid()), hit["shape"].AsInt32()));
            found.Sort();
            hash.Add(found.Count);
            foreach (var (body, shape) in found) { hash.Add(body); hash.Add(shape); }
        }

        public override void Free()
        {
            for (int i = owned.Count - 1; i >= 0; i--) PhysicsServer2D.FreeRid(owned[i]);
            bodies.Clear();
            owned.Clear();
        }
    }

    public abstract class Scene3D : Scene
    {
        protected Scene3D(string name, GodotObject jolt, Seeded random) : base(name, jolt, random) { }

        protected Rid Box(float x, float y, float z)
        {
            Rid shape = PhysicsServer3D.BoxShapeCreate();
            PhysicsServer3D.ShapeSetData(shape, new Vector3(x, y, z));
            owned.Add(shape);
            return shape;
        }

        protected Rid Sphere(float radius)
        {
            Rid shape = PhysicsServer3D.SphereShapeCreate();
            PhysicsServer3D.ShapeSetData(shape, radius);
            owned.Add(shape);
            return shape;
        }

        protected void MakeSpace()
        {
            space = PhysicsServer3D.SpaceCreate();
            owned.Add(space);
            PhysicsServer3D.AreaSetParam(space, PhysicsServer3D.AreaParameter.GravityVector, new Vector3(0, -1, 0));
            PhysicsServer3D.AreaSetParam(space, PhysicsServer3D.AreaParameter.Gravity, 9.8f);
            PhysicsServer3D.AreaSetParam(space, PhysicsServer3D.AreaParameter.LinearDamp, 0.1f);
            PhysicsServer3D.AreaSetParam(space, PhysicsServer3D.AreaParameter.AngularDamp, 0.1f);
            PhysicsServer3D.SpaceSetActive(space, false);
        }

        protected static Transform3D At(Vector3 origin) => new(Basis.Identity, origin);

        protected Rid Body(PhysicsServer3D.BodyMode mode, Transform3D transform, Rid shape)
        {
            Rid body = PhysicsServer3D.BodyCreate();
            PhysicsServer3D.BodySetMode(body, mode);
            PhysicsServer3D.BodyAddShape(body, shape, Transform3D.Identity);
            PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.Transform, transform);
            PhysicsServer3D.BodySetSpace(body, space);
            Track(body);
            return body;
        }

        protected Rid Thrown(Vector3 origin, Rid shape, float speed, float spin)
        {
            Rid body = Body(PhysicsServer3D.BodyMode.Rigid, new Transform3D(new Basis(random.Rotation3D()), origin), shape);
            PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.LinearVelocity,
                new Vector3(random.Sixteenths(-speed, speed), random.Sixteenths(-speed, speed), random.Sixteenths(-speed, speed)));
            PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.AngularVelocity,
                new Vector3(random.Sixteenths(-spin, spin), random.Sixteenths(-spin, spin), random.Sixteenths(-spin, spin)));
            return body;
        }

        protected Rid Joint()
        {
            Rid joint = PhysicsServer3D.JointCreate();
            owned.Add(joint);
            return joint;
        }

        protected Rid Area(Transform3D transform, Rid shape)
        {
            Rid area = PhysicsServer3D.AreaCreate();
            TrackArea(area);
            PhysicsServer3D.AreaAddShape(area, shape);
            PhysicsServer3D.AreaSetTransform(area, transform);
            PhysicsServer3D.AreaSetSpace(area, space);
            PhysicsServer3D.AreaSetMonitorCallback(area, Callable.From<int, Rid, ulong, int, int>((status, body, _, bodyShape, areaShape) => Record(status, body, bodyShape, areaShape)));
            return area;
        }

        protected override void HashBodies(Fnv hash)
        {
            foreach (Rid body in bodies)
            {
                hash.Add(PhysicsServer3D.BodyGetState(body, PhysicsServer3D.BodyState.Transform).AsTransform3D());
                hash.Add(PhysicsServer3D.BodyGetState(body, PhysicsServer3D.BodyState.LinearVelocity).AsVector3());
                hash.Add(PhysicsServer3D.BodyGetState(body, PhysicsServer3D.BodyState.AngularVelocity).AsVector3());
                hash.Add(PhysicsServer3D.BodyGetState(body, PhysicsServer3D.BodyState.Sleeping).AsBool());
            }
        }

        protected Rid probeSphere, probeBox;

        protected void MakeProbes(float radius, float halfBox)
        {
            probeSphere = Sphere(radius);
            probeBox = Box(halfBox, halfBox, halfBox);
        }

        // Fixed queries over the box from low to high: a grid of downward rays, rays along X, a sphere cast along X
        // and an overlap of a box in the middle, areas included.
        protected abstract (Vector3 Low, Vector3 High) Bounds { get; }

        protected override void HashQueries(Fnv hash)
        {
            var (low, high) = Bounds;
            Vector3 middle = (low + high) * 0.5f;
            PhysicsDirectSpaceState3D state = PhysicsServer3D.SpaceGetDirectState(space);
            for (int i = 0; i < 4; i++)
            {
                for (int j = 0; j < 4; j++)
                {
                    float x = low.X + (high.X - low.X) * (i + 0.5f) / 4.0f;
                    float z = low.Z + (high.Z - low.Z) * (j + 0.5f) / 4.0f;
                    using var down = PhysicsRayQueryParameters3D.Create(new Vector3(x, high.Y, z), new Vector3(x, low.Y, z));
                    down.CollideWithAreas = (i + j) % 2 == 1;
                    HashRay(hash, state.IntersectRay(down));
                }
                float y = low.Y + (high.Y - low.Y) * (i + 0.5f) / 4.0f;
                using var across = PhysicsRayQueryParameters3D.Create(new Vector3(low.X, y, middle.Z), new Vector3(high.X, y, middle.Z));
                HashRay(hash, state.IntersectRay(across));
            }
            using var cast = new PhysicsShapeQueryParameters3D
            {
                ShapeRid = probeSphere,
                Transform = At(new Vector3(low.X, middle.Y, middle.Z)),
                Motion = new Vector3(high.X - low.X, 0, 0),
            };
            float[] fractions = state.CastMotion(cast);
            hash.Add(fractions.Length);
            foreach (float f in fractions) hash.Add(f);
            using var overlap = new PhysicsShapeQueryParameters3D { ShapeRid = probeBox, Transform = At(middle), CollideWithAreas = true };
            HashOverlap(hash, state.IntersectShape(overlap, 256));
        }

        private void HashRay(Fnv hash, Dictionary hit)
        {
            hash.Add(hit.Count > 0);
            if (hit.Count == 0) return;
            hash.Add(hit["position"].AsVector3());
            hash.Add(hit["normal"].AsVector3());
            hash.Add(Number(hit["rid"].AsRid()));
            hash.Add(hit["shape"].AsInt32());
        }

        private void HashOverlap(Fnv hash, Array<Dictionary> hits)
        {
            var found = new List<(int, int)>();
            foreach (Dictionary hit in hits) found.Add((Number(hit["rid"].AsRid()), hit["shape"].AsInt32()));
            found.Sort();
            hash.Add(found.Count);
            foreach (var (body, shape) in found) { hash.Add(body); hash.Add(shape); }
        }

        public override void Free()
        {
            for (int i = owned.Count - 1; i >= 0; i--) PhysicsServer3D.FreeRid(owned[i]);
            bodies.Clear();
            owned.Clear();
        }
    }

    // A pyramid of boxes on a floor between two walls, with seeded circles thrown into it.
    public sealed class Stack2D : Scene2D
    {
        public Stack2D(GodotObject jolt, Seeded random) : base("2d-stack", jolt, random) { }
        protected override (float, float, float, float) Bounds => (-400, -100, 400, 600);

        public override void Build()
        {
            MakeSpace();
            MakeProbes(14, 60);
            Rid floor = Rect(500, 20), wall = Rect(20, 400), brick = Rect(20, 12), ball = Circle(11);
            Body(PhysicsServer2D.BodyMode.Static, Pose(new Vector2(1, 0), new Vector2(0, 620)), floor);
            Body(PhysicsServer2D.BodyMode.Static, Pose(new Vector2(1, 0), new Vector2(-420, 300)), wall);
            Body(PhysicsServer2D.BodyMode.Static, Pose(new Vector2(1, 0), new Vector2(420, 300)), wall);
            for (int row = 0; row < 8; row++)
            {
                for (int column = 0; column < 8 - row; column++)
                {
                    Body(PhysicsServer2D.BodyMode.Rigid, Pose(new Vector2(1, 0), new Vector2(-164 + row * 20 + column * 41, 588 - row * 24.5f)), brick);
                }
            }
            for (int i = 0; i < 12; i++)
            {
                Thrown(Pose(random.Direction2D(), new Vector2(random.Sixteenths(-380, 380), random.Sixteenths(-80, 200))), i % 3 == 0 ? brick : ball, 300, 6);
            }
        }
    }

    // A pinned rope of boxes, a groove slider and a damped spring pair.
    public sealed class Joints2D : Scene2D
    {
        public Joints2D(GodotObject jolt, Seeded random) : base("2d-joints", jolt, random) { }
        protected override (float, float, float, float) Bounds => (-400, -50, 400, 600);

        public override void Build()
        {
            MakeSpace();
            MakeProbes(10, 50);
            Rid floor = Rect(500, 20), link = Rect(14, 6), block = Rect(16, 16), ball = Circle(12);
            Body(PhysicsServer2D.BodyMode.Static, Pose(new Vector2(1, 0), new Vector2(0, 620)), floor);
            Rid anchor = Body(PhysicsServer2D.BodyMode.Static, Pose(new Vector2(1, 0), new Vector2(-250, 0)), block);
            Rid previous = anchor;
            for (int i = 0; i < 10; i++)
            {
                Rid next = Body(PhysicsServer2D.BodyMode.Rigid, Pose(new Vector2(1, 0), new Vector2(-220 + i * 30, 0)), link);
                PhysicsServer2D.JointMakePin(Joint(), new Vector2(-235 + i * 30, 0), previous, next);
                previous = next;
            }
            PhysicsServer2D.BodySetState(previous, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(random.Sixteenths(-200, 200), random.Sixteenths(-200, 0)));

            Rid rail = Body(PhysicsServer2D.BodyMode.Static, Pose(new Vector2(1, 0), new Vector2(150, 100)), block);
            Rid slider = Body(PhysicsServer2D.BodyMode.Rigid, Pose(random.Direction2D(), new Vector2(150, 180)), block);
            PhysicsServer2D.JointMakeGroove(Joint(), new Vector2(30, 180), new Vector2(270, 180), new Vector2(150, 180), rail, slider);
            PhysicsServer2D.BodySetState(slider, PhysicsServer2D.BodyState.LinearVelocity, new Vector2(random.Sixteenths(-300, 300), 0));

            for (int pair = 0; pair < 3; pair++)
            {
                Rid top = Body(PhysicsServer2D.BodyMode.Rigid, Pose(new Vector2(1, 0), new Vector2(-60 + pair * 80, 300)), block);
                Rid bottom = Thrown(Pose(random.Direction2D(), new Vector2(-60 + pair * 80, 380)), ball, 150, 4);
                Rid spring = Joint();
                PhysicsServer2D.JointMakeDampedSpring(spring, new Vector2(-60 + pair * 80, 300), new Vector2(-60 + pair * 80, 380), top, bottom);
                PhysicsServer2D.DampedSpringJointSetParam(spring, PhysicsServer2D.DampedSpringParam.RestLength, 60 + pair * 10);
                PhysicsServer2D.DampedSpringJointSetParam(spring, PhysicsServer2D.DampedSpringParam.Stiffness, 20 + pair * 15);
                PhysicsServer2D.DampedSpringJointSetParam(spring, PhysicsServer2D.DampedSpringParam.Damping, 0.5f + pair * 0.25f);
            }
        }
    }

    // A point-gravity well and a sideways-gravity strip, monitored, with seeded bodies falling through both.
    public sealed class Areas2D : Scene2D
    {
        public Areas2D(GodotObject jolt, Seeded random) : base("2d-areas", jolt, random) { }
        protected override (float, float, float, float) Bounds => (-400, -100, 400, 600);

        public override void Build()
        {
            MakeSpace();
            MakeProbes(12, 80);
            Rid floor = Rect(500, 20), box = Rect(9, 13), ball = Circle(10);
            Body(PhysicsServer2D.BodyMode.Static, Pose(new Vector2(1, 0), new Vector2(0, 620)), floor);

            Rid well = Area(Pose(new Vector2(1, 0), new Vector2(-150, 300)), Circle(140));
            PhysicsServer2D.AreaSetParam(well, PhysicsServer2D.AreaParameter.GravityOverrideMode, (int)PhysicsServer2D.AreaSpaceOverrideMode.Replace);
            PhysicsServer2D.AreaSetParam(well, PhysicsServer2D.AreaParameter.GravityIsPoint, true);
            PhysicsServer2D.AreaSetParam(well, PhysicsServer2D.AreaParameter.GravityVector, new Vector2(0, 0));
            PhysicsServer2D.AreaSetParam(well, PhysicsServer2D.AreaParameter.GravityPointUnitDistance, 50.0f);
            PhysicsServer2D.AreaSetParam(well, PhysicsServer2D.AreaParameter.Gravity, 1500.0f);

            Rid strip = Area(Pose(new Vector2(1, 0), new Vector2(200, 350)), Rect(120, 200));
            PhysicsServer2D.AreaSetParam(strip, PhysicsServer2D.AreaParameter.GravityOverrideMode, (int)PhysicsServer2D.AreaSpaceOverrideMode.Combine);
            PhysicsServer2D.AreaSetParam(strip, PhysicsServer2D.AreaParameter.GravityVector, new Vector2(-1, 0));
            PhysicsServer2D.AreaSetParam(strip, PhysicsServer2D.AreaParameter.Gravity, 600.0f);
            PhysicsServer2D.AreaSetParam(strip, PhysicsServer2D.AreaParameter.LinearDampOverrideMode, (int)PhysicsServer2D.AreaSpaceOverrideMode.Combine);
            PhysicsServer2D.AreaSetParam(strip, PhysicsServer2D.AreaParameter.LinearDamp, 2.0f);

            for (int i = 0; i < 24; i++)
            {
                Thrown(Pose(random.Direction2D(), new Vector2(random.Sixteenths(-380, 380), random.Sixteenths(-90, 100))), i % 2 == 0 ? ball : box, 120, 3);
            }
        }
    }

    // A tower of boxes on a floor, with seeded spheres and boxes thrown into it.
    public sealed class Stack3D : Scene3D
    {
        public Stack3D(GodotObject jolt, Seeded random) : base("3d-stack", jolt, random) { }
        protected override (Vector3, Vector3) Bounds => (new Vector3(-8, -0.5f, -8), new Vector3(8, 12, 8));

        public override void Build()
        {
            MakeSpace();
            MakeProbes(0.5f, 2.0f);
            Rid floor = Box(30, 1, 30), brick = Box(0.5f, 0.25f, 0.5f), ball = Sphere(0.35f);
            Body(PhysicsServer3D.BodyMode.Static, At(new Vector3(0, -1, 0)), floor);
            for (int level = 0; level < 8; level++)
            {
                for (int x = 0; x < 3; x++)
                {
                    for (int z = 0; z < 3; z++)
                    {
                        Body(PhysicsServer3D.BodyMode.Rigid, At(new Vector3(-1.02f + x * 1.02f, 0.25f + level * 0.5f, -1.02f + z * 1.02f)), brick);
                    }
                }
            }
            for (int i = 0; i < 16; i++)
            {
                Thrown(new Vector3(random.Sixteenths(-7, 7), random.Sixteenths(5, 11), random.Sixteenths(-7, 7)), i % 4 == 0 ? brick : ball, 6, 3);
            }
        }
    }

    // A pinned chain, a limited hinge door, a slider and a cone-twist pendulum.
    public sealed class Joints3D : Scene3D
    {
        public Joints3D(GodotObject jolt, Seeded random) : base("3d-joints", jolt, random) { }
        protected override (Vector3, Vector3) Bounds => (new Vector3(-8, -0.5f, -4), new Vector3(8, 10, 4));

        public override void Build()
        {
            MakeSpace();
            MakeProbes(0.4f, 1.5f);
            Rid floor = Box(30, 1, 30), link = Box(0.3f, 0.1f, 0.1f), block = Box(0.4f, 0.4f, 0.4f), door = Box(0.8f, 1.0f, 0.05f), ball = Sphere(0.3f);
            Body(PhysicsServer3D.BodyMode.Static, At(new Vector3(0, -1, 0)), floor);

            Rid anchor = Body(PhysicsServer3D.BodyMode.Static, At(new Vector3(-6, 8, 0)), block);
            Rid previous = anchor;
            for (int i = 0; i < 8; i++)
            {
                Rid next = Body(PhysicsServer3D.BodyMode.Rigid, At(new Vector3(-5.3f + i * 0.6f, 8, 0)), link);
                PhysicsServer3D.JointMakePin(Joint(), previous, new Vector3(i == 0 ? 0.4f : 0.3f, 0, 0), next, new Vector3(-0.3f, 0, 0));
                previous = next;
            }
            PhysicsServer3D.BodySetState(previous, PhysicsServer3D.BodyState.LinearVelocity,
                new Vector3(random.Sixteenths(-3, 3), random.Sixteenths(-3, 0), random.Sixteenths(-3, 3)));

            Rid frame = Body(PhysicsServer3D.BodyMode.Static, At(new Vector3(2, 3, 0)), block);
            Rid panel = Body(PhysicsServer3D.BodyMode.Rigid, At(new Vector3(3.2f, 3, 0)), door);
            Rid hinge = Joint();
            // The hinge turns about the frames' Z axis; identity bases keep the frames exact.
            PhysicsServer3D.JointMakeHinge(hinge, frame, At(new Vector3(0.4f, 0, 0)), panel, At(new Vector3(-0.8f, 0, 0)));
            PhysicsServer3D.HingeJointSetFlag(hinge, PhysicsServer3D.HingeJointFlag.UseLimit, true);
            PhysicsServer3D.HingeJointSetParam(hinge, PhysicsServer3D.HingeJointParam.LimitLower, -1.25f);
            PhysicsServer3D.HingeJointSetParam(hinge, PhysicsServer3D.HingeJointParam.LimitUpper, 0.75f);
            PhysicsServer3D.BodySetState(panel, PhysicsServer3D.BodyState.AngularVelocity, new Vector3(0, 0, random.Sixteenths(-4, 4)));

            Rid rail = Body(PhysicsServer3D.BodyMode.Static, At(new Vector3(5, 1, 2)), block);
            Rid carriage = Body(PhysicsServer3D.BodyMode.Rigid, At(new Vector3(6, 1, 2)), block);
            Rid slider = Joint();
            PhysicsServer3D.JointMakeSlider(slider, rail, At(Vector3.Zero), carriage, At(new Vector3(-1, 0, 0)));
            PhysicsServer3D.SliderJointSetParam(slider, PhysicsServer3D.SliderJointParam.LinearLimitLower, -0.5f);
            PhysicsServer3D.SliderJointSetParam(slider, PhysicsServer3D.SliderJointParam.LinearLimitUpper, 2.0f);
            PhysicsServer3D.BodySetState(carriage, PhysicsServer3D.BodyState.LinearVelocity, new Vector3(random.Sixteenths(-4, 4), 0, 0));

            Rid hook = Body(PhysicsServer3D.BodyMode.Static, At(new Vector3(0, 7, -2)), block);
            Rid weight = Thrown(new Vector3(0, 5.5f, -2), ball, 3, 2);
            Rid cone = Joint();
            PhysicsServer3D.JointMakeConeTwist(cone, hook, At(Vector3.Zero), weight, At(new Vector3(0, 1.5f, 0)));
            PhysicsServer3D.ConeTwistJointSetParam(cone, PhysicsServer3D.ConeTwistJointParam.SwingSpan, 0.75f);
            PhysicsServer3D.ConeTwistJointSetParam(cone, PhysicsServer3D.ConeTwistJointParam.TwistSpan, 0.5f);
        }
    }

    // A point-gravity well and a sideways-gravity box, monitored, with seeded bodies falling through both.
    public sealed class Areas3D : Scene3D
    {
        public Areas3D(GodotObject jolt, Seeded random) : base("3d-areas", jolt, random) { }
        protected override (Vector3, Vector3) Bounds => (new Vector3(-8, -0.5f, -8), new Vector3(8, 12, 8));

        public override void Build()
        {
            MakeSpace();
            MakeProbes(0.5f, 2.5f);
            Rid floor = Box(30, 1, 30), box = Box(0.25f, 0.35f, 0.3f), ball = Sphere(0.3f);
            Body(PhysicsServer3D.BodyMode.Static, At(new Vector3(0, -1, 0)), floor);

            Rid well = Area(At(new Vector3(-3, 4, 0)), Sphere(3));
            PhysicsServer3D.AreaSetParam(well, PhysicsServer3D.AreaParameter.GravityOverrideMode, (int)PhysicsServer3D.AreaSpaceOverrideMode.Replace);
            PhysicsServer3D.AreaSetParam(well, PhysicsServer3D.AreaParameter.GravityIsPoint, true);
            PhysicsServer3D.AreaSetParam(well, PhysicsServer3D.AreaParameter.GravityVector, Vector3.Zero);
            PhysicsServer3D.AreaSetParam(well, PhysicsServer3D.AreaParameter.GravityPointUnitDistance, 1.0f);
            PhysicsServer3D.AreaSetParam(well, PhysicsServer3D.AreaParameter.Gravity, 15.0f);

            Rid gust = Area(At(new Vector3(4, 4, 0)), Box(2.5f, 4, 4));
            PhysicsServer3D.AreaSetParam(gust, PhysicsServer3D.AreaParameter.GravityOverrideMode, (int)PhysicsServer3D.AreaSpaceOverrideMode.Combine);
            PhysicsServer3D.AreaSetParam(gust, PhysicsServer3D.AreaParameter.GravityVector, new Vector3(-1, 0, 0));
            PhysicsServer3D.AreaSetParam(gust, PhysicsServer3D.AreaParameter.Gravity, 6.0f);
            PhysicsServer3D.AreaSetParam(gust, PhysicsServer3D.AreaParameter.LinearDampOverrideMode, (int)PhysicsServer3D.AreaSpaceOverrideMode.Combine);
            PhysicsServer3D.AreaSetParam(gust, PhysicsServer3D.AreaParameter.LinearDamp, 1.5f);

            for (int i = 0; i < 24; i++)
            {
                Thrown(new Vector3(random.Sixteenths(-7, 7), random.Sixteenths(6, 11), random.Sixteenths(-3, 3)), i % 2 == 0 ? ball : box, 2, 2);
            }
        }
    }
}
