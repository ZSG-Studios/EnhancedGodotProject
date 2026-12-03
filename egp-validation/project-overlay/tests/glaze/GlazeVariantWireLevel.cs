#nullable enable
using System;
using System.Linq;
using System.Threading.Tasks;
using Gde.Tests;
using Godot;
using Array = Godot.Collections.Array;
using Dictionary = Godot.Collections.Dictionary;

public partial class GlazeVariantWireLevel : Node
{
    public override void _Ready() => EgpTestHarness.Run(this, "glaze-variant-wire", Run);

    private static Task Run(EgpTestContext context)
    {
        context.Require(context.Role == EgpTestRole.Local, "variant wire fixture runs without a transport");
        context.Require(ClassDB.ClassExists("GlazeJSON") && ClassDB.ClassExists("GlazeBEVE"),
            "GlazeJSON and GlazeBEVE are installed");

        CheckFormats(context, "Vector2", new Vector2(1.25f, -2.5f), new Array { 1.25, -2.5 });
        CheckFormats(context, "Vector2i", new Vector2I(int.MinValue, int.MaxValue),
            new Array { int.MinValue, int.MaxValue });
        CheckFormats(context, "Vector3", new Vector3(1.25f, -2.5f, 3.75f), new Array { 1.25, -2.5, 3.75 });
        CheckFormats(context, "Vector3i", new Vector3I(int.MinValue, 4, int.MaxValue),
            new Array { int.MinValue, 4, int.MaxValue });
        CheckFormats(context, "Vector4", new Vector4(1.25f, -2.5f, 3.75f, -4.125f),
            new Array { 1.25, -2.5, 3.75, -4.125 });
        CheckFormats(context, "Vector4i", new Vector4I(int.MinValue, 4, -5, int.MaxValue),
            new Array { int.MinValue, 4, -5, int.MaxValue });
        CheckFormats(context, "Rect2", new Rect2(-1.25f, 2.5f, 3.75f, 4.125f),
            new Array { -1.25, 2.5, 3.75, 4.125 });
        CheckFormats(context, "Rect2i", new Rect2I(-8, 9, 10, 11), new Array { -8, 9, 10, 11 });
        CheckFormats(context, "packed Vector2", Variant.From(new Vector2[] { new(1.25f, -2.5f), new(-3.75f, 4.125f) }),
            new Array { new Array { 1.25, -2.5 }, new Array { -3.75, 4.125 } });
        CheckFormats(context, "packed Vector3", Variant.From(new Vector3[] { new(1.25f, 2.5f, -3.75f) }),
            new Array { new Array { 1.25, 2.5, -3.75 } });
        CheckFormats(context, "packed Vector4", Variant.From(new Vector4[] { new(1.25f, 2.5f, -3.75f, 4.125f) }),
            new Array { new Array { 1.25, 2.5, -3.75, 4.125 } });
        CheckFormats(context, "empty packed vectors", Variant.From(System.Array.Empty<Vector3>()), new Array());
        CheckFormats(context, "packed 64-bit integers", Variant.From(new[] { long.MinValue, 9007199254740993L, long.MaxValue }),
            new Array { long.MinValue, 9007199254740993L, long.MaxValue });
        var color = new Color(0.25f, 0.5f, 0.75f, 1);
        CheckFormats(context, "packed colors", Variant.From(new[] { color }),
            new Array { Variant.From(color).ToString() });
        CheckUnsupported(context);
        CheckValidation(context);
        CheckManagedQueries(context);
        CheckManagedPacked(context);
        return Task.CompletedTask;
    }

    private static void CheckFormats(EgpTestContext context, string label, Variant input, Array expected)
    {
        var nested = new Dictionary { ["value"] = input };
        Variant json = Gde.GlazeJSON.Parse(Gde.GlazeJSON.Stringify(nested));
        context.Check($"JSON preserves {label} components and numeric kinds", Matches(json.AsGodotDictionary()["value"], expected));
        Variant jsonb = Gde.GlazeJSON.DecodeJsonb(Gde.GlazeJSON.EncodeJsonb(nested));
        context.Check($"JSONB preserves {label} components and numeric kinds", Matches(jsonb.AsGodotDictionary()["value"], expected));
        Variant beve = Gde.GlazeBEVE.Decode(Gde.GlazeBEVE.Encode(nested));
        context.Check($"BEVE preserves {label} components and numeric kinds", Matches(beve.AsGodotDictionary()["value"], expected));
    }

