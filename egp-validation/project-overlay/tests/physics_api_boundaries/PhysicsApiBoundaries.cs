#nullable enable

using System;
using System.Buffers.Binary;
using System.Linq;
using System.Threading.Tasks;
using Gde.JoltLN;
using Gde.Tests;
using Godot;

public partial class PhysicsApiBoundaries : Node
{
    public override void _Ready() => EgpTestHarness.RunReplicated(this, "physics-api-boundaries", Run);

    private static Task<string> Run(EgpTestContext context)
    {
        CheckJoltLN(context);
        CheckJolt2D(context);
        CheckJolt3D(context);
        return Task.FromResult("physics-api-boundaries:packets,history,queries,terrain");
    }

    private static void CheckJoltLN(EgpTestContext context)
    {
        const uint tick = 0xF2345678;
        var state = new JoltLNBodyState {
            NetId = 0xA1234567, PosX = 1f, PosY = -2f, PosZ = 3f,
            RotX = -4f, RotY = 5f, RotZ = -6f, RotW = 7f,
            VelX = -8f, VelY = 9f, VelZ = -10f, AngVelX = 11f, AngVelY = -12f, AngVelZ = 13f
        };
        byte[] states = JoltLNStateBatch.Encode(tick, [state, default]);
        context.Check("state packet has the fixed little-endian header, count and first state fields",
            states.Length == JoltLNMessage.HeaderSize + sizeof(int) + 2 * JoltLNBodyState.Size &&
            states.AsSpan(0, 17).SequenceEqual(new byte[] {
                2, 0x78, 0x56, 0x34, 0xF2, 2, 0, 0, 0, 0x67, 0x45, 0x23, 0xA1, 0, 0, 0x80, 0x3F
            }));
        byte[] embedded = [0xAA, 0xBA, .. states, 0xFF];
        context.Check("state decode observes offset and length, preserving every field and order",
            JoltLNStateBatch.TryDecode(embedded, 2, states.Length, out uint stateTick, out JoltLNBodyState[] decoded) &&
            stateTick == tick && decoded.Length == 2 && decoded[0].Equals(state) && decoded[1].Equals(default(JoltLNBodyState)));
        byte[] empty = JoltLNStateBatch.Encode(0, []);
        context.Check("zero-body state packet is valid",
            JoltLNStateBatch.TryDecode(empty, 0, empty.Length, out stateTick, out decoded) && stateTick == 0 && decoded.Length == 0);
        context.Check("truncated state packet leaves an empty output",
            !JoltLNStateBatch.TryDecode(embedded, 2, states.Length - 1, out _, out decoded) && decoded.Length == 0);

        int[] input = [-7, int.MinValue, 12];
        byte[] packet = JoltLNInputPacket<int>.Encode(tick, input);
        byte[] padded = [0xAA, .. packet, 0xBB];
        context.Check("input packet with a nonzero array offset returns every tick in order",
            JoltLNInputPacket<int>.TryDecode(padded, 1, packet.Length, out uint inputTick, out int[] decodedInput) &&
            inputTick == tick && decodedInput.SequenceEqual(input));
        context.Check("packet type mismatch cannot decode as either input or state",
            !JoltLNStateBatch.TryDecode(packet, 0, packet.Length, out _, out _) &&
            !JoltLNInputPacket<int>.TryDecode(states, 0, states.Length, out _, out _));
        BinaryPrimitives.WriteInt32LittleEndian(packet.AsSpan(JoltLNMessage.HeaderSize), int.MaxValue);
        context.Check("oversized declared input count fails before reading entries",
            !JoltLNInputPacket<int>.TryDecode(packet, 0, packet.Length, out _, out decodedInput) && decodedInput.Length == 0);
        context.Check("declared slices outside the backing array return false without throwing",
            RejectInvalidSlices(states));

        var clock = new JoltLNTickClock(64, 0.125);
        context.Check("two half ticks accrue exactly one step without consuming it",
            clock.Advance(1.0 / 128) == 0 && clock.Advance(1.0 / 128) == 1 && clock.CurrentTick == 0);
        clock.ConsumeTick();
        context.Check("clock consumes one tick and clamps a long frame", clock.CurrentTick == 1 && clock.Advance(2) == 8);
        clock.Advance(1.0 / 128);
        clock.Reset(94);
        context.Check("clock reset resets tick and accumulated fractional time",
            clock.CurrentTick == 94 && clock.Advance(1.0 / 128) == 0);

        var history = new JoltLNInputBuffer<int>(4);
        history.Store(10, 110);
        history.Store(12, 112);
        context.Check("input collection rejects a hole", !history.TryCollect(10, 3, out _));
        history.Store(11, 111);
        history.Store(13, 113);
        context.Check("out-of-order input fills the hole and preserves tick order",
            history.TryCollect(10, 4, out int[] collected) && collected.SequenceEqual([110, 111, 112, 113]));
        history.DropBefore(13);
        context.Check("dropping history preserves tick 13 and never aliases discarded slots to future inputs",
            history.WindowStart == 13 && history.LastStoredTick == 13 && history.TryGet(13, out int kept) && kept == 113 &&
            !history.TryGet(12, out _) && !history.TryGet(14, out _) && !history.TryCollect(13, 2, out _));
        var highTicks = new JoltLNInputBuffer<int>(4);
        highTicks.Store(uint.MaxValue - 1, 1);
        highTicks.Store(uint.MaxValue, 2);
        context.Check("input history accepts the last ticks before unsigned tick rollover",
            highTicks.WindowStart == uint.MaxValue - 1 && highTicks.LastStoredTick == uint.MaxValue &&
            highTicks.TryCollect(uint.MaxValue - 1, 2, out int[] finalTicks) && finalTicks.SequenceEqual([1, 2]));
        history.Store(19, 119);
        context.Check("sliding beyond a full ring discards all old inputs",
            history.WindowStart == 16 && history.LastStoredTick == 19 && !history.TryGet(18, out _) &&
            history.TryGet(19, out int newest) && newest == 119);
    }

