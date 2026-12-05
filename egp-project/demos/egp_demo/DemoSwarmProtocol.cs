#nullable enable
using System;
using System.Buffers.Binary;

namespace Egp.Demo;

public readonly record struct DemoSwarmPosition(byte Seat, float X, float Z);

public readonly record struct DemoNetworkStats(int PeerCount, double? RoundTripMs, long? RxBytes,
    long? TxBytes, long? RxPackets, long? TxPackets, long? ReliableLossSignals);

public readonly record struct DemoServerStats(float? RenderFps, float? PhysicsTicksPerSecond, long PhysicsTick,
    DemoNetworkStats Network);

internal static class DemoSwarmProtocol
{
    public const string ConnectionKey = "egp-signal-recovery-swarm-v1";
    public const byte Hello = 3;
    public const byte Accepted = 4;
    public const byte Snapshot = 5;
    public const byte ServerStats = 6;
    public const byte SignalField = 8;
    public const byte SignalFieldChannel = 1;
    public const int SignalFieldCount = 32_768;
    public const int SignalFieldChunkValues = 450;
    public const int MaxSeats = 250;
    public const int RowsPerChunk = 96;
    private const int HeaderSize = 8;
    private const int RowSize = 9;
    private const int StatsSize = 71;
    private const int SignalFieldHeader = 9;

    public static int ChunkCount(int rows) => Math.Max(1, (rows + RowsPerChunk - 1) / RowsPerChunk);

    public static bool IsNewer(uint incoming, uint previous) => unchecked((int)(incoming - previous)) > 0;

    public static bool ValidRate(float? value) => !value.HasValue || (float.IsFinite(value.Value) && value.Value >= 0);

    public static byte[] EncodeSignalFieldAck(uint sequence)
    {
        var packet = new byte[5];
        packet[0] = SignalField;
        BinaryPrimitives.WriteUInt32LittleEndian(packet.AsSpan(1), sequence);
        return packet;
    }

    public static bool TryReadSignalFieldAck(ReadOnlySpan<byte> packet, out uint sequence)
    {
        sequence = 0;
        if (packet.Length != 5 || packet[0] != SignalField)
            return false;
        sequence = BinaryPrimitives.ReadUInt32LittleEndian(packet[1..]);
        return true;
    }

    public sealed class SignalFieldSender
    {
        private readonly ushort[] latest = new ushort[SignalFieldCount];
        private readonly ushort[] frozen = new ushort[SignalFieldCount];
        private bool published;
        private bool acknowledged;
        private bool active;
        private int offset;
        private uint sequence;

        public bool HasChunk => active && offset < SignalFieldCount;

        public void Publish(ReadOnlySpan<ushort> strengths)
        {
            if (strengths.Length != SignalFieldCount)
                return;
            strengths.CopyTo(latest);
            published = true;
        }

        public bool TryStart()
        {
            if (!published || active || (acknowledged && latest.AsSpan().SequenceEqual(frozen)))
                return false;
            latest.CopyTo(frozen, 0);
            sequence = unchecked(sequence + 1);
            offset = 0;
            active = true;
            return true;
        }

        public byte[] CurrentChunk()
        {
            int count = Math.Min(SignalFieldChunkValues, SignalFieldCount - offset);
            var packet = new byte[SignalFieldHeader + count * sizeof(ushort)];
            packet[0] = SignalField;
            BinaryPrimitives.WriteUInt32LittleEndian(packet.AsSpan(1), sequence);
            BinaryPrimitives.WriteUInt16LittleEndian(packet.AsSpan(5), (ushort)offset);
            BinaryPrimitives.WriteUInt16LittleEndian(packet.AsSpan(7), (ushort)count);
            for (int i = 0; i < count; i++)
                BinaryPrimitives.WriteUInt16LittleEndian(packet.AsSpan(SignalFieldHeader + i * sizeof(ushort)), frozen[offset + i]);
            return packet;
        }

        public void Advance() => offset = Math.Min(offset + SignalFieldChunkValues, SignalFieldCount);

        public void Acknowledge(uint received)
        {
            if (!active || HasChunk || received != sequence)
                return;
            active = false;
            acknowledged = true;
        }

        public void ResetPeer()
        {
            active = false;
            acknowledged = false;
        }
    }

