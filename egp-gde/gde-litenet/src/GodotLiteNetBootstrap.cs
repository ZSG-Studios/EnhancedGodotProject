using Godot;
using LiteEntitySystem;
using LiteNetLib;
using LiteNetLib.Utils;

namespace GodotLiteNet;

/// <summary>
/// Initializes LiteNetLib and LiteEntitySystem for Godot 4.8+ by wiring logging and registering
/// unmanaged Godot math/value types (with interpolation) for SyncVar replication.
/// </summary>
public static class GodotLiteNetBootstrap
{
    private static bool _initialized;

    /// <summary>
    /// Idempotently initializes Godot logging and registers Godot value types in LiteEntitySystem.
    /// Safe to call from startup/autoload or automatically invoked by <see cref="LiteEntitySessionNode"/>.
    /// </summary>
    public static void Initialize(bool attachGodotLogger = true)
    {
        if (_initialized)
        {
            return;
        }

        _initialized = true;

        if (attachGodotLogger)
        {
            NetDebug.Logger = GodotLiteNetLogger.Instance;
            LiteEntitySystem.Logger.LoggerImpl = GodotLiteNetLogger.Instance;
        }

        EntityManager.RegisterFieldType<Vector2>((a, b, t) => a.Lerp(b, t));
        EntityManager.RegisterFieldType<Vector2I>();
        EntityManager.RegisterFieldType<Vector3>((a, b, t) => a.Lerp(b, t));
        EntityManager.RegisterFieldType<Vector3I>();
        EntityManager.RegisterFieldType<Vector4>((a, b, t) => a.Lerp(b, t));
        EntityManager.RegisterFieldType<Vector4I>();
        EntityManager.RegisterFieldType<Quaternion>((a, b, t) => a.Normalized().Slerp(b.Normalized(), t));
        EntityManager.RegisterFieldType<Color>((a, b, t) => a.Lerp(b, t));
        EntityManager.RegisterFieldType<Basis>((a, b, t) => a.Slerp(b, t));
        EntityManager.RegisterFieldType<Transform2D>((a, b, t) => a.InterpolateWith(b, t));
        EntityManager.RegisterFieldType<Transform3D>((a, b, t) => a.InterpolateWith(b, t));
    }

    /// <summary>
    /// Registers Godot value-type serializers on a LiteNetLib <see cref="NetPacketProcessor"/>.
    /// </summary>
    public static void RegisterGodotPacketTypes(NetPacketProcessor processor)
    {
        processor.RegisterNestedType(Put, GetVector2);
        processor.RegisterNestedType(Put, GetVector2I);
        processor.RegisterNestedType(Put, GetVector3);
        processor.RegisterNestedType(Put, GetVector3I);
        processor.RegisterNestedType(Put, GetVector4);
        processor.RegisterNestedType(Put, GetVector4I);
        processor.RegisterNestedType(Put, GetQuaternion);
        processor.RegisterNestedType(Put, GetColor);
        processor.RegisterNestedType(Put, GetBasis);
        processor.RegisterNestedType(Put, GetTransform2D);
        processor.RegisterNestedType(Put, GetTransform3D);
    }

    /// <summary>Writes a <see cref="Vector2"/>: the X and Y components as 32-bit floats.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="v">The value to write.</param>
    public static void Put(this NetDataWriter writer, Vector2 v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
    }

    /// <summary>Reads a <see cref="Vector2"/> written by <see cref="Put(NetDataWriter, Vector2)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Vector2 GetVector2(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat());

    /// <summary>Writes a <see cref="Vector2I"/>: the X and Y components as 32-bit integers.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="v">The value to write.</param>
    public static void Put(this NetDataWriter writer, Vector2I v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
    }

    /// <summary>Reads a <see cref="Vector2I"/> written by <see cref="Put(NetDataWriter, Vector2I)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Vector2I GetVector2I(this NetDataReader reader) =>
        new(reader.GetInt(), reader.GetInt());

    /// <summary>Writes a <see cref="Vector3"/>: the X, Y and Z components as 32-bit floats.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="v">The value to write.</param>
    public static void Put(this NetDataWriter writer, Vector3 v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
    }

    /// <summary>Reads a <see cref="Vector3"/> written by <see cref="Put(NetDataWriter, Vector3)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Vector3 GetVector3(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    /// <summary>Writes a <see cref="Vector3I"/>: the X, Y and Z components as 32-bit integers.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="v">The value to write.</param>
    public static void Put(this NetDataWriter writer, Vector3I v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
    }