    private static bool RejectInvalidSlices(byte[] states)
    {
        try
        {
            return !JoltLNMessage.TryReadHeader(null!, 0, 5, out _, out _, out _) &&
                !JoltLNMessage.TryReadHeader(states, -1, 5, out _, out _, out _) &&
                !JoltLNMessage.TryReadHeader(states, states.Length - 4, 5, out _, out _, out _) &&
                !JoltLNStateBatch.TryDecode(states, 0, states.Length + 1, out _, out _) &&
                !JoltLNInputPacket<int>.TryDecode(states, int.MaxValue, 5, out _, out _);
        }
        catch (ArgumentException)
        {
            return false;
        }
        catch (IndexOutOfRangeException)
        {
            return false;
        }
    }

    private static void CheckJolt2D(EgpTestContext context)
    {
        const uint highLayer = 1u << 31;
        context.Require(Engine.HasSingleton("JoltPhysicsServer2D"), "Jolt 2D server is active");
        var jolt = Engine.GetSingleton("JoltPhysicsServer2D");
        Rid space = PhysicsServer2D.SpaceCreate();
        Rid near = PhysicsServer2D.BodyCreate();
        Rid far = PhysicsServer2D.BodyCreate();
        using var shape = new RectangleShape2D { Size = new Vector2(2, 2) };
        try
        {
            PhysicsServer2D.BodySetMode(near, PhysicsServer2D.BodyMode.Static);
            PhysicsServer2D.BodySetMode(far, PhysicsServer2D.BodyMode.Static);
            PhysicsServer2D.BodyAddShape(near, shape.GetRid());
            PhysicsServer2D.BodyAddShape(far, shape.GetRid());
            PhysicsServer2D.BodySetState(near, PhysicsServer2D.BodyState.Transform, new Transform2D(0, new Vector2(3, 0)));
            PhysicsServer2D.BodySetState(far, PhysicsServer2D.BodyState.Transform, new Transform2D(0, new Vector2(9, 0)));
            PhysicsServer2D.BodySetCollisionLayer(near, 1);
            PhysicsServer2D.BodySetCollisionLayer(far, highLayer);
            PhysicsServer2D.BodySetSpace(near, space);
            PhysicsServer2D.BodySetSpace(far, space);
            context.Require(jolt.Call("space_step", space, 1f / 60f).AsBool(), "Jolt 2D query space steps");
            var state = PhysicsServer2D.SpaceGetDirectState(space);

            using var ray = PhysicsRayQueryParameters2D.Create(Vector2.Zero, new Vector2(12, 0), highLayer);
            using var hit = state.IntersectRay(ray);
            context.Check("Jolt 2D ray mask selects the far body", hit.Count > 0 && hit["rid"].AsRid() == far);
            ray.To = new Vector2(6, 0);
            using var clipped = state.IntersectRay(ray);
            context.Check("Jolt 2D clipped ray excludes the matching far body", clipped.Count == 0);

            using var sweep = new PhysicsShapeQueryParameters2D {
                Shape = shape, Motion = new Vector2(12, 0), CollisionMask = highLayer
            };
            context.Check("Jolt 2D shape sweep hits the far body", state.CastMotion(sweep) is [> 0f and < 1f, < 1f]);
            sweep.Motion = new Vector2(6, 0);
            context.Check("Jolt 2D clipped sweep excludes the far body", state.CastMotion(sweep) is [1f, 1f]);

            using var region = new RectangleShape2D { Size = new Vector2(12, 4) };
            using var overlap = new PhysicsShapeQueryParameters2D {
                Shape = region, Transform = new Transform2D(0, new Vector2(6, 0)), CollisionMask = 1 | highLayer
            };
            using var all = state.IntersectShape(overlap, 8);
            using var capped = state.IntersectShape(overlap, 1);
            context.Check("Jolt 2D honors the overlap result cap", all.Count == 2 && capped.Count == 1);

            PhysicsServer2D.BodySetCollisionLayer(near, highLayer);
            PhysicsServer2D.BodySetSpace(far, default);
            context.Require(jolt.Call("space_step", space, 1f / 60f).AsBool(), "Jolt 2D commits the query world changes");
            ray.To = new Vector2(12, 0);
            using var updated = state.IntersectRay(ray);
            context.Check("Jolt 2D ray sees layer changes and body removal", updated.Count > 0 && updated["rid"].AsRid() == near);
            overlap.CollisionMask = highLayer;
            using var remaining = state.IntersectShape(overlap, 8);
            context.Check("Jolt 2D removed body is absent from overlap results", remaining.Count == 1);
        }
        finally
        {
            PhysicsServer2D.FreeRid(near);
            PhysicsServer2D.FreeRid(far);
            PhysicsServer2D.FreeRid(space);
        }
    }