    public sealed class SignalFieldReader
    {
        private ushort[] working = new ushort[SignalFieldCount];
        private ushort[] complete = new ushort[SignalFieldCount];
        private int nextOffset;
        private uint sequence;

        public bool HasComplete { get; private set; }

        public void Reset()
        {
            nextOffset = 0;
            HasComplete = false;
        }

        public bool Receive(ReadOnlySpan<byte> packet, out uint epoch, out ReadOnlyMemory<ushort> strengths)
        {
            (epoch, strengths) = (0, default);
            if (packet.Length < SignalFieldHeader || packet[0] != SignalField)
                return false;
            uint incoming = BinaryPrimitives.ReadUInt32LittleEndian(packet[1..]);
            int offset = BinaryPrimitives.ReadUInt16LittleEndian(packet[5..]);
            int count = BinaryPrimitives.ReadUInt16LittleEndian(packet[7..]);
            if (offset != nextOffset || count != Math.Min(SignalFieldChunkValues, SignalFieldCount - offset) ||
                packet.Length != SignalFieldHeader + count * sizeof(ushort) ||
                (offset == 0 ? HasComplete && !IsNewer(incoming, sequence) : incoming != sequence))
                return false;

            for (int i = 0; i < count; i++)
                working[offset + i] = BinaryPrimitives.ReadUInt16LittleEndian(packet[(SignalFieldHeader + i * sizeof(ushort))..]);
            sequence = incoming;
            nextOffset += count;
            if (nextOffset != SignalFieldCount)
                return false;

            nextOffset = 0;
            HasComplete = true;
            (working, complete) = (complete, working);
            (epoch, strengths) = (sequence, complete);
            return true;
        }
    }