    /// <summary>Reads a <see cref="Vector3I"/> written by <see cref="Put(NetDataWriter, Vector3I)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Vector3I GetVector3I(this NetDataReader reader) =>
        new(reader.GetInt(), reader.GetInt(), reader.GetInt());

    /// <summary>Writes a <see cref="Vector4"/>: the X, Y, Z and W components as 32-bit floats.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="v">The value to write.</param>
    public static void Put(this NetDataWriter writer, Vector4 v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
        writer.Put(v.W);
    }

    /// <summary>Reads a <see cref="Vector4"/> written by <see cref="Put(NetDataWriter, Vector4)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Vector4 GetVector4(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    /// <summary>Writes a <see cref="Vector4I"/>: the X, Y, Z and W components as 32-bit integers.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="v">The value to write.</param>
    public static void Put(this NetDataWriter writer, Vector4I v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
        writer.Put(v.W);
    }

    /// <summary>Reads a <see cref="Vector4I"/> written by <see cref="Put(NetDataWriter, Vector4I)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Vector4I GetVector4I(this NetDataReader reader) =>
        new(reader.GetInt(), reader.GetInt(), reader.GetInt(), reader.GetInt());

    /// <summary>Writes a <see cref="Quaternion"/>: the X, Y, Z and W components as 32-bit floats.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="q">The value to write.</param>
    public static void Put(this NetDataWriter writer, Quaternion q)
    {
        writer.Put(q.X);
        writer.Put(q.Y);
        writer.Put(q.Z);
        writer.Put(q.W);
    }

    /// <summary>Reads a <see cref="Quaternion"/> written by <see cref="Put(NetDataWriter, Quaternion)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Quaternion GetQuaternion(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    /// <summary>Writes a <see cref="Color"/>: the R, G, B and A components as 32-bit floats.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="c">The value to write.</param>
    public static void Put(this NetDataWriter writer, Color c)
    {
        writer.Put(c.R);
        writer.Put(c.G);
        writer.Put(c.B);
        writer.Put(c.A);
    }

    /// <summary>Reads a <see cref="Color"/> written by <see cref="Put(NetDataWriter, Color)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Color GetColor(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    /// <summary>Writes a <see cref="Basis"/>: the X, Y and Z column vectors, each as a <see cref="Vector3"/>.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="b">The value to write.</param>
    public static void Put(this NetDataWriter writer, Basis b)
    {
        writer.Put(b.X);
        writer.Put(b.Y);
        writer.Put(b.Z);
    }

    /// <summary>Reads a <see cref="Basis"/> written by <see cref="Put(NetDataWriter, Basis)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Basis GetBasis(this NetDataReader reader) =>
        new(reader.GetVector3(), reader.GetVector3(), reader.GetVector3());

    /// <summary>Writes a <see cref="Transform2D"/>: the X and Y basis columns and the origin, each as a <see cref="Vector2"/>.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="t">The value to write.</param>
    public static void Put(this NetDataWriter writer, Transform2D t)
    {
        writer.Put(t.X);
        writer.Put(t.Y);
        writer.Put(t.Origin);
    }

    /// <summary>Reads a <see cref="Transform2D"/> written by <see cref="Put(NetDataWriter, Transform2D)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Transform2D GetTransform2D(this NetDataReader reader) =>
        new(reader.GetVector2(), reader.GetVector2(), reader.GetVector2());

    /// <summary>Writes a <see cref="Transform3D"/>: the basis as three <see cref="Vector3"/> columns, then the origin as a <see cref="Vector3"/>.</summary>
    /// <param name="writer">The writer to append to.</param>
    /// <param name="t">The value to write.</param>
    public static void Put(this NetDataWriter writer, Transform3D t)
    {
        writer.Put(t.Basis);
        writer.Put(t.Origin);
    }

    /// <summary>Reads a <see cref="Transform3D"/> written by <see cref="Put(NetDataWriter, Transform3D)"/>.</summary>
    /// <param name="reader">The reader to read from.</param>
    /// <returns>The value read.</returns>
    public static Transform3D GetTransform3D(this NetDataReader reader) =>
        new(reader.GetBasis(), reader.GetVector3());
}
