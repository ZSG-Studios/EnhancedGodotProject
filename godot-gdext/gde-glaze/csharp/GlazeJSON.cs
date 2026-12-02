// C# wrapper for the gde_glaze GDExtension (GlazeJSON).
using Godot;
using System;

namespace Gde
{
    /// <summary>Converts between Variant values and JSON text through the Glaze library.</summary>
    public static class GlazeJSON
    {
        private const string ClassName = "GlazeJSON";

        /// <summary>Serialises any Variant to JSON text. Set <paramref name="prettify"/> for indented output.</summary>
        public static string Stringify(Variant value, bool prettify = false)
        {
            using var json = new GlazeJsonNative();
            return json.Native.Call("stringify", value, prettify).AsString();
        }

        /// <summary>Parses JSON text into a Variant: objects become Dictionary, arrays Array.</summary>
        /// <exception cref="FormatException">The text is not valid JSON.</exception>
        public static Variant Parse(string json)
        {
            using var instance = new GlazeJsonNative();
            Variant result = instance.Native.Call("parse", json);
            if (instance.LastError.Length > 0)
            {
                throw new FormatException(instance.LastError);
            }
            return result;
        }

        /// <summary>True when the text is valid JSON.</summary>
        public static bool Validate(string json)
        {
            using var instance = new GlazeJsonNative();
            return (Error)instance.Native.Call("validate", json).AsInt32() == Error.Ok;
        }

        private sealed class GlazeJsonNative : GdeObject
        {
            public GlazeJsonNative() : base(ClassName) { }

            public string LastError => Native.Call("get_last_error").AsString();
        }
    }
}
