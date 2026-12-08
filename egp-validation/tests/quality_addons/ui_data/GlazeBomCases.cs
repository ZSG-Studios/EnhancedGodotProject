using System;
using Gde;
using Godot;
using Godot.Collections;

namespace EGP.Tests.QualityAddons;

// Called by the coordinator-owned quality-addons fixture registration.
public static class GlazeBomCases
{
    public static void Run(Action<string, bool> check)
    {
        const string text = "\uFEFFx";
        using Variant parsed = GlazeJSON.Parse("\"\\uFEFFx\"");
        check("Glaze JSON preserves decoded leading U+FEFF", parsed.AsString() == text);
        using Variant plain = GlazeJSON.Parse("\"plain\"");
        check("Glaze JSON plain-string control", plain.AsString() == "plain");
        using Variant empty = GlazeJSON.Parse("\"\"");
        check("Glaze JSON empty-string control", empty.AsString() == "");
        using Variant interior = GlazeJSON.Parse("\"x\\uFEFFy\"");
        check("Glaze JSON interior U+FEFF control", interior.AsString() == "x\uFEFFy");

        using Variant value = text;
        using Variant jsonRoundtrip = GlazeJSON.Parse(GlazeJSON.Stringify(value));
        using Variant jsonbRoundtrip = GlazeJSON.DecodeJsonb(GlazeJSON.EncodeJsonb(value));
        using Variant beveRoundtrip = GlazeBEVE.Decode(GlazeBEVE.Encode(value));
        check("Glaze JSON string U+FEFF roundtrip", jsonRoundtrip.AsString() == text);
        check("Glaze JSONB string U+FEFF roundtrip", jsonbRoundtrip.AsString() == text);
        check("Glaze BEVE string U+FEFF roundtrip", beveRoundtrip.AsString() == text);

        using var dictionary = new Dictionary { [text] = 1L, ["x"] = 2L };
        using Variant input = dictionary;
        using Variant jsonKeys = GlazeJSON.Parse(GlazeJSON.Stringify(input));
        using Variant jsonbKeys = GlazeJSON.DecodeJsonb(GlazeJSON.EncodeJsonb(input));
        using Variant beveKeys = GlazeBEVE.Decode(GlazeBEVE.Encode(input));
        CheckKeys("JSON", jsonKeys, text, check);
        CheckKeys("JSONB", jsonbKeys, text, check);
        CheckKeys("BEVE", beveKeys, text, check);
    }

    private static void CheckKeys(string format, Variant result, string key, Action<string, bool> check)
    {
        using var fields = result.AsGodotDictionary();
        check($"Glaze {format} preserves distinct leading U+FEFF keys", fields.Count == 2 &&
            fields.ContainsKey(key) && fields.ContainsKey("x") &&
            fields[key].AsInt64() == 1 && fields["x"].AsInt64() == 2);
    }
}
