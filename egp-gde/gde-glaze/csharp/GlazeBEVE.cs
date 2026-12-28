using Godot;
using System;

namespace Gde;

/// <summary>Converts Godot values to and from one BEVE document.</summary>
public static class GlazeBEVE
{
    public static byte[] Encode(Variant value)
    {
        using var codec = new NativeCodec();
        using var result = codec.Invoke("encode", value);
        return result.AsByteArray();
    }

    public static Variant Decode(byte[] bytes)
    {
        ArgumentNullException.ThrowIfNull(bytes);
        using var codec = new NativeCodec();
        return codec.Invoke("decode", bytes);
    }

    public static byte[] EncodePacked(Variant array)
    {
        using var codec = new NativeCodec();
        using var result = codec.Invoke("encode_packed", array);
        return result.AsByteArray();
    }

    public static Variant DecodePacked(byte[] bytes, Variant.Type type)
    {
        ArgumentNullException.ThrowIfNull(bytes);
        using var codec = new NativeCodec();
        return codec.Invoke("decode_packed", bytes, (int)type);
    }

    private sealed class NativeCodec() : GdeObject("GlazeBEVE")
    {
        public Variant Invoke(StringName method, params Variant[] arguments)
        {
            Variant result = Native.Call(method, arguments);
            using Variant error = Native.Call("get_last_error");
            string message = error.AsString();
            if (message.Length > 0)
            {
                result.Dispose();
                throw new FormatException(message);
            }

            return result;
        }
    }
}