    private static bool Matches(Variant actual, Variant expected)
    {
        if (actual.VariantType != expected.VariantType)
            return false;
        if (expected.VariantType != Variant.Type.Array)
            return expected.VariantType switch
            {
                Variant.Type.Int => actual.AsInt64() == expected.AsInt64(),
                Variant.Type.Float => actual.AsDouble() == expected.AsDouble(),
                Variant.Type.String => actual.AsString() == expected.AsString(),
                _ => false,
            };
        Array actualItems = actual.AsGodotArray(), expectedItems = expected.AsGodotArray();
        if (actualItems.Count != expectedItems.Count)
            return false;
        for (int i = 0; i < actualItems.Count; i++)
            if (!Matches(actualItems[i], expectedItems[i]))
                return false;
        return true;
    }

    private static void CheckUnsupported(EgpTestContext context)
    {
        using var json = ClassDB.Instantiate("GlazeJSON").AsGodotObject();
        using var beve = ClassDB.Instantiate("GlazeBEVE").AsGodotObject();
        using var resource = new Resource();
        var nested = new Dictionary { ["value"] = resource };
        CheckRejection(context, json, "stringify", nested,
            () => Gde.GlazeJSON.Stringify(nested), "Object");
        CheckRejection(context, json, "encode_jsonb", nested,
            () => Gde.GlazeJSON.EncodeJsonb(nested), "Object");
        CheckRejection(context, beve, "encode", nested,
            () => Gde.GlazeBEVE.Encode(nested), "Object");
        var quaternion = new Quaternion(0, 0, 0, 1);
        CheckRejection(context, json, "stringify", quaternion,
            () => Gde.GlazeJSON.Stringify(quaternion), "Quaternion");
        CheckRejection(context, json, "encode_jsonb", quaternion,
            () => Gde.GlazeJSON.EncodeJsonb(quaternion), "Quaternion");
        CheckRejection(context, beve, "encode", quaternion,
            () => Gde.GlazeBEVE.Encode(quaternion), "Quaternion");
        context.Check("successful encodes clear diagnostics after rejection",
            json.Call("stringify", 1, false).AsString() == "1" &&
            json.Call("get_last_error").AsString().Length == 0 &&
            beve.Call("encode", 1).AsByteArray().Length != 0 &&
            beve.Call("get_last_error").AsString().Length == 0);
    }

    private static void CheckRejection(EgpTestContext context, GodotObject codec, string method,
        Variant value, Action managed, string type)
    {
        const string prefix = "Unsupported Godot Variant type: ";
        bool text = method == "stringify";
        Variant encoded = text ? codec.Call(method, value, false) : codec.Call(method, value);
        bool empty = text ? encoded.AsString().Length == 0 : encoded.AsByteArray().Length == 0;
        string expected = prefix + type + ".";
        context.Check($"{method} rejects {type} in native code with an explicit diagnostic",
            empty && codec.Call("get_last_error").AsString() == expected);
        try
        {
            managed();
            context.Check($"{method} C# wrapper surfaces the rejected {type}", false);
        }
        catch (FormatException error)
        {
            context.Check($"{method} C# wrapper surfaces the rejected {type}", error.Message == expected);
        }
    }

    private static void CheckValidation(EgpTestContext context)
    {
        const string valid = """{"items":[1,true,null,"雪"]}""";
        const string malformed = """{"items":[1,]}""";
        using var json = ClassDB.Instantiate("GlazeJSON").AsGodotObject();
        context.Check("native validate accepts one complete JSON document",
            (Error)json.Call("validate", valid).AsInt32() == Error.Ok);
        context.Check("native validate returns ParseError and sets a diagnostic for malformed JSON",
            (Error)json.Call("validate", malformed).AsInt32() == Error.ParseError &&
            json.Call("get_last_error").AsString().Length != 0);
        context.Check("native validate accepts null and clears the previous diagnostic",
            (Error)json.Call("validate", "null").AsInt32() == Error.Ok &&
            json.Call("get_last_error").AsString().Length == 0);
        context.Check("managed Validate returns true for valid JSON", Gde.GlazeJSON.Validate(valid));
        context.Check("managed Validate returns false for malformed JSON", !Gde.GlazeJSON.Validate(malformed));
    }

