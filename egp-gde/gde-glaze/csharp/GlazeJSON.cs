// C# wrapper for the gde_glaze GDExtension (GlazeJSON).
using Godot;
using System;

namespace Gde
{
    /// <summary>Converts between Variant values and JSON text through the Glaze library.</summary>
    public static class GlazeJSON
    {
        private const string ClassName = "GlazeJSON";

        /// <summary>Serialises a supported Variant to JSON text. Set <paramref name="prettify"/> for indented output.</summary>
        /// <exception cref="FormatException">The value cannot be represented by this codec.</exception>
        public static string Stringify(Variant value, bool prettify = false)
        {
            using var json = new GlazeJsonNative();
            using Variant result = json.Invoke("stringify", value, prettify);
            return result.AsString();
        }

        /// <summary>Parses JSON text into a Variant: objects become Dictionary, arrays Array.</summary>
        /// <exception cref="FormatException">The text is not valid JSON.</exception>
        public static Variant Parse(string json)
        {
            ArgumentNullException.ThrowIfNull(json);
            if (json.Contains('\0'))
                throw new FormatException("JSON text contains a raw NUL character.");
            using Variant input = json;
            using var instance = new GlazeJsonNative();
            return instance.Invoke("parse", input);
        }

        public static Variant ParseUtf8(byte[] json)
        {
            ArgumentNullException.ThrowIfNull(json);
            using Variant input = json;
            using var instance = new GlazeJsonNative();
            return instance.Invoke("parse_utf8", input);
        }

        public static Variant SelectPointer(string json, string pointer) => Query("select_pointer", json, pointer);
        public static Variant SelectJmesPath(string json, string expression) => Query("select_jmespath", json, expression);
        public static Variant ApplyPatch(string json, string patch) => Query("apply_patch", json, patch);
        public static Variant ApplyMergePatch(string json, string patch) => Query("apply_merge_patch", json, patch);

        public static byte[] EncodeJsonb(Variant value)
        {
            using var instance = new GlazeJsonNative();
            using Variant result = instance.Invoke("encode_jsonb", value);
            return result.AsByteArray();
        }

        public static Variant DecodeJsonb(byte[] bytes)
        {
            ArgumentNullException.ThrowIfNull(bytes);
            using Variant input = bytes;
            using var instance = new GlazeJsonNative();
            return instance.Invoke("decode_jsonb", input);
        }

        private static Variant Query(string method, string json, string argument)
        {
            ArgumentNullException.ThrowIfNull(json);
            ArgumentNullException.ThrowIfNull(argument);
            if (json.Contains('\0') || argument.Contains('\0'))
                throw new FormatException("Glaze JSON arguments contain a raw NUL character.");
            using Variant document = json;
            using Variant expression = argument;
            using var instance = new GlazeJsonNative();
            return instance.Invoke(method, document, expression);
        }

        /// <summary>True when the text is valid JSON.</summary>
        public static bool Validate(string json)
        {
            ArgumentNullException.ThrowIfNull(json);
            if (json.Contains('\0'))
                return false;
            using var instance = new GlazeJsonNative();
            return (Error)instance.Native.Call("validate", json).AsInt32() == Error.Ok;
        }

        private sealed class GlazeJsonNative : GdeObject
        {
            public GlazeJsonNative() : base(ClassName) { }

            public Variant Invoke(string method, params Variant[] arguments)
            {
                Variant result = Native.Call(method, arguments);
                using Variant error = Native.Call("get_last_error");
                string message = error.AsString();
                if (message.Length == 0)
                    return result;

                result.Dispose();
                throw new FormatException(message);
            }
        }
    }
}
