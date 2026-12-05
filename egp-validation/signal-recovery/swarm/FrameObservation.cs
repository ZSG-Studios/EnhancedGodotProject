namespace Egp.Validation;

internal sealed class FrameObservation
{
    private sealed class Pending
    {
        public readonly bool[] Seats = new bool[256];
        public uint Sequence;
        public byte Source;
        public int ChunkCount, SeenMask;
        public bool Initialized, Invalid;

        public void Reset(uint sequence, int count, byte source)
        {
            Sequence = sequence;
            Source = source;
            ChunkCount = count;
            SeenMask = 0;
            Initialized = true;
            Invalid = false;
            Array.Clear(Seats);
        }
    }

    private readonly Pending[] pending = [new(), new(), new(), new()];
    private readonly bool[] seats = new bool[256];
    private bool hasSequence;
    public bool HasFrame { get; private set; }
    public uint Sequence { get; private set; }
    public int Count { get; private set; }
    public bool HasSeat(int seat) => seats[seat];

    public void Clear()
    {
        HasFrame = false;
        Count = 0;
        Array.Clear(seats);
        foreach (Pending frame in pending)
            frame.Initialized = false;
    }

    public void AcceptRoster(byte source, SnapshotChunk chunk, bool allowSingleSeat)
    {
        if (allowSingleSeat || chunk.Count > 1 || chunk.Rows.Length > SwarmWire.PositionSize)
            Accept(chunk, source);
    }

    public void Accept(SnapshotChunk chunk, byte source = 0)
    {
        if (hasSequence && !SwarmWire.IsNewer(chunk.Sequence, Sequence))
            return;
        Pending frame = pending[chunk.Sequence % (uint)pending.Length];
        if (!frame.Initialized || SwarmWire.IsNewer(chunk.Sequence, frame.Sequence))
            frame.Reset(chunk.Sequence, chunk.Count, source);
        if (chunk.Sequence != frame.Sequence || source != frame.Source || frame.Invalid || chunk.Count != frame.ChunkCount ||
            (frame.SeenMask & (1 << chunk.Index)) != 0)
            return;

        ReadOnlySpan<byte> rows = chunk.Rows;
        for (int i = 0; i < rows.Length; i += SwarmWire.PositionSize)
        {
            int seat = rows[i];
            if (frame.Seats[seat] || !SnapshotChunk.TryReadPosition(rows[i..], out _))
            {
                frame.Invalid = true;
                return;
            }
            frame.Seats[seat] = true;
        }
        frame.SeenMask |= 1 << chunk.Index;
        if (frame.SeenMask != (1 << frame.ChunkCount) - 1)
            return;

        Array.Copy(frame.Seats, seats, seats.Length);
        Count = 0;
        foreach (bool present in seats)
            if (present)
                Count++;
        Sequence = frame.Sequence;
        hasSequence = true;
        HasFrame = true;
    }
}
