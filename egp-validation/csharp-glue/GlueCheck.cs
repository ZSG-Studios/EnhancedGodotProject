using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using Godot;
using GArray = Godot.Collections.Array;
using GDictionary = Godot.Collections.Dictionary;

// Checks of GodotSharp's hand-written glue that need a running engine. Each check prints
// "EGP_GLUE PASS <name>" or "EGP_GLUE FAIL <name>: <reason>"; the run ends with
// "EGP_GLUE checks=<n> failed=<m>" and quits with exit code 0 only when every check passed.
public partial class GlueCheck : Node
{
    private const BindingFlags Private = BindingFlags.Instance | BindingFlags.NonPublic;

    private static readonly FieldInfo ArrayWeakField = typeof(GArray).GetField("_weakReferenceToSelf", Private)
        ?? throw new InvalidOperationException("Godot.Collections.Array has no _weakReferenceToSelf field");

    private static readonly FieldInfo DictionaryWeakField = typeof(GDictionary).GetField("_weakReferenceToSelf", Private)
        ?? throw new InvalidOperationException("Godot.Collections.Dictionary has no _weakReferenceToSelf field");

    private int _checks;
    private int _failed;

    public override void _Ready()
    {
        // Digests from RFC 1321 and FIPS 180 test vectors, and the widely published "quick brown fox" digests.
        Check("md5-empty", () => Equal("d41d8cd98f00b204e9800998ecf8427e", "".Md5Text()));
        Check("md5-abc", () => Equal("900150983cd24fb0d6963f7d28e17f72", "abc".Md5Text()));
        Check("md5-fox", () => Equal("9e107d9d372bb6826bd81d3542a419d6", "The quick brown fox jumps over the lazy dog".Md5Text()));
        Check("md5-buffer", () => Bytes("900150983cd24fb0d6963f7d28e17f72", "abc".Md5Buffer()));
        Check("sha1-empty", () => Equal("da39a3ee5e6b4b0d3255bfef95601890afd80709", "".Sha1Text()));
        Check("sha1-abc", () => Equal("a9993e364706816aba3e25717850c26c9cd0d89d", "abc".Sha1Text()));
        Check("sha1-fox", () => Equal("2fd4e1c67a2d28fced849ee1bb76e7391b93eb12", "The quick brown fox jumps over the lazy dog".Sha1Text()));
        Check("sha1-buffer", () => Bytes("a9993e364706816aba3e25717850c26c9cd0d89d", "abc".Sha1Buffer()));

        CultureInfo original = CultureInfo.CurrentCulture;
        try
        {
            foreach (string name in new[] { "en-US", "tr-TR" })
            {
                // Each check sets its culture first; a culture that cannot be created fails the check.
                Check($"casecmp-engine-{name}", () =>
                {
                    UseCulture(name);
                    // By code point: 'a' (U+0061) sorts after 'B' (U+0042); a culture comparison puts "a" first.
                    Equal(1, "a".CasecmpTo("B"));
                    Equal(-1, "B".CasecmpTo("a"));
                    Equal(0, "abc".CasecmpTo("abc"));
                    Equal(-1, "ab".CasecmpTo("abc"));
                    Equal(1, "z".CasecmpTo("a"));
                    // U+10000 is above U+FFFD as a code point, though its first UTF-16 unit (U+D800) is below it.
                    Equal(1, "\U00010000".CasecmpTo("�"));
                    Equal(-1, "�".CasecmpTo("\U00010000"));
                });
                Check($"nocasecmp-engine-{name}", () =>
                {
                    UseCulture(name);
                    Equal(-1, "a".NocasecmpTo("B"));
                    Equal(0, "ABC".NocasecmpTo("abc"));
                    Equal(1, "z".NocasecmpTo("A"));
                    // The engine's case table, whatever the culture: the Turkish culture would upper-case 'i' to U+0130.
                    Equal(0, "i".NocasecmpTo("I"));
                    Equal(0, "ı".NocasecmpTo("I"));
                    Equal(0, "ſ".NocasecmpTo("S"));
                    Equal(0, "\U00010428".NocasecmpTo("\U00010400"));
                    Equal(1, "\U00010000".NocasecmpTo("�"));
                });
                Check($"compareto-culture-{name}", () =>
                {
                    CultureInfo culture = UseCulture(name);
                    // The obsolete CompareTo keeps Godot's culture comparison; reflection calls it without CS0618.
                    Equal(-1, Math.Sign(ObsoleteCompareTo("a", "B", true)));
                    Equal(0, ObsoleteCompareTo("abc", "ABC", false));
                    Equal(Math.Sign(culture.CompareInfo.Compare("a", "B", CompareOptions.None)),
                        Math.Sign(ObsoleteCompareTo("a", "B", true)));
                });
            }
        }
        finally
        {
            CultureInfo.CurrentCulture = original;
        }

        Check("array-typed-dispose-wrapped", () =>
        {
            var untyped = new GArray();
            var typed = new Godot.Collections.Array<int>(untyped) { 1, 2, 3 };
            using Variant other = Variant.From(typed);
            Equal(true, ArrayWeakField.GetValue(untyped) is not null);
            typed.Dispose();
            Equal(0, untyped.Count);
            Equal(true, ArrayWeakField.GetValue(untyped) is null);
            // The Variant holds its own reference, so the native array outlives the disposed wrapper.
            using GArray kept = other.AsGodotArray();
            Equal(3, kept.Count);
        });
        Check("array-typed-dispose-converted", () =>
        {
            var typed = new Godot.Collections.Array<string> { "x" };
            GArray untyped = (GArray)typed;
            typed.Dispose();
            Equal(0, untyped.Count);
            Equal(true, ArrayWeakField.GetValue(untyped) is null);
        });
        Check("array-typed-using-twice", () =>
        {
            GArray untyped;
            using (var typed = new Godot.Collections.Array<int> { 7 })
            {
                untyped = (GArray)typed;
                Equal(1, typed.Count);
                typed.Dispose();
            }
            Equal(0, untyped.Count);
        });
        Check("dictionary-typed-dispose-wrapped", () =>
        {
            var untyped = new GDictionary();
            var typed = new Godot.Collections.Dictionary<string, int>(untyped) { ["a"] = 1, ["b"] = 2 };
            using Variant other = Variant.From(typed);
            Equal(true, DictionaryWeakField.GetValue(untyped) is not null);
            typed.Dispose();
            Equal(true, DictionaryWeakField.GetValue(untyped) is null);
            using GDictionary kept = other.AsGodotDictionary();
            Equal(2, kept.Count);
        });
        Check("dictionary-typed-dispose-converted", () =>
        {
            var typed = new Godot.Collections.Dictionary<int, int> { [1] = 2 };
            GDictionary untyped = (GDictionary)typed;
            typed.Dispose();
            Equal(true, DictionaryWeakField.GetValue(untyped) is null);
        });
        Check("dictionary-typed-using-twice", () =>
        {
            GDictionary untyped;
            using (var typed = new Godot.Collections.Dictionary<int, int> { [3] = 4 })
            {
                untyped = (GDictionary)typed;
                Equal(1, typed.Count);
                typed.Dispose();
            }
            Equal(true, DictionaryWeakField.GetValue(untyped) is null);
        });
        Check("dictionary-derived-dispose", () =>
        {
            var derived = new DerivedDictionary { [5] = 6 };
            GDictionary untyped = (GDictionary)derived;
            derived.Dispose();
            Equal(true, derived.DisposedWith == true);
            Equal(true, DictionaryWeakField.GetValue(untyped) is null);
        });

        GD.Print($"EGP_GLUE checks={_checks} failed={_failed}");
        GetTree().Quit(_failed == 0 ? 0 : 1);
    }