    public static byte[] EncodeServerStats(uint sequence, DemoServerStats stats)
    {
        var packet = new byte[StatsSize];
        packet[0] = ServerStats;
        BinaryPrimitives.WriteUInt32LittleEndian(packet.AsSpan(1), sequence);
        BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(5), stats.RenderFps ?? -1);
        BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(9), stats.PhysicsTicksPerSecond ?? -1);
        BinaryPrimitives.WriteInt64LittleEndian(packet.AsSpan(13), stats.PhysicsTick);
        BinaryPrimitives.WriteUInt16LittleEndian(packet.AsSpan(21), (ushort)stats.Network.PeerCount);
        BinaryPrimitives.WriteDoubleLittleEndian(packet.AsSpan(23), stats.Network.RoundTripMs ?? -1);
        BinaryPrimitives.WriteInt64LittleEndian(packet.AsSpan(31), stats.Network.RxBytes ?? -1);
        BinaryPrimitives.WriteInt64LittleEndian(packet.AsSpan(39), stats.Network.TxBytes ?? -1);
        BinaryPrimitives.WriteInt64LittleEndian(packet.AsSpan(47), stats.Network.RxPackets ?? -1);
        BinaryPrimitives.WriteInt64LittleEndian(packet.AsSpan(55), stats.Network.TxPackets ?? -1);
        BinaryPrimitives.WriteInt64LittleEndian(packet.AsSpan(63), stats.Network.ReliableLossSignals ?? -1);
        return packet;
    }

    public static bool TryReadServerStats(ReadOnlySpan<byte> packet, out uint sequence, out DemoServerStats stats)
    {
        (sequence, stats) = (0, default);
        if (packet.Length != StatsSize || packet[0] != ServerStats)
            return false;

        float fps = BinaryPrimitives.ReadSingleLittleEndian(packet[5..]);
        float ticksPerSecond = BinaryPrimitives.ReadSingleLittleEndian(packet[9..]);
        long tick = BinaryPrimitives.ReadInt64LittleEndian(packet[13..]);
        int peers = BinaryPrimitives.ReadUInt16LittleEndian(packet[21..]);
        double rtt = BinaryPrimitives.ReadDoubleLittleEndian(packet[23..]);
        long rxBytes = BinaryPrimitives.ReadInt64LittleEndian(packet[31..]);
        long txBytes = BinaryPrimitives.ReadInt64LittleEndian(packet[39..]);
        long rxPackets = BinaryPrimitives.ReadInt64LittleEndian(packet[47..]);
        long txPackets = BinaryPrimitives.ReadInt64LittleEndian(packet[55..]);
        long loss = BinaryPrimitives.ReadInt64LittleEndian(packet[63..]);
        if ((fps != -1 && !ValidRate(fps)) || (ticksPerSecond != -1 && !ValidRate(ticksPerSecond)) ||
            tick < 0 || peers > MaxSeats || (rtt != -1 && (!double.IsFinite(rtt) || rtt < 0)) ||
            rxBytes < -1 || txBytes < -1 || rxPackets < -1 || txPackets < -1 || loss < -1)
            return false;

        sequence = BinaryPrimitives.ReadUInt32LittleEndian(packet[1..]);
        stats = new DemoServerStats(fps == -1 ? null : fps, ticksPerSecond == -1 ? null : ticksPerSecond, tick,
            new DemoNetworkStats(peers, rtt == -1 ? null : rtt, rxBytes == -1 ? null : rxBytes,
                txBytes == -1 ? null : txBytes, rxPackets == -1 ? null : rxPackets,
                txPackets == -1 ? null : txPackets, loss == -1 ? null : loss));
        return true;
    }

    public static byte[] EncodeChunk(uint sequence, int index, int chunks, ReadOnlySpan<DemoSwarmPosition> rows)
    {
        var packet = new byte[HeaderSize + rows.Length * RowSize];
        packet[0] = Snapshot;
        BinaryPrimitives.WriteUInt32LittleEndian(packet.AsSpan(1), sequence);
        packet[5] = (byte)index;
        packet[6] = (byte)chunks;
        packet[7] = (byte)rows.Length;
        int offset = HeaderSize;
        foreach (var row in rows)
        {
            packet[offset] = row.Seat;
            BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(offset + 1), row.X);
            BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(offset + 5), row.Z);
            offset += RowSize;
        }
        return packet;
    }

    public sealed class SnapshotReader
    {
        private readonly DemoSwarmPosition[] rows = new DemoSwarmPosition[MaxSeats];
        private readonly DemoSwarmPosition[] incomingRows = new DemoSwarmPosition[RowsPerChunk];
        private uint sequence;
        private bool hasSequence;
        private int chunkCount;
        private int received;
        private int rowCount;

        public void Reset() => hasSequence = false;

        public DemoSwarmPosition[]? Receive(ReadOnlySpan<byte> packet)
        {
            if (packet.Length < HeaderSize || packet[0] != Snapshot)
                return null;

            uint incoming = BinaryPrimitives.ReadUInt32LittleEndian(packet[1..]);
            int index = packet[5];
            int chunks = packet[6];
            int count = packet[7];
            int first = index * RowsPerChunk;
            if (chunks is < 1 or > 3 || index >= chunks ||
                (index < chunks - 1 && count != RowsPerChunk) ||
                (chunks > 1 && count == 0) || count > RowsPerChunk ||
                first + count > MaxSeats || packet.Length != HeaderSize + count * RowSize)
                return null;

            bool newSequence = !hasSequence || incoming != sequence;
            int bit = 1 << index;
            if ((hasSequence && newSequence && !IsNewer(incoming, sequence)) ||
                (!newSequence && (chunks != chunkCount || (received & bit) != 0)))
                return null;

            for (int i = 0; i < count; i++)
            {
                int offset = HeaderSize + i * RowSize;
                float x = BinaryPrimitives.ReadSingleLittleEndian(packet[(offset + 1)..]);
                float z = BinaryPrimitives.ReadSingleLittleEndian(packet[(offset + 5)..]);
                if (packet[offset] >= MaxSeats || !float.IsFinite(x) || !float.IsFinite(z))
                    return null;
                incomingRows[i] = new DemoSwarmPosition(packet[offset], x, z);
            }
            if (newSequence)
            {
                hasSequence = true;
                sequence = incoming;
                chunkCount = chunks;
                received = 0;
                rowCount = 0;
            }
            incomingRows.AsSpan(0, count).CopyTo(rows.AsSpan(first));
            received |= bit;
            rowCount += count;
            if (received != (1 << chunks) - 1)
                return null;

            Span<bool> seen = stackalloc bool[MaxSeats];
            seen.Clear();
            foreach (var row in rows.AsSpan(0, rowCount))
            {
                if (seen[row.Seat])
                    return null;
                seen[row.Seat] = true;
            }
            return rows.AsSpan(0, rowCount).ToArray();
        }
    }
}