    private static void CheckManagedQueries(EgpTestContext context)
    {
        const string document = """{"rows":[{"id":7},{"id":9007199254740993}],"remove":true,"nested":{"keep":5}}""";
        using Variant selected = Gde.GlazeJSON.SelectJmesPath(document, "rows[1].id");
        context.Check("managed SelectJmesPath returns the exact selected Int64",
            selected.VariantType == Variant.Type.Int && selected.AsInt64() == 9_007_199_254_740_993);
        context.Check("managed SelectJmesPath throws FormatException for an invalid expression",
            Rejects(() => Gde.GlazeJSON.SelectJmesPath(document, "rows[")));

        using Variant patched = Gde.GlazeJSON.ApplyPatch(document,
            """[{"op":"replace","path":"/rows/0/id","value":23},{"op":"remove","path":"/remove"}]""");
        var patchResult = patched.AsGodotDictionary();
        context.Check("managed ApplyPatch replaces the nested value and removes the requested key",
            !patchResult.ContainsKey("remove") &&
            patchResult["rows"].AsGodotArray()[0].AsGodotDictionary()["id"].AsInt64() == 23);
        context.Check("managed ApplyPatch throws FormatException for a failed test operation",
            Rejects(() => Gde.GlazeJSON.ApplyPatch(document, """[{"op":"test","path":"/remove","value":false}]""")));

        using Variant merged = Gde.GlazeJSON.ApplyMergePatch(document, """{"nested":{"add":"雪"},"remove":null}""");
        var mergeResult = merged.AsGodotDictionary();
        var nested = mergeResult["nested"].AsGodotDictionary();
        context.Check("managed ApplyMergePatch merges nested keys and removes a null-valued key",
            !mergeResult.ContainsKey("remove") && nested["keep"].AsInt64() == 5 && nested["add"].AsString() == "雪");
        context.Check("managed ApplyMergePatch throws FormatException for malformed patch JSON",
            Rejects(() => Gde.GlazeJSON.ApplyMergePatch(document, """{"nested":}""")));
    }

    private static void CheckManagedPacked(EgpTestContext context)
    {
        long[] values = [long.MinValue, 9_007_199_254_740_993, long.MaxValue];
        using Variant input = Variant.From(values);
        using var codec = ClassDB.Instantiate("GlazeBEVE").AsGodotObject();
        byte[] managedBytes = Gde.GlazeBEVE.EncodePacked(input);
        using Variant nativeDecoded = codec.Call("decode_packed", managedBytes, (int)Variant.Type.PackedInt64Array);
        context.Check("managed EncodePacked emits native-readable PackedInt64Array data with exact values",
            nativeDecoded.VariantType == Variant.Type.PackedInt64Array && nativeDecoded.AsInt64Array().SequenceEqual(values));
        context.Check("managed EncodePacked throws FormatException for an unpacked array",
            Rejects(() =>
            {
                using Variant unpacked = new Array { 1L, 2L };
                Gde.GlazeBEVE.EncodePacked(unpacked);
                return default;
            }, "Expected a packed numeric array."));

        using Variant nativeEncoded = codec.Call("encode_packed", input);
        byte[] nativeBytes = nativeEncoded.AsByteArray();
        using Variant managedDecoded = Gde.GlazeBEVE.DecodePacked(nativeBytes, Variant.Type.PackedInt64Array);
        context.Check("managed DecodePacked reads native PackedInt64Array data with exact values",
            managedDecoded.VariantType == Variant.Type.PackedInt64Array && managedDecoded.AsInt64Array().SequenceEqual(values));
        context.Check("managed DecodePacked throws FormatException for a mismatched element type",
            Rejects(() => Gde.GlazeBEVE.DecodePacked(nativeBytes, Variant.Type.PackedByteArray)));
        context.Check("managed DecodePacked throws FormatException for a truncated payload",
            Rejects(() => Gde.GlazeBEVE.DecodePacked(nativeBytes[..^1], Variant.Type.PackedInt64Array)));
    }

    private static bool Rejects(Func<Variant> operation, string? expected = null)
    {
        try
        {
            using Variant result = operation();
            return false;
        }
        catch (FormatException error)
        {
            return expected is null ? error.Message.Length != 0 : error.Message == expected;
        }
    }
}
