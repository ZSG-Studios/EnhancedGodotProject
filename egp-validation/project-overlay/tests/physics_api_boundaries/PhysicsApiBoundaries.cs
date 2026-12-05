#nullable enable

using System;
using System.Buffers.Binary;
using System.Linq;
using System.Threading.Tasks;
using Gde;
using Gde.BoxLN;
using Gde.Tests;
using Godot;
using Godot.Collections;

public partial class PhysicsApiBoundaries : Node
{
    public override void _Ready() => EgpTestHarness.RunReplicated(this, "physics-api-boundaries", Run);

    private static Task<string> Run(EgpTestContext context)
    {
        CheckBoxLN(context);
        CheckBox2D(context);
        CheckBox3D(context);
        return Task.FromResult("physics-api-boundaries:packets,history,tree,queries,heightfield");
    }

    private static void CheckBoxLN(EgpTestContext context)
    {
        const uint tick = 0xF2345678;
        var state = new BoxLNBodyState {
            NetId = 0xA1234567, PosX = 1f, PosY = -2f, PosZ = 3f,
            RotX = -4f, RotY = 5f, RotZ = -6f, RotW = 7f,
            VelX = -8f, VelY = 9f, VelZ = -10f, AngVelX = 11f, AngVelY = -12f, AngVelZ = 13f
        };
        byte[] states = BoxLNStateBatch.Encode(tick, [state, default]);
        context.Check("state packet has the fixed little-endian header, count and first state fields",
            states.Length == BoxLNMessage.HeaderSize + sizeof(int) + 2 * BoxLNBodyState.Size &&
            states.AsSpan(0, 17).SequenceEqual(new byte[] {
                2, 0x78, 0x56, 0x34, 0xF2, 2, 0, 0, 0, 0x67, 0x45, 0x23, 0xA1, 0, 0, 0x80, 0x3F
            }));
        byte[] embedded = [0xAA, 0xBA, .. states, 0xFF];
        context.Check("state decode observes offset and length, preserving every field and order",
            BoxLNStateBatch.TryDecode(embedded, 2, states.Length, out uint stateTick, out BoxLNBodyState[] decoded) &&
            stateTick == tick && decoded.Length == 2 && decoded[0].Equals(state) && decoded[1].Equals(default(BoxLNBodyState)));
        byte[] empty = BoxLNStateBatch.Encode(0, []);
        context.Check("zero-body state packet is valid",
            BoxLNStateBatch.TryDecode(empty, 0, empty.Length, out stateTick, out decoded) && stateTick == 0 && decoded.Length == 0);
        context.Check("truncated state packet leaves an empty output",
            !BoxLNStateBatch.TryDecode(embedded, 2, states.Length - 1, out _, out decoded) && decoded.Length == 0);

        int[] input = [-7, int.MinValue, 12];
        byte[] packet = BoxLNInputPacket<int>.Encode(tick, input);
        byte[] padded = [0xAA, .. packet, 0xBB];
        context.Check("input packet with a nonzero array offset returns every tick in order",
            BoxLNInputPacket<int>.TryDecode(padded, 1, packet.Length, out uint inputTick, out int[] decodedInput) &&
            inputTick == tick && decodedInput.SequenceEqual(input));
        context.Check("packet type mismatch cannot decode as either input or state",
            !BoxLNStateBatch.TryDecode(packet, 0, packet.Length, out _, out _) &&
            !BoxLNInputPacket<int>.TryDecode(states, 0, states.Length, out _, out _));
        BinaryPrimitives.WriteInt32LittleEndian(packet.AsSpan(BoxLNMessage.HeaderSize), int.MaxValue);
        context.Check("oversized declared input count fails before reading entries",
            !BoxLNInputPacket<int>.TryDecode(packet, 0, packet.Length, out _, out decodedInput) && decodedInput.Length == 0);
        context.Check("declared slices outside the backing array return false without throwing",
            RejectInvalidSlices(states));

        var clock = new BoxLNTickClock(64, 0.125);
        context.Check("two half ticks accrue exactly one step without consuming it",
            clock.Advance(1.0 / 128) == 0 && clock.Advance(1.0 / 128) == 1 && clock.CurrentTick == 0);
        clock.ConsumeTick();
        context.Check("clock consumes one tick and clamps a long frame", clock.CurrentTick == 1 && clock.Advance(2) == 8);
        clock.Advance(1.0 / 128);
        clock.Reset(94);
        context.Check("clock reset resets tick and accumulated fractional time",
            clock.CurrentTick == 94 && clock.Advance(1.0 / 128) == 0);

        var history = new BoxLNInputBuffer<int>(4);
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
        var highTicks = new BoxLNInputBuffer<int>(4);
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
            return !BoxLNMessage.TryReadHeader(null!, 0, 5, out _, out _, out _) &&
                !BoxLNMessage.TryReadHeader(states, -1, 5, out _, out _, out _) &&
                !BoxLNMessage.TryReadHeader(states, states.Length - 4, 5, out _, out _, out _) &&
                !BoxLNStateBatch.TryDecode(states, 0, states.Length + 1, out _, out _) &&
                !BoxLNInputPacket<int>.TryDecode(states, int.MaxValue, 5, out _, out _);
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

    private static void CheckBox2D(EgpTestContext context)
    {
        const long High = long.MinValue;
        const long Data = long.MinValue + 47;
        using var tree = new Box2DNativeDynamicTree();
        tree.Create(4);
        try
        {
            int near = tree.CreateProxy(new Rect2(2, -1, 1, 2), 1, 5);
            int far = tree.CreateProxy(new Rect2(8, -1, 1, 2), High, Data);
            context.Require(near >= 0 && far >= 0 && near != far, "Box2D tree creates two separate proxies");

            Vector2 travel = new(12, 0);
            Rect2 start = new(-0.5f, -0.5f, 1, 1);
            context.Check("Box2D ray mask and signed user data survive the wrapper",
                UniqueTreeHit(tree.CastRay(Vector2.Zero, travel, maskBits: High), far, Data));
            context.Check("Box2D box sweep mask hits the same proxy and preserves signed user data",
                UniqueTreeHit(tree.CastBox(start, travel, maskBits: High), far, Data));
            context.Check("Box2D clipped tree casts exclude an otherwise matching far proxy",
                TreeHitCount(tree.CastRay(Vector2.Zero, travel, 0.5f, High)) == 0 &&
                TreeHitCount(tree.CastBox(start, travel, 0.5f, High)) == 0);
            context.Check("Box2D broad-phase result cap stops each callback path",
                TreeHitCount(tree.CastRay(Vector2.Zero, travel, maxResults: 1)) == 1 &&
                TreeHitCount(tree.CastBox(start, travel, maxResults: 1)) == 1);
            tree.SetCategoryBits(near, High);
            tree.DestroyProxy(far);
            context.Check("Box2D category update and proxy destruction affect the next cast",
                UniqueTreeHit(tree.CastBox(start, travel, maskBits: High), near, 5));
        }
        finally
        {
            tree.Destroy();
        }
    }

    private static int TreeHitCount(Dictionary result)
    {
        using (result)
        using (var hits = result["hits"].AsGodotArray())
            return hits.Count;
    }

    private static bool UniqueTreeHit(Dictionary result, int proxy, long data)
    {
        using (result)
        using (var hits = result["hits"].AsGodotArray())
        {
            if (hits.Count != 1)
                return false;
            using var hit = hits[0].AsGodotDictionary();
            return hit["proxy_id"].AsInt32() == proxy && hit["user_data"].AsInt64() == data;
        }
    }

    private static void CheckBox3D(EgpTestContext context)
    {
        using var native = new Box3DNative();
        using var worldDef = native.DefaultWorldDef();
        using var shapeDef = native.DefaultShapeDef();
        using var sphere = new Dictionary { ["center"] = Vector3.Zero, ["radius"] = 0.5f };
        using var bodyDef = native.DefaultBodyDef();
        long world = native.CreateWorld(worldDef);
        context.Require(native.WorldIsValid(world), "Box3D overlap fixture owns a live world");
        try
        {
            bodyDef["type"] = 0;
            bodyDef["position"] = new Vector3(0, 0, -1);
            long fixedBody = native.CreateBody(world, bodyDef);
            bodyDef["type"] = 2;
            bodyDef["position"] = new Vector3(0, 0, 1);
            long movingBody = native.CreateBody(world, bodyDef);
            long fixedShape = native.CreateSphereShape(fixedBody, shapeDef, sphere);
            long movingShape = native.CreateSphereShape(movingBody, shapeDef, sphere);
            context.Require(native.ShapeIsValid(fixedShape) && native.ShapeIsValid(movingShape), "Box3D query controls have live shapes");
            using var filter = native.DefaultQueryFilter();
            Aabb region = new(-Vector3.One * 2, Vector3.One * 4);
            using var all = native.WorldOverlapAabb(world, region, filter, 8);
            using var onlyStatic = native.WorldOverlapAabbStatic(world, region, filter, 8);
            context.Check("Box3D AABB static query excludes the moving shape in the same region",
                all["shape_ids"].AsInt64Array().ToHashSet().SetEquals([fixedShape, movingShape]) &&
                onlyStatic["shape_ids"].AsInt64Array().SequenceEqual([fixedShape]));
            using var staticExact = native.WorldOverlapShapeStatic(world, Vector3.Zero, [Vector3.Zero], 2f, filter, 8);
            context.Check("Box3D static shape overlap returns only the static sphere",
                staticExact["shape_ids"].AsInt64Array().SequenceEqual([fixedShape]));
            filter["mask_bits"] = 0L;
            using var masked = native.WorldOverlapAabbStatic(world, region, filter, 8);
            context.Check("Box3D static overlap respects the query mask", masked["shape_ids"].AsInt64Array().Length == 0);
        }
        finally
        {
            native.DestroyWorld(world);
        }

        long terrain = native.CreateHeightField(new float[16], [], Vector3.One, 4, 4, -1f, 1f, false);
        context.Require(terrain != 0, "Box3D heightfield allocation succeeds");
        Aabb bounds = new(new Vector3(-1, -1, -1), new Vector3(6, 2, 6));
        try
        {
            using var all = ((Godot.Collections.Array)native.QueryHeightField(terrain, bounds, 64))!;
            using var capped = ((Godot.Collections.Array)native.QueryHeightField(terrain, bounds, 1))!;
            using var outside = ((Godot.Collections.Array)native.QueryHeightField(terrain, new Aabb(Vector3.One * 30, Vector3.One), 64))!;
            context.Check($"Box3D heightfield limits results and rejects a distant region ({all.Count} full, {capped.Count} capped, {outside.Count} distant)",
                all.Count == 18 && capped.Count == 1 && outside.Count == 0);
            context.Check("Box3D heightfield marshals unique triangle IDs and planar nondegenerate vertices",
                all.Select(TerrainTriangleId).Distinct().Count() == 18 && all.All(IsPlanarTriangle));
        }
        finally
        {
            native.DestroyHeightField(terrain);
        }
        using var destroyed = ((Godot.Collections.Array)native.QueryHeightField(terrain, bounds, 64))!;
        context.Check("Box3D released heightfield handle has no remaining query results", destroyed.Count == 0);
        CheckBox3DMesh(context, native);
    }

    private static void CheckBox3DMesh(EgpTestContext context, Box3DNative native)
    {
        long mesh = native.CreateGridMesh(4, 4, 1f, 1, false);
        context.Require(mesh != 0, "Box3D grid mesh allocation succeeds");
        Aabb region = new(-Vector3.One * 8, Vector3.One * 16);
        try
        {
            using var all = ((Godot.Collections.Array)native.QueryMesh(mesh, Vector3.One, region, 64))!;
            using var capped = ((Godot.Collections.Array)native.QueryMesh(mesh, Vector3.One, region, 1))!;
            context.Check("Box3D mesh cap preserves the underlying traversal result",
                all.Count > 1 && capped.Count == 1 && TerrainTriangleId(capped[0]) == TerrainTriangleId(all[0]));
        }
        finally
        {
            native.DestroyMesh(mesh);
        }
        using var released = ((Godot.Collections.Array)native.QueryMesh(mesh, Vector3.One, region, 64))!;
        context.Check("Box3D released mesh handle has no remaining query results", released.Count == 0);
    }

    private static int TerrainTriangleId(Variant value)
    {
        using (var triangle = value.AsGodotDictionary())
            return triangle["triangle_index"].AsInt32();
    }

    private static bool IsPlanarTriangle(Variant value)
    {
        using (var triangle = value.AsGodotDictionary())
        {
            Vector3 a = triangle["a"].AsVector3();
            Vector3 b = triangle["b"].AsVector3();
            Vector3 c = triangle["c"].AsVector3();
            return Mathf.Abs(a.Y) < 0.01f && Mathf.Abs(b.Y) < 0.01f && Mathf.Abs(c.Y) < 0.01f &&
                (b - a).Cross(c - a).LengthSquared() > 0.5f;
        }
    }
}