    private sealed class DerivedDictionary : Godot.Collections.Dictionary<int, int>
    {
        public bool? DisposedWith { get; private set; }

        protected override void Dispose(bool disposing)
        {
            DisposedWith = disposing;
            base.Dispose(disposing);
        }
    }

    // Makes the named culture current; throws, failing the check, when the runtime cannot provide it.
    private static CultureInfo UseCulture(string name)
    {
        if (AppContext.TryGetSwitch("System.Globalization.Invariant", out bool invariant) && invariant)
            throw new InvalidOperationException($"invariant globalization is on, so culture {name} has no data of its own");
        CultureInfo culture = CultureInfo.GetCultureInfo(name);
        Equal(name, culture.Name);
        CultureInfo.CurrentCulture = culture;
        GD.Print($"EGP_GLUE culture {name}");
        return culture;
    }

    private static readonly MethodInfo CompareToMethod = typeof(StringExtensions).GetMethod(
            "CompareTo", BindingFlags.Public | BindingFlags.Static, new[] { typeof(string), typeof(string), typeof(bool) })
        ?? throw new InvalidOperationException("StringExtensions.CompareTo(string, string, bool) is missing");

    private static int ObsoleteCompareTo(string instance, string to, bool caseSensitive) =>
        (int)CompareToMethod.Invoke(null, new object[] { instance, to, caseSensitive })!;

    private void Check(string name, Action body)
    {
        _checks++;
        try
        {
            body();
            GD.Print($"EGP_GLUE PASS {name}");
        }
        catch (Exception e)
        {
            _failed++;
            GD.Print($"EGP_GLUE FAIL {name}: {e.GetType().Name}: {e.Message}");
        }
    }

    private static void Equal<T>(T expected, T actual)
    {
        if (!EqualityComparer<T>.Default.Equals(expected, actual))
            throw new InvalidOperationException($"expected {expected}, got {actual}");
    }

    private static void Bytes(string expectedHex, byte[] actual)
    {
        Equal(expectedHex.Length / 2, actual.Length);
        Equal(expectedHex, actual.HexEncode());
    }
}