    private static void CheckJolt3D(EgpTestContext context)
    {
        context.Require(Engine.HasSingleton("JoltPhysicsServer3D"), "Jolt 3D server is active");
        var jolt = Engine.GetSingleton("JoltPhysicsServer3D");
        Rid space = PhysicsServer3D.SpaceCreate();
        Rid fixedBody = PhysicsServer3D.BodyCreate();
        Rid movingBody = PhysicsServer3D.BodyCreate();
        Rid terrain = PhysicsServer3D.BodyCreate();
        Rid mesh = PhysicsServer3D.BodyCreate();
        using var sphere = new SphereShape3D { Radius = 0.5f };
        using var region = new SphereShape3D { Radius = 2f };
        using var heightfield = new HeightMapShape3D { MapWidth = 4, MapDepth = 4, MapData = new float[16] };
        using var triangle = new ConcavePolygonShape3D { BackfaceCollision = true };
        triangle.SetFaces([new Vector3(-2, 0, -2), new Vector3(2, 0, -2), new Vector3(0, 0, 2)]);
        try
        {
            PhysicsServer3D.BodySetMode(fixedBody, PhysicsServer3D.BodyMode.Static);
            PhysicsServer3D.BodySetMode(terrain, PhysicsServer3D.BodyMode.Static);
            PhysicsServer3D.BodySetMode(mesh, PhysicsServer3D.BodyMode.Static);
            PhysicsServer3D.BodySetMode(movingBody, PhysicsServer3D.BodyMode.Rigid);
            PhysicsServer3D.BodySetParam(movingBody, PhysicsServer3D.BodyParameter.GravityScale, 0f);
            AddQueryBody(fixedBody, space, sphere, new Vector3(0, 0, -1), 1);
            AddQueryBody(movingBody, space, sphere, new Vector3(0, 0, 1), 2);
            AddQueryBody(terrain, space, heightfield, new Vector3(8, 0, 0), 4);
            AddQueryBody(mesh, space, triangle, new Vector3(16, 0, 0), 4);
            context.Require(jolt.Call("space_step", space, 1f / 60f).AsBool(), "Jolt 3D query space steps");
            var state = PhysicsServer3D.SpaceGetDirectState(space);

            using var overlap = new PhysicsShapeQueryParameters3D { Shape = region, CollisionMask = 3 };
            using var all = state.IntersectShape(overlap, 8);
            using var capped = state.IntersectShape(overlap, 1);
            context.Check("Jolt 3D overlap returns both bodies and honors the cap",
                all.Select(hit => hit["rid"].AsRid()).ToHashSet().SetEquals([fixedBody, movingBody]) && capped.Count == 1);
            overlap.CollisionMask = 1;
            using var staticLayer = state.IntersectShape(overlap, 8);
            context.Check("Jolt 3D layer filtering selects only the static body", staticLayer.Count == 1 &&
                staticLayer[0]["rid"].AsRid() == fixedBody);
            overlap.CollisionMask = 0;
            using var masked = state.IntersectShape(overlap, 8);
            context.Check("Jolt 3D zero-mask overlap selects neither body", masked.Count == 0);

            using var ray = PhysicsRayQueryParameters3D.Create(new Vector3(8.25f, 2, 0.125f), new Vector3(8.25f, -2, 0.125f), 4);
            using var heightHit = state.IntersectRay(ray);
            context.Check("Jolt 3D ray hits the flat heightfield", HitFlatSurface(heightHit, terrain));
            ray.From = new Vector3(16, 2, 0);
            ray.To = new Vector3(16, -2, 0);
            using var meshHit = state.IntersectRay(ray);
            context.Check("Jolt 3D ray hits the flat concave mesh", HitFlatSurface(meshHit, mesh));
            ray.From = new Vector3(32, 2, 0);
            ray.To = new Vector3(32, -2, 0);
            using var outside = state.IntersectRay(ray);
            context.Check("Jolt 3D ray misses a distant region", outside.Count == 0);

            PhysicsServer3D.BodySetSpace(terrain, default);
            PhysicsServer3D.BodySetSpace(mesh, default);
            context.Require(jolt.Call("space_step", space, 1f / 60f).AsBool(), "Jolt 3D commits terrain removal");
            ray.From = new Vector3(8.25f, 2, 0.125f);
            ray.To = new Vector3(8.25f, -2, 0.125f);
            using var removedHeight = state.IntersectRay(ray);
            ray.From = new Vector3(16, 2, 0);
            ray.To = new Vector3(16, -2, 0);
            using var removedMesh = state.IntersectRay(ray);
            context.Check("Jolt 3D removed terrain and mesh are absent from queries", removedHeight.Count == 0 && removedMesh.Count == 0);
        }
        finally
        {
            PhysicsServer3D.FreeRid(fixedBody);
            PhysicsServer3D.FreeRid(movingBody);
            PhysicsServer3D.FreeRid(terrain);
            PhysicsServer3D.FreeRid(mesh);
            PhysicsServer3D.FreeRid(space);
        }
    }

    private static void AddQueryBody(Rid body, Rid space, Shape3D shape, Vector3 at, uint layer)
    {
        PhysicsServer3D.BodyAddShape(body, shape.GetRid());
        PhysicsServer3D.BodySetCollisionLayer(body, layer);
        PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.Transform, new Transform3D(Basis.Identity, at));
        PhysicsServer3D.BodySetSpace(body, space);
    }

    private static bool HitFlatSurface(Godot.Collections.Dictionary hit, Rid body) =>
        hit.Count > 0 && hit["rid"].AsRid() == body && Mathf.Abs(hit["position"].AsVector3().Y) < 0.01f;
}
