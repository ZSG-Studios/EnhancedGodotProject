#nullable enable
using System;
using System.Linq;
using System.Threading.Tasks;
using Gde.Tests;
using Godot;

public partial class GlazeQueryLevel : Node
{
    private const string Document = """{"party":[{"hp":12},{"hp":20}],"a/b":{"~":9223372036854775807},"nullable":null,"keep":true}""";

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "glaze-query", context =>
    {
        if (!ClassDB.ClassExists("GlazeJSON"))
            context.Skip("GlazeJSON is unavailable.");

        using var codec = ClassDB.Instantiate("GlazeJSON").AsGodotObject();
        if (!codec.HasMethod("select_pointer"))
            context.Skip("The installed Glaze addon predates the JSON query methods.");

        using Variant escaped = codec.Call("select_pointer", Document, "/a~1b/~0");
        context.Check("pointer unescapes keys and preserves long.MaxValue", escaped.VariantType == Variant.Type.Int &&
            escaped.AsInt64() == long.MaxValue);
        using Variant nullValue = codec.Call("select_pointer", Document, "/nullable");
        context.Check("pointer can select a valid null", nullValue.VariantType == Variant.Type.Nil && Error(codec).Length == 0);
        using Variant invalidPointer = codec.Call("select_pointer", Document, "/a~2b");
        context.Check("invalid pointer escape produces an error", invalidPointer.VariantType == Variant.Type.Nil && Error(codec).Length > 0);
        using Variant missing = codec.Call("select_pointer", Document, "/party/2");
        context.Check("pointer reports a missing array index", missing.VariantType == Variant.Type.Nil && Error(codec).Length > 0);
        using Variant root = codec.Call("select_pointer", Document, "");
        context.Check("empty pointer selects root and clears the error", root.VariantType == Variant.Type.Dictionary && Error(codec).Length == 0);
        using Variant malformedDocument = codec.Call("select_pointer", """{"hp":12,"broken":}""", "/hp");
        context.Check("pointer verifies the rest of the document", malformedDocument.VariantType == Variant.Type.Nil && Error(codec).Length > 0);

        using Variant selected = codec.Call("select_jmespath", Document, "party[1].hp");
        context.Check("JMESPath indexes nested values", selected.VariantType == Variant.Type.Int && selected.AsInt64() == 20);
        using Variant invalidExpression = codec.Call("select_jmespath", Document, "party[");
        context.Check("JMESPath reports invalid expressions", invalidExpression.VariantType == Variant.Type.Nil && Error(codec).Length > 0);

        using Variant patched = codec.Call("apply_patch", Document,
            """[{"op":"test","path":"/party/0/hp","value":12},{"op":"replace","path":"/party/0/hp","value":9007199254740993},{"op":"remove","path":"/keep"}]""");
        context.Require(patched.VariantType == Variant.Type.Dictionary, $"JSON Patch applies all operations ({Error(codec)})");
        var patchResult = patched.AsGodotDictionary();
        using Variant actor = patchResult["party"].AsGodotArray()[0];
        context.Check("JSON Patch preserves large exact integers and removes keys", !patchResult.ContainsKey("keep") &&
            actor.AsGodotDictionary()["hp"].AsInt64() == 9_007_199_254_740_993);
        using Variant failedTest = codec.Call("apply_patch", Document,
            """[{"op":"test","path":"/keep","value":false},{"op":"replace","path":"/keep","value":null}]""");
        context.Check("JSON Patch rejects a failed test", failedTest.VariantType == Variant.Type.Nil && Error(codec).Length > 0);
        using Variant trailingPatch = codec.Call("apply_patch", Document, "[] false");
        context.Check("JSON Patch rejects trailing input", trailingPatch.VariantType == Variant.Type.Nil && Error(codec).Length > 0);

        using Variant merged = codec.Call("apply_merge_patch", Document, """{"a/b":{"added":"雪"},"keep":null,"party":[1]}""");
        context.Require(merged.VariantType == Variant.Type.Dictionary, $"JSON Merge Patch produces an object ({Error(codec)})");
        var mergeResult = merged.AsGodotDictionary();
        using Variant nested = mergeResult["a/b"];
        var nestedObject = nested.AsGodotDictionary();
        context.Check("Merge Patch recurses, removes keys and replaces arrays", !mergeResult.ContainsKey("keep") &&
            mergeResult["party"].AsGodotArray().Count == 1 && nestedObject["added"].AsString() == "雪" &&
            nestedObject["~"].AsInt64() == long.MaxValue);
        using Variant replacedRoot = codec.Call("apply_merge_patch", Document, "null");
        context.Check("Merge Patch can replace the document with null", replacedRoot.VariantType == Variant.Type.Nil && Error(codec).Length == 0);

        Type? wrapper = typeof(GlazeQueryLevel).Assembly.GetType("Gde.GlazeJSON");
        var method = wrapper?.GetMethod("SelectPointer");
        context.Require(method != null, "managed Glaze JSON query wrapper is installed");
        var select = method!.CreateDelegate<Func<string, string, Variant>>();
        using Variant managed = select(Document, "/party/0/hp");
        context.Check("managed wrapper returns the exact selected value", managed.AsInt64() == 12);
        try
        {
            using Variant result = select(Document, "/missing");
            context.Check("managed wrapper throws on query error", false);
        }
        catch (FormatException)
        {
            context.Check("managed wrapper throws on query error", true);
        }

        CheckJsonb(context, codec);
        return Task.FromResult("pointer|jmespath|patch|merge-patch|sqlite-jsonb");
    });

    private static void CheckJsonb(EgpTestContext context, GodotObject codec)
    {
        // Captured from SQLite 3.49.1 using SELECT hex(jsonb('[42,true,null]')).
        byte[] sqlite = Convert.FromHexString("5B2334320100");
        using Variant fixture = codec.Call("decode_jsonb", sqlite);
        context.Require(fixture.VariantType == Variant.Type.Array, $"Glaze reads SQLite JSONB ({Error(codec)})");
        var items = fixture.AsGodotArray();
        context.Check("SQLite JSONB preserves the integer, boolean and null", items.Count == 3 &&
            items[0].VariantType == Variant.Type.Int && items[0].AsInt64() == 42 &&
            items[1].AsBool() && items[2].VariantType == Variant.Type.Nil);

        using Variant original = new Godot.Collections.Array { long.MinValue, long.MaxValue, 1.0, "雪🚀" };
        using Variant encoded = codec.Call("encode_jsonb", original);
        byte[] bytes = encoded.AsByteArray();
        context.Require(bytes.Length > 1, $"Glaze writes JSONB ({Error(codec)})");
        using Variant roundTrip = codec.Call("decode_jsonb", bytes);
        context.Require(roundTrip.VariantType == Variant.Type.Array, $"JSONB round trip decodes ({Error(codec)})");
        var values = roundTrip.AsGodotArray();
        context.Check("JSONB preserves signed extremes, float kind, and UTF-8", values.Count == 4 &&
            values[0].AsInt64() == long.MinValue && values[1].AsInt64() == long.MaxValue &&
            values[2].VariantType == Variant.Type.Float && values[2].AsDouble() == 1.0 &&
            values[3].AsString() == "雪🚀");
        using Variant truncated = codec.Call("decode_jsonb", bytes[..^1]);
        context.Check("JSONB rejects truncation", truncated.VariantType == Variant.Type.Nil && Error(codec).Length > 0);
        using Variant trailing = codec.Call("decode_jsonb", bytes.Concat(sqlite).ToArray());
        context.Check("JSONB rejects trailing bytes", trailing.VariantType == Variant.Type.Nil && Error(codec).Length > 0);
    }

    private static string Error(GodotObject codec)
    {
        using Variant error = codec.Call("get_last_error");
        return error.AsString();
    }
}
