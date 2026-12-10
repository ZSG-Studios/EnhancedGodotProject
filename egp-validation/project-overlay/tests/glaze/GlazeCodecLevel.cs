using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Gde.Tests;
using Godot;
using Dictionary = Godot.Collections.Dictionary;

public partial class GlazeCodecLevel : Node
{
    private const string NameText = "雪🚀\n";
    private const string VersionOneJson = """{"version":1,"id":-9223372036854775808,"max":9223372036854775807,"name":"\u96ea\ud83d\ude80\n","active":true,"optional":null}""";

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "glaze-codec", context =>
    {
        context.Require(ClassDB.ClassExists("GlazeBEVE") && ClassDB.ClassExists("GlazeJSON"), "Glaze addon classes are installed");

        using var json = ClassDB.Instantiate("GlazeJSON").AsGodotObject();
        using var beve = ClassDB.Instantiate("GlazeBEVE").AsGodotObject();
        using Variant parsed = json.Call("parse", VersionOneJson);
        context.Require(parsed.VariantType == Variant.Type.Dictionary, "version 1 JSON fixture parses");
        CheckSave(context, parsed.AsGodotDictionary(), "JSON");

        using Variant pretty = json.Call("stringify", parsed, true);
        context.Check("pretty JSON has line breaks", pretty.AsString().Contains('\n'));
        using Variant malformed = json.Call("parse", "{\"version\":}");
        context.Check("malformed JSON reports an error", malformed.VariantType == Variant.Type.Nil && LastError(json).Length > 0);
        using Variant trailingJson = json.Call("parse", "true false");
        context.Check("JSON extra document is rejected", trailingJson.VariantType == Variant.Type.Nil && LastError(json).Length > 0);
        using Variant outsideSignedRange = json.Call("parse", """{"id":[9223372036854775808]}""");
        context.Check("nested integer overflow reports an error", outsideSignedRange.VariantType == Variant.Type.Nil && LastError(json).Length > 0);
        using Variant validNull = json.Call("parse", "null");
        context.Check("valid null clears previous error", validNull.VariantType == Variant.Type.Nil && LastError(json).Length == 0);
        using Variant rawNull = json.Call("parse_utf8", "true\0false"u8.ToArray());
        context.Check("raw NUL byte is rejected", rawNull.VariantType == Variant.Type.Nil && LastError(json).Length > 0);
        using Variant invalidUtf8 = json.Call("parse_utf8", new byte[] { (byte)'"', 0xC0, 0xAF, (byte)'"' });
        context.Check("invalid UTF-8 is rejected", invalidUtf8.VariantType == Variant.Type.Nil && LastError(json).Length > 0);
        using Variant escapedNul = json.Call("parse", "\"an\\u0000b\"");
        context.Check("unrepresentable embedded NUL reports an error", escapedNul.VariantType == Variant.Type.Nil && LastError(json).Length > 0);

        using Variant encoded = beve.Call("encode", parsed);
        byte[] saved = encoded.AsByteArray();
        context.Require(saved.Length > 0 && LastError(beve).Length == 0, "BEVE encodes the version 1 fixture");
        using Variant decoded = beve.Call("decode", saved);
        context.Require(decoded.VariantType == Variant.Type.Dictionary, $"BEVE fixture decodes ({LastError(beve)})");
        CheckSave(context, decoded.AsGodotDictionary(), "BEVE");
        using Variant numericArray = new Godot.Collections.Array { 1L, 1.0, 0.25 };
        using Variant numericPayload = beve.Call("encode", numericArray);
        using Variant numericResult = beve.Call("decode", numericPayload.AsByteArray());
        context.Require(numericResult.VariantType == Variant.Type.Array, "BEVE generic numeric array");
        var numbers = numericResult.AsGodotArray();
        context.Check("BEVE retains scalar integer and floating-point types", numbers.Count == 3 &&
            numbers[0].VariantType == Variant.Type.Int && numbers[1].VariantType == Variant.Type.Float &&
            numbers[1].AsDouble() == 1.0 && numbers[2].AsDouble() == 0.25);
        using Variant encodedText = beve.Call("encode", "A");
        byte[] invalidBeveUtf8 = encodedText.AsByteArray();
        invalidBeveUtf8[^1] = 0xFF;
        using Variant malformedBeveText = beve.Call("decode", invalidBeveUtf8);
        context.Check("invalid UTF-8 in BEVE is rejected", malformedBeveText.VariantType == Variant.Type.Nil && LastError(beve).Length > 0);

        using Variant truncated = beve.Call("decode", saved[..^1]);
        context.Check("truncated BEVE is rejected", truncated.VariantType == Variant.Type.Nil && LastError(beve).Length > 0);
        using Variant trailing = beve.Call("decode", saved.Concat(saved).ToArray());
        context.Check("BEVE extra document is rejected", trailing.VariantType == Variant.Type.Nil && LastError(beve).Length > 0);
        using Variant empty = beve.Call("decode", Array.Empty<byte>());
        context.Check("empty BEVE is rejected", empty.VariantType == Variant.Type.Nil && LastError(beve).Length > 0);
        using Variant encodedNull = beve.Call("encode", default(Variant));
        using Variant decodedNull = beve.Call("decode", encodedNull.AsByteArray());
        context.Check("BEVE null clears previous error", decodedNull.VariantType == Variant.Type.Nil && LastError(beve).Length == 0);

        long[] values = [long.MinValue, -1, 0, 9_007_199_254_740_993, long.MaxValue];
        CheckPacked(context, beve, new byte[] { 0, 7, 255 }, v => v.AsByteArray().SequenceEqual(new byte[] { 0, 7, 255 }));
        CheckPacked(context, beve, new int[] { int.MinValue, 0, int.MaxValue }, v => v.AsInt32Array().SequenceEqual(new int[] { int.MinValue, 0, int.MaxValue }));
        CheckPacked(context, beve, values, v => v.AsInt64Array().SequenceEqual(values));
        CheckPacked(context, beve, new float[] { -0.5f, 0f, 1.25f }, v => v.AsFloat32Array().SequenceEqual(new float[] { -0.5f, 0f, 1.25f }));
        CheckPacked(context, beve, new double[] { -0.125, 0d, 1.25 }, v => v.AsFloat64Array().SequenceEqual(new double[] { -0.125, 0d, 1.25 }));
        CheckPacked(context, beve, Array.Empty<long>(), v => v.AsInt64Array().Length == 0);
        using Variant packed = beve.Call("encode_packed", values);
        using Variant wrongType = beve.Call("decode_packed", packed.AsByteArray(), (int)Variant.Type.PackedByteArray);
        context.Check("different packed element type is rejected", wrongType.VariantType == Variant.Type.Nil && LastError(beve).Length > 0);
        using Variant truncatedPacked = beve.Call("decode_packed", packed.AsByteArray()[..^1], (int)Variant.Type.PackedInt64Array);
        context.Check("truncated packed payload is rejected", truncatedPacked.VariantType == Variant.Type.Nil && LastError(beve).Length > 0);

        CheckFile(context, beve, saved);
        CheckManagedWrappers(context);
        return Task.FromResult("v1|signed64|utf8|packed5|single-document|file");
    });

    private static void CheckSave(EgpTestContext context, Dictionary save, string label)
    {
        context.Check($"{label} exact signed limits", save["id"].VariantType == Variant.Type.Int &&
            save["id"].AsInt64() == long.MinValue && save["max"].AsInt64() == long.MaxValue);
        context.Check($"{label} UTF-8 and escapes", save["name"].AsString() == NameText);
        context.Check($"{label} version, boolean and null", save["version"].AsInt64() == 1 &&
            save["active"].AsBool() && save["optional"].VariantType == Variant.Type.Nil);
    }

    private static void CheckPacked(EgpTestContext context, GodotObject beve, Variant input, Func<Variant, bool> matches)
    {
        using (input)
        using (Variant encoded = beve.Call("encode_packed", input))
        {
            byte[] bytes = encoded.AsByteArray();
            context.Require(bytes.Length > 0 && LastError(beve).Length == 0, $"{input.VariantType} encodes");
            using Variant decoded = beve.Call("decode_packed", bytes, (int)input.VariantType);
            context.Check($"{input.VariantType} typed round trip", decoded.VariantType == input.VariantType && matches(decoded));
        }
    }

    private static void CheckFile(EgpTestContext context, GodotObject beve, byte[] saved)
    {
        string path = Path.Combine(Path.GetTempPath(), $"egp-glaze-{Guid.NewGuid():N}.beve");
        try
        {
            using (var writer = Godot.FileAccess.Open(path, Godot.FileAccess.ModeFlags.Write))
            {
                context.Require(writer != null, "Godot FileAccess opens BEVE output");
                writer.Store32((uint)saved.Length);
                writer.StoreBuffer(saved);
            }

            using var reader = Godot.FileAccess.Open(path, Godot.FileAccess.ModeFlags.Read);
            context.Require(reader != null, "Godot FileAccess opens BEVE input");
            uint count = reader.Get32();
            context.Require(count == saved.Length, "version fixture frame length survives file I/O");
            using Variant restored = beve.Call("decode", reader.GetBuffer(count));
            context.Require(restored.VariantType == Variant.Type.Dictionary, "BEVE file frame decodes");
            CheckSave(context, restored.AsGodotDictionary(), "file");
        }
        finally
        {
            File.Delete(path);
        }
    }

    private static string LastError(GodotObject codec)
    {
        using Variant error = codec.Call("get_last_error");
        return error.AsString();
    }

    private static void CheckManagedWrappers(EgpTestContext context)
    {
        // The test project can compile with optional addons absent.
        Type beve = typeof(GlazeCodecLevel).Assembly.GetType("Gde.GlazeBEVE");
        Type json = typeof(GlazeCodecLevel).Assembly.GetType("Gde.GlazeJSON");
        context.Require(beve != null && json != null, "C# codec wrappers are installed");
        var encode = beve.GetMethod("Encode").CreateDelegate<Func<Variant, byte[]>>();
        var decode = beve.GetMethod("Decode").CreateDelegate<Func<byte[], Variant>>();
        var parseUtf8 = json.GetMethod("ParseUtf8").CreateDelegate<Func<byte[], Variant>>();
        using Variant text = parseUtf8("\"DWP\""u8.ToArray());
        using Variant result = decode(encode(text));
        context.Check("C# wrappers round trip JSON UTF-8 and BEVE", result.AsString() == "DWP");
        try
        {
            using Variant unused = decode([]);
            context.Check("C# wrapper throws on invalid BEVE", false);
        }
        catch (FormatException)
        {
            context.Check("C# wrapper throws on invalid BEVE", true);
        }
    }
}
