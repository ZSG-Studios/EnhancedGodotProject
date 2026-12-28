namespace Godot.NativeInterop
{
    /// <summary>
    /// Value-returning forms of native glue calls that otherwise write to an <see langword="out"/> parameter.
    /// </summary>
    public static partial class NativeFuncs
    {
        /// <summary>
        /// Returns a copy of <paramref name="src"/>. Values stored inline (Nil, bool, int, float, vectors, rects, Plane, Quaternion, Color, RID) are copied directly; other types go through the native copy. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotVariant VariantNewCopy(scoped in GodotVariant src)
        {
            switch (src.Type)
            {
                case Variant.Type.Nil:
                    return default;
                case Variant.Type.Bool:
                    return new GodotVariant() { Bool = src.Bool, Type = Variant.Type.Bool };
                case Variant.Type.Int:
                    return new GodotVariant() { IntValue = src.IntValue, Type = Variant.Type.Int };
                case Variant.Type.Float:
                    return new GodotVariant() { FloatValue = src.FloatValue, Type = Variant.Type.Float };
                case Variant.Type.Vector2:
                    return new GodotVariant() { Vector2 = src.Vector2, Type = Variant.Type.Vector2 };
                case Variant.Type.Vector2I:
                    return new GodotVariant() { Vector2I = src.Vector2I, Type = Variant.Type.Vector2I };
                case Variant.Type.Rect2:
                    return new GodotVariant() { Rect2 = src.Rect2, Type = Variant.Type.Rect2 };
                case Variant.Type.Rect2I:
                    return new GodotVariant() { Rect2I = src.Rect2I, Type = Variant.Type.Rect2I };
                case Variant.Type.Vector3:
                    return new GodotVariant() { Vector3 = src.Vector3, Type = Variant.Type.Vector3 };
                case Variant.Type.Vector3I:
                    return new GodotVariant() { Vector3I = src.Vector3I, Type = Variant.Type.Vector3I };
                case Variant.Type.Vector4:
                    return new GodotVariant() { Vector4 = src.Vector4, Type = Variant.Type.Vector4 };
                case Variant.Type.Vector4I:
                    return new GodotVariant() { Vector4I = src.Vector4I, Type = Variant.Type.Vector4I };
                case Variant.Type.Plane:
                    return new GodotVariant() { Plane = src.Plane, Type = Variant.Type.Plane };
                case Variant.Type.Quaternion:
                    return new GodotVariant() { Quaternion = src.Quaternion, Type = Variant.Type.Quaternion };
                case Variant.Type.Color:
                    return new GodotVariant() { Color = src.Color, Type = Variant.Type.Color };
                case Variant.Type.Rid:
                    return new GodotVariant() { Rid = src.Rid, Type = Variant.Type.Rid };
            }

            VariantNewCopy(out GodotVariant ret, src);
            return ret;
        }

        /// <summary>
        /// Returns a native StringName that refers to the same name as <paramref name="src"/>; an empty name gives an empty result without a native call. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotStringName StringNameNewCopy(scoped in GodotStringName src)
        {
            if (src.IsEmpty)
                return default;
            StringNameNewCopy(out GodotStringName ret, src);
            return ret;
        }

        /// <summary>
        /// Returns a copy of the native NodePath <paramref name="src"/>; an empty path gives an empty result without a native call. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotNodePath NodePathNewCopy(scoped in GodotNodePath src)
        {
            if (src.IsEmpty)
                return default;
            NodePathNewCopy(out GodotNodePath ret, src);
            return ret;
        }

        /// <summary>
        /// Returns a new empty native Array. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotArray ArrayNew()
        {
            ArrayNew(out GodotArray ret);
            return ret;
        }

        /// <summary>
        /// Returns a native Array that refers to the same array as <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotArray ArrayNewCopy(scoped in GodotArray src)
        {
            ArrayNewCopy(out GodotArray ret, src);
            return ret;
        }

        /// <summary>
        /// Returns a new empty native Dictionary. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotDictionary DictionaryNew()
        {
            DictionaryNew(out GodotDictionary ret);
            return ret;
        }

        /// <summary>
        /// Returns a native Dictionary that refers to the same dictionary as <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotDictionary DictionaryNewCopy(scoped in GodotDictionary src)
        {
            DictionaryNewCopy(out GodotDictionary ret, src);
            return ret;
        }

        /// <summary>
        /// Returns a native StringName for the text <paramref name="name"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotStringName StringNameNewFromString(string name)
        {
            using GodotString src = Marshaling.ConvertStringToNative(name);
            StringNameNewFromString(out GodotStringName ret, src);
            return ret;
        }

        /// <summary>
        /// Returns a native NodePath parsed from the text <paramref name="name"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotNodePath NodePathNewFromString(string name)
        {
            using GodotString src = Marshaling.ConvertStringToNative(name);
            NodePathNewFromString(out GodotNodePath ret, src);
            return ret;
        }
    }
}
