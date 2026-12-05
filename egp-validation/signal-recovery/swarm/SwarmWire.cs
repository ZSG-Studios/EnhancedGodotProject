using System.Buffers.Binary;
using System.Numerics;
using Egp.Demo;

namespace Egp.Validation;

internal static class SwarmWire
{
    public const string Key = DemoSwarmProtocol.ConnectionKey;
    public const byte Channel = 0;
    public const byte Input = 1, Hello = DemoSwarmProtocol.Hello, Ack = DemoSwarmProtocol.Accepted, Snapshot = DemoSwarmProtocol.Snapshot;
    public const byte AssignId = 1, UserPayload = 5;
    public const int Host = 1;
    public const int EnvelopeSize = 7;
    public const int SnapshotHeaderSize = 8;
    public const int PositionSize = 9;
    public const int MaxRows = DemoSwarmProtocol.RowsPerChunk;
    public const int MaxChunks = 3;

    public static bool TryReadAssignment(ReadOnlySpan<byte> data, out int id)
    {
        id = data.Length == 5 && data[0] == AssignId ? BinaryPrimitives.ReadInt32LittleEndian(data[1..]) : 0;
        return id > Host;
    }

    public static bool TryReadHostEnvelope(ReadOnlySpan<byte> data, out ReadOnlySpan<byte> payload)
    {
        payload = default;
        if (data.Length < EnvelopeSize || data[0] != UserPayload ||
            BinaryPrimitives.ReadInt32LittleEndian(data[1..]) != Host ||
            BinaryPrimitives.ReadUInt16LittleEndian(data[5..]) != data.Length - EnvelopeSize)
            return false;

        payload = data[EnvelopeSize..];
        return true;
    }

    public static void WriteEnvelope(Span<byte> output, int id, ReadOnlySpan<byte> payload)
    {
        output[0] = UserPayload;
        BinaryPrimitives.WriteInt32LittleEndian(output[1..], id);
        BinaryPrimitives.WriteUInt16LittleEndian(output[5..], checked((ushort)payload.Length));
        payload.CopyTo(output[EnvelopeSize..]);
    }

    public static void WriteInput(Span<byte> payload, Vector2 axes)
    {
        payload[0] = Input;
        BinaryPrimitives.WriteSingleLittleEndian(payload[1..], axes.X);
        BinaryPrimitives.WriteSingleLittleEndian(payload[5..], axes.Y);
        payload[9] = 0;
    }

    public static bool TryReadSnapshot(ReadOnlySpan<byte> data, out SnapshotChunk chunk)
    {
        chunk = default;
        if (data.Length < SnapshotHeaderSize || data[0] != Snapshot)
            return false;
        int index = data[5], count = data[6], rows = data[7];
        if (count is < 1 or > MaxChunks || index >= count || rows > MaxRows ||
            (index < count - 1 && rows != MaxRows) || (count > 1 && rows == 0) ||
            index * MaxRows + rows > DemoSwarmProtocol.MaxSeats ||
            data.Length != SnapshotHeaderSize + rows * PositionSize)
            return false;

        chunk = new SnapshotChunk(BinaryPrimitives.ReadUInt32LittleEndian(data[1..]), index, count, data[SnapshotHeaderSize..]);
        return true;
    }

    public static bool IsNewer(uint sequence, uint previous) => DemoSwarmProtocol.IsNewer(sequence, previous);
}

internal readonly ref struct SnapshotChunk(uint sequence, int index, int count, ReadOnlySpan<byte> rows)
{
    public uint Sequence { get; } = sequence;
    public int Index { get; } = index;
    public int Count { get; } = count;
    public ReadOnlySpan<byte> Rows { get; } = rows;

    public static bool TryReadPosition(ReadOnlySpan<byte> row, out Vector2 position)
    {
        position = new(BinaryPrimitives.ReadSingleLittleEndian(row[1..]), BinaryPrimitives.ReadSingleLittleEndian(row[5..]));
        return float.IsFinite(position.X) && float.IsFinite(position.Y);
    }
}
