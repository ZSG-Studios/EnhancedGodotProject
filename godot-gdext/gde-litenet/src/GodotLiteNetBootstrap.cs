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

    public static void Put(this NetDataWriter writer, Vector2 v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
    }

    public static Vector2 GetVector2(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat());

    public static void Put(this NetDataWriter writer, Vector2I v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
    }

    public static Vector2I GetVector2I(this NetDataReader reader) =>
        new(reader.GetInt(), reader.GetInt());

    public static void Put(this NetDataWriter writer, Vector3 v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
    }

    public static Vector3 GetVector3(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    public static void Put(this NetDataWriter writer, Vector3I v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
    }

    public static Vector3I GetVector3I(this NetDataReader reader) =>
        new(reader.GetInt(), reader.GetInt(), reader.GetInt());

    public static void Put(this NetDataWriter writer, Vector4 v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
        writer.Put(v.W);
    }

    public static Vector4 GetVector4(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    public static void Put(this NetDataWriter writer, Vector4I v)
    {
        writer.Put(v.X);
        writer.Put(v.Y);
        writer.Put(v.Z);
        writer.Put(v.W);
    }

    public static Vector4I GetVector4I(this NetDataReader reader) =>
        new(reader.GetInt(), reader.GetInt(), reader.GetInt(), reader.GetInt());

    public static void Put(this NetDataWriter writer, Quaternion q)
    {
        writer.Put(q.X);
        writer.Put(q.Y);
        writer.Put(q.Z);
        writer.Put(q.W);
    }

    public static Quaternion GetQuaternion(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    public static void Put(this NetDataWriter writer, Color c)
    {
        writer.Put(c.R);
        writer.Put(c.G);
        writer.Put(c.B);
        writer.Put(c.A);
    }

    public static Color GetColor(this NetDataReader reader) =>
        new(reader.GetFloat(), reader.GetFloat(), reader.GetFloat(), reader.GetFloat());

    public static void Put(this NetDataWriter writer, Basis b)
    {
        writer.Put(b.X);
        writer.Put(b.Y);
        writer.Put(b.Z);
    }

    public static Basis GetBasis(this NetDataReader reader) =>
        new(reader.GetVector3(), reader.GetVector3(), reader.GetVector3());

    public static void Put(this NetDataWriter writer, Transform2D t)
    {
        writer.Put(t.X);
        writer.Put(t.Y);
        writer.Put(t.Origin);
    }

    public static Transform2D GetTransform2D(this NetDataReader reader) =>
        new(reader.GetVector2(), reader.GetVector2(), reader.GetVector2());

    public static void Put(this NetDataWriter writer, Transform3D t)
    {
        writer.Put(t.Basis);
        writer.Put(t.Origin);
    }

    public static Transform3D GetTransform3D(this NetDataReader reader) =>
        new(reader.GetBasis(), reader.GetVector3());
}
