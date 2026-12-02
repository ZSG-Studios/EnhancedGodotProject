using System;
using System.Buffers.Binary;

namespace Gde.FrifloLN;

internal enum PacketKind : byte { Ready = 1, Spawn, State, Despawn, Message }

internal readonly record struct FrifloNetPacket(PacketKind Kind, long Id, int Route, ReadOnlyMemory<byte> Data)
{
    internal const int MaxPayloadBytes = 32 * 1024;
    private const int HeaderSize = 16;

    internal static byte[] Encode(PacketKind kind, long id = 0, int route = 0, ReadOnlySpan<byte> data = default)
    {
        byte[] bytes = new byte[HeaderSize + data.Length];
        bytes[0] = (byte)'F';
        bytes[1] = (byte)'L';
        bytes[2] = 1;
        bytes[3] = (byte)kind;
        BinaryPrimitives.WriteInt64LittleEndian(bytes.AsSpan(4), id);
        BinaryPrimitives.WriteInt32LittleEndian(bytes.AsSpan(12), route);
        data.CopyTo(bytes.AsSpan(HeaderSize));
        return bytes;
    }

    internal static bool TryRead(byte[] bytes, out FrifloNetPacket packet)
    {
        packet = default;
        if (bytes.Length < HeaderSize || bytes.Length > HeaderSize + MaxPayloadBytes ||
            bytes[0] != 'F' || bytes[1] != 'L' || bytes[2] != 1)
            return false;

        PacketKind kind = (PacketKind)bytes[3];
        long id = BinaryPrimitives.ReadInt64LittleEndian(bytes.AsSpan(4));
        int route = BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(12));
        ReadOnlyMemory<byte> data = bytes.AsMemory(HeaderSize);
        bool valid = kind switch
        {
            PacketKind.Ready => id == 0 && route == 0 && data.IsEmpty,
            PacketKind.Spawn => id > 0 && route > 0,
            PacketKind.State => id > 0 && route == 0,
            PacketKind.Despawn => id > 0 && route == 0 && data.IsEmpty,
            PacketKind.Message => id > 0 && route is >= 0 and <= ushort.MaxValue,
            _ => false,
        };
        if (valid)
            packet = new FrifloNetPacket(kind, id, route, data);
        return valid;
    }
}
