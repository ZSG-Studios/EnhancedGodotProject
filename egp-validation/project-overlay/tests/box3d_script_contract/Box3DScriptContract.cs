#nullable enable
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Gde;
using Gde.Tests;
using Godot;
using Array = Godot.Collections.Array;
using Dictionary = Godot.Collections.Dictionary;
using Planes = Godot.Collections.Array<Godot.Collections.Dictionary>;

public partial class Box3DScriptContract : Node
{
    private const long HighBit = long.MinValue;
    private const long LowBit = 4;
    private const long Both = HighBit | LowBit;

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "box3d-script-contract", RunContract);

    private static Task<string> RunContract(EgpTestContext context)
    {
        using var native = new Box3DNative();
        CheckWorldFilters(context, native);
        CheckTreeMasks(context);
        CheckNativePlaneClip(context, native);
        CheckCompoundRecovery(context, native);
        CheckRecordingRecovery(context, native);
        return Task.FromResult("box3d-script-contract:mask64,planes,recovery");
    }

    private static void CheckWorldFilters(EgpTestContext context, Box3DNative native)
    {
        using var worldDef = native.DefaultWorldDef();
        long world = native.CreateWorld(worldDef);
        context.Require(native.WorldIsValid(world), "64-bit native filters use an isolated live world");
        try
        {
            using var bodyDef = native.DefaultBodyDef();
            using var shapeDef = native.DefaultShapeDef();
            using var sphere = new Dictionary { ["radius"] = 0.5f };
            using var collision = native.DefaultFilter();
            collision["category_bits"] = Both;
            collision["mask_bits"] = HighBit;
            shapeDef["filter"] = collision;
            long body = native.CreateBody(world, bodyDef);
            long shape = native.CreateSphereShape(body, shapeDef, sphere);
            context.Require(native.ShapeIsValid(shape), "native shape accepts a mask containing bit 63");
            using var stored = native.ShapeGetFilter(shape);
            context.Check("ShapeGetFilter preserves bit 63 alongside another category and mask",
                stored["category_bits"].AsInt64() == Both && stored["mask_bits"].AsInt64() == HighBit);

            using var query = native.DefaultQueryFilter();
            query["category_bits"] = HighBit;
            query["mask_bits"] = HighBit;
            Vector3 start = Vector3.Up * 2f, down = Vector3.Down * 4f;
            using var selected = native.WorldCastRayClosest(world, start, down, query);
            context.Check("WorldCastRayClosest matches bit 63 in both filter directions",
                selected["hit"].AsBool() && selected["shape_id"].AsInt64() == shape);

            query["category_bits"] = LowBit;
            using var reciprocallyExcluded = native.WorldCastRayClosest(world, start, down, query);
            context.Check("WorldCastRayClosest rejects a query category absent from the shape mask",
                !reciprocallyExcluded["hit"].AsBool());
            stored["category_bits"] = LowBit;
            native.ShapeSetFilter(shape, stored, true);
            query["category_bits"] = HighBit;
            using var removed = native.WorldCastRayClosest(world, start, down, query);
            query["mask_bits"] = LowBit;
            using var switched = native.WorldCastRayClosest(world, start, down, query);
            context.Check("ShapeSetFilter removes the old bit 63 match and enables the low-bit query",
                !removed["hit"].AsBool() && switched["hit"].AsBool() && switched["shape_id"].AsInt64() == shape);
        }
        finally { native.DestroyWorld(world); }
    }

    private static void CheckTreeMasks(EgpTestContext context)
    {
        using var tree = new Box3DDynamicTree();
        context.Require(tree.Create(), "dynamic tree accepts composite signed 64-bit masks");
        try
        {
            var region = new Aabb(Vector3.Zero, Vector3.One * 2);
            int single = tree.CreateProxy(region, HighBit, 41);
            int composite = tree.CreateProxy(region, Both, 42);
            context.Require(single >= 0 && composite >= 0 && single != composite, "dynamic tree creates two 64-bit filter controls");
            context.Check("GetCategoryBits returns the original signed bit patterns",
                tree.GetCategoryBits(single) == HighBit && tree.GetCategoryBits(composite) == Both);
            context.Check("Query any-bit mode finds the high-bit-only and composite proxies", QueryIds(tree, region, Both, false).SetEquals([41L, 42L]));
            context.Check("Query all-bit mode requires both bits on the same proxy", QueryIds(tree, region, Both, true).SetEquals([42L]));
            context.Check("SetCategoryBits changes the live all-bit result after rebuilding",
                tree.SetCategoryBits(single, Both) && tree.GetCategoryBits(single) == Both &&
                tree.Rebuild() >= 0 && QueryIds(tree, region, Both, true).SetEquals([41L, 42L]));
        }
        finally { tree.Destroy(); }
    }

    private static System.Collections.Generic.HashSet<long> QueryIds(Box3DDynamicTree tree, Aabb region, long bits, bool all)
    {
        using var result = tree.Query(region, bits, all);
        using var hits = result["hits"].AsGodotArray();
        var ids = new System.Collections.Generic.HashSet<long>();
        foreach (Variant value in hits)
        {
            using var hit = value.AsGodotDictionary();
            ids.Add(hit["user_data"].AsInt64());
        }
        return ids;
    }

    private static void CheckNativePlaneClip(EgpTestContext context, Box3DNative native)
    {
        using var floor = new Dictionary { ["normal"] = Vector3.Up, ["offset"] = 0.2f, ["clip_velocity"] = true };
        using var wall = new Dictionary { ["plane"] = new Plane(Vector3.Right, 0.25f), ["clip_velocity"] = false };
        var planes = new Planes { floor, wall };
        Vector3 target = new(-2, -3, 4);
        context.Check("ClipVector leaves velocity unchanged when no plane has accumulated a push", native.ClipVector(target, planes) == target);
        using var solved = native.SolvePlanes(target, planes);
        Vector3 delta = solved["delta"].AsVector3();
        var updated = solved["planes"].AsGodotArray<Dictionary>();
        context.Require(updated.Count == 2, "SolvePlanes returns both updated plane dictionaries");
        using var updatedFloor = updated[0];
        using var updatedWall = updated[1];
        context.Check("SolvePlanes reports constrained delta, iteration count and positive plane pushes",
            delta.IsFinite() && delta.X is > 0.23f and <= 0.25f && delta.Y is > 0.18f and <= 0.2f &&
            Mathf.IsEqualApprox(delta.Z, target.Z) && solved["iteration_count"].AsInt32() is > 0 and <= 20 &&
            updatedFloor["push"].AsSingle() > 0f && updatedWall["push"].AsSingle() > 0f);
        Vector3 clipped = native.ClipVector(target, updated);
        context.Check("ClipVector removes inward velocity only for the enabled plane and preserves tangent motion",
            clipped.IsEqualApprox(new Vector3(-2, 0, 4)));
        Vector3 outward = new(-2, 3, 4);
        context.Check("ClipVector retains outward velocity on a solved clipping plane",
            native.ClipVector(outward, updated).IsEqualApprox(outward));
    }

    private static void CheckCompoundRecovery(EgpTestContext context, Box3DNative native)
    {
        using var left = new Dictionary { ["center"] = Vector3.Left, ["radius"] = 0.4f };
        using var right = new Dictionary { ["center"] = Vector3.Right, ["radius"] = 0.4f };
        using var spheres = new Array { left, right };
        using var def = new Dictionary { ["spheres"] = spheres };
        long original = native.CreateCompound(def);
        long rejected = 0, recovered = 0;
        context.Require(original != 0, "compound recovery starts with two valid children");
        try
        {
            byte[] bytes = native.SerializeCompound(original);
            context.Require(bytes.Length > 8, "compound recovery has a complete serialized resource");
            rejected = native.ValidateCompound(bytes[..8]);
            recovered = native.ValidateCompound(bytes);
            context.Check("ValidateCompound rejects the truncation and then returns a separate usable handle",
                rejected == 0 && recovered != 0 && recovered != original);
            using var info = native.GetCompoundInfo(recovered);
            context.Check("validated compound handle still reports both children and serializes the original bytes",
                info["valid"].AsBool() && info["sphere_count"].AsInt32() == 2 &&
                native.SerializeCompound(recovered).SequenceEqual(bytes));
        }
        finally
        {
            if (recovered != 0 && recovered != original) native.DestroyCompound(recovered);
            if (rejected != 0 && rejected != original && rejected != recovered) native.DestroyCompound(rejected);
            native.DestroyCompound(original);
        }
    }

    private static void CheckRecordingRecovery(EgpTestContext context, Box3DNative native)
    {
        using var worldDef = native.DefaultWorldDef();
        DirectoryInfo directory = Directory.CreateTempSubdirectory("egp-b3-contract-");
        string valid = Path.Combine(directory.FullName, "recording.bin");
        string missingParent = Path.Combine(directory.FullName, "absent", "recording.bin");
        long world = 0, recording = 0, loaded = 0;
        try
        {
            world = native.CreateWorld(worldDef);
            context.Require(native.WorldIsValid(world), "recording retry uses an isolated live world");
            recording = native.CreateRecording(2 * 1024 * 1024);
            context.Require(recording != 0 && native.WorldStartRecording(world, recording), "recording retry starts a live recording");
            native.WorldStep(world, 1f / 60f, 4);
            native.WorldStopRecording(world);
            byte[] bytes = native.RecordingGetData(recording);
            context.Require(bytes.Length > 8, "recording retry produced complete bytes");
            context.Check("SaveRecordingToFile rejects a missing parent without changing the live recording",
                !native.SaveRecordingToFile(recording, missingParent) && !File.Exists(missingParent) &&
                native.RecordingGetSize(recording) == bytes.Length && native.RecordingGetData(recording).SequenceEqual(bytes));
            context.Require(native.SaveRecordingToFile(recording, valid), "SaveRecordingToFile retries to a writable directory");
            loaded = native.LoadRecordingFromFile(valid);
            context.Require(loaded != 0, "LoadRecordingFromFile returns an owned retry handle");
            context.Check("the retry file reload preserves every recorded byte",
                native.RecordingGetData(loaded).SequenceEqual(bytes));
            context.Check("DestroyRecordingHandle invalidates its handle across the generated alias",
                native.DestroyRecordingHandle(loaded) && native.RecordingGetSize(loaded) == 0 &&
                !native.DestroyRecording(loaded) && native.RecordingGetData(recording).SequenceEqual(bytes));
        }
        finally
        {
            if (native.WorldIsValid(world)) native.DestroyWorld(world);
            if (loaded != 0) native.DestroyRecording(loaded);
            if (recording != 0) native.DestroyRecording(recording);
            File.Delete(valid);
            directory.Delete();
        }
    }
}
