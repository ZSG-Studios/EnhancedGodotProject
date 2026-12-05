using System.Buffers.Binary;
using System.Diagnostics;
using System.Net;
using System.Numerics;
using LiteNetLib.Utils;
using Egp.Demo;

namespace Egp.Validation;

internal static class SwarmSelfTest
{
    public static int Run()
    {
        int checks = 0;
        try
        {
            Check(SwarmOptions.Parse(["--port", "31415"]).Bots == 249, "default reserves the 250th place");
            try
            {
                SwarmOptions.Parse(["--port", "31415", "--bots", "250"]);
                throw new InvalidOperationException("bot limit was not enforced");
            }
            catch (ArgumentException) { checks++; }

            Span<byte> envelope = stackalloc byte[9];
            byte[] hello = [SwarmWire.Hello, 249];
            SwarmWire.WriteEnvelope(envelope, 22, hello);
            var writer = new NetDataWriter();
            writer.Put(SwarmWire.UserPayload);
            writer.Put(22);
            writer.PutBytesWithLength(hello);
            Check(envelope.SequenceEqual(writer.CopyData()), "wire envelope matches installed LiteNet writer");
            SwarmWire.WriteEnvelope(envelope, SwarmWire.Host, hello);
            Check(SwarmWire.TryReadHostEnvelope(envelope, out var payload) && payload.SequenceEqual(hello), "host envelope round trip");
            Check(!SwarmWire.TryReadHostEnvelope(envelope[..^1], out _), "reject truncated envelope");
            Check(SwarmWire.TryReadAssignment([1, 22, 0, 0, 0], out int assigned) && assigned == 22 &&
                !SwarmWire.TryReadAssignment([1, 1, 0, 0, 0], out _), "require assigned non-host ID");

            Span<byte> axes = stackalloc byte[10];
            SwarmWire.WriteInput(axes, new Vector2(-0.75f, 1));
            Check(axes[0] == 1 && axes[9] == 0 &&
                BinaryPrimitives.ReadSingleLittleEndian(axes[1..]) == -0.75f &&
                BinaryPrimitives.ReadSingleLittleEndian(axes[5..]) == 1, "input type and little-endian axes");

            var frame = new FrameObservation();
            Feed(frame, Chunk(uint.MaxValue, 2, 3, 192, 58));
            Feed(frame, Chunk(uint.MaxValue, 0, 3, 0, 96));
            Check(!frame.HasFrame, "out-of-order partial frames remain incomplete");
            Feed(frame, Chunk(uint.MaxValue, 1, 3, 96, 96));
            Check(frame.HasFrame && frame.Count == 250 && frame.HasSeat(0) && frame.HasSeat(249) && !frame.HasSeat(250),
                "complete unordered frame has 249 bots and the human");
            Feed(frame, Chunk(0, 0, 2, 0, 96));
            Feed(frame, Chunk(0, 1, 2, 1, 1));
            Check(frame.Sequence == uint.MaxValue, "duplicate seat invalidates a frame");
            Feed(frame, Chunk(1, 0, 1, 249, 1));
            Feed(frame, Chunk(uint.MaxValue - 1, 0, 1, 1, 1));
            Check(frame.Sequence == 1 && frame.Count == 1 && frame.HasSeat(249), "sequence wrap and stale frame rejection");
            var oversized = Chunk(2, 0, 1, 0, 97);
            Check(!SwarmWire.TryReadSnapshot(oversized, out _), "reject oversized chunk");

            Check(SwarmOptions.Parse(["--port", "31415"]).Impaired == 25 &&
                Enumerable.Range(1, 249).Count(seat => LinkProfile.IsImpaired(seat, 249, 25)) == 25,
                "the default has 25 impaired and 224 average bots");
            var linkA = new LinkSampler(LinkProfile.Impaired, 91);
            var linkB = new LinkSampler(LinkProfile.Impaired, 91);
            var decisions = Enumerable.Range(0, 5000).Select(_ => linkA.Next()).ToArray();
            Check(decisions.SequenceEqual(Enumerable.Range(0, 5000).Select(_ => linkB.Next())) &&
                decisions.All(item => item.DelayMs is >= 73 and <= 117) &&
                decisions.Count(item => item.Drop) is >= 150 and <= 250, "seeded per-direction loss and jitter");
            var packedByGame = DemoSwarmProtocol.EncodeChunk(2, 0, 1, [new DemoSwarmPosition(249, -3.5f, 2f)]);
            Check(SwarmWire.TryReadSnapshot(packedByGame, out var gameChunk) && gameChunk.Rows[0] == 249 &&
                SnapshotChunk.TryReadPosition(gameChunk.Rows, out var gamePose) && gamePose == new Vector2(-3.5f, 2f),
                "production snapshot encoder interoperates with the bot reader");
            var interactive = SwarmOptions.Parse(["--port", "31415", "--with-human", "--human-proxy", "--hold-at-capacity"]);
            Check(interactive.HoldAtCapacity && interactive.HumanProxy && interactive.Human, "interactive hold keeps its human proxy");
            var roster = new FrameObservation();
            Roster(roster, 1, Chunk(80, 0, 2, 0, 96));
            Roster(roster, 2, Chunk(80, 1, 2, 96, 3));
            Check(!roster.HasFrame, "roster chunks from different monitors cannot mix");
            Roster(roster, 1, Chunk(80, 1, 2, 96, 3));
            Roster(roster, 4, Chunk(81, 0, 1, 4, 1));
            Check(roster.HasFrame && roster.Sequence == 80 && roster.Count == 99, "newer own-only packets cannot overwrite the roster");
            roster.Clear();
            Roster(roster, 2, Chunk(80, 0, 1, 0, 2));
            Check(!roster.HasFrame && roster.Count == 0 && !roster.HasSeat(0), "disconnection clears old roster state");
            Roster(roster, 2, Chunk(82, 1, 2, 96, 2));
            Roster(roster, 2, Chunk(82, 0, 2, 0, 96));
            Check(roster.HasFrame && roster.Sequence == 82 && roster.Count == 98, "fallback monitor supplies a fresh roster");
            var retry = new SeatRecovery(1);
            TimeSpan retryTime = TimeSpan.Zero;
            Check(retry.Schedule(retryTime) && !retry.TryStart(retryTime), "reconnect waits before binding a new socket");
            for (int attempt = 0; attempt < 5; attempt++)
            {
                retryTime += TimeSpan.FromSeconds(10);
                if (!retry.TryStart(retryTime) || retry.Pending || retry.Schedule(retryTime) != (attempt < 4))
                    throw new InvalidOperationException("Bad retry progression.");
            }
            Check(retry.Attempts == 5 && !retry.Pending, "isolated reconnect budget is bounded");
            retry.ObserveHealthy(retryTime);
            retry.ObserveHealthy(retryTime + TimeSpan.FromSeconds(4));
            Check(retry.Attempts == 5, "a transient admission does not reset the retry budget");
            retry.ObserveHealthy(retryTime + TimeSpan.FromSeconds(5));
            Check(retry.Attempts == 0 && retry.Schedule(retryTime), "sustained movement restores the retry budget");
            var lan = SwarmOptions.Parse(["--host", "192.168.1.20", "--bind", "192.168.1.21", "--port", "31415",
                "--with-human", "--hold-at-capacity", "--churn", "0"]);
            var routeEndpoints = RelayEndpoints.Resolve(lan.Host, lan.Bind, lan.Port);
            Check(!routeEndpoints.IsLoopback && routeEndpoints.UpstreamAddress.Equals(IPAddress.Parse("192.168.1.21")) &&
                lan.Bots == 249 && lan.Impaired == 25 && lan.Human && !lan.HumanProxy && lan.Churn == 0,
                "LAN hold retains 249 bots, 25 impaired links and a PC-local human");
            var remote = new IPEndPoint(routeEndpoints.HostAddress, lan.Port);
            var local = new IPEndPoint(IPAddress.Loopback, 31000);
            Check(ImpairedRoute.Classify(remote, local, remote, false, true) == false &&
                ImpairedRoute.Classify(local, local, remote, true, false) == true &&
                ImpairedRoute.Classify(remote, local, remote, true, false) == null &&
                ImpairedRoute.Classify(local, local, remote, false, true) == null &&
                ImpairedRoute.Classify(new IPEndPoint(IPAddress.Parse("192.168.1.22"), lan.Port), local, remote, false, true) == null &&
                ImpairedRoute.Classify(new IPEndPoint(remote.Address, lan.Port + 1), local, remote, false, true) == null,
                "relay checks address, source port and socket side");
            foreach (string invalid in new[] { "localhost", "127.1", "::1", "0.0.0.0", "239.3.2.1", "255.255.255.255" })
            {
                try
                {
                    RelayEndpoints.ParseAddress(invalid);
                    throw new InvalidOperationException($"Invalid LAN address was accepted: {invalid}");
                }
                catch (ArgumentException) { checks++; }
            }
            var route = new Patrol(1);
            long now = Stopwatch.GetTimestamp();
            Check(route.Axes(now) == Vector2.Zero, "neutral without authoritative state");
            var spawn = new Vector2(-26.625f, -26.625f);
            route.Observe(0, spawn, now);
            Vector2 first = route.Axes(now);
            Check(first.LengthSquared() > 0.99f, "route steers from an authoritative position");
            long delayed = now + Stopwatch.Frequency;
            route.Observe(1, spawn, delayed);
            Check(route.Axes(delayed) != first, "stalled route moves on to a different waypoint");
            route.Observe(2, spawn + new Vector2(0.2f, 0), delayed);
            Check(route.Moved && route.Axes(delayed + Stopwatch.Frequency) == Vector2.Zero, "measure movement and neutralize stale input");

            var largeMapSpawn = new Vector2(146, -122);
            long nextSample = now + Stopwatch.Frequency / 10;
            for (int seat = 1; seat <= SwarmOptions.MaximumBots; seat++)
            {
                var patrol = new Patrol(checked((byte)seat));
                patrol.Observe(0, largeMapSpawn, now);
                Vector2 outbound = patrol.Axes(now);
                patrol.Observe(1, largeMapSpawn + outbound * 3.5f, nextSample);
                if (Vector2.Dot(patrol.Axes(nextSample), outbound) < 0.99f)
                    throw new InvalidOperationException($"Seat {seat} turned before the longer waypoint.");
                patrol.Observe(2, largeMapSpawn + outbound * 6.75f, nextSample);
                if (Vector2.Dot(patrol.Axes(nextSample), outbound) >= 0)
                    throw new InvalidOperationException($"Seat {seat} kept outbound input past the longer waypoint.");
            }
            checks++;

            var boundary = new Patrol(1);
            boundary.Observe(0, largeMapSpawn, now);
            boundary.Observe(1, largeMapSpawn + new Vector2(4.7f, 0), nextSample);
            Check(boundary.Axes(nextSample).Y < -0.5f, "arriving near a distant waypoint turns toward the next one");
            var displaced = new Vector2(7.7f, 1f);
            boundary.Observe(2, largeMapSpawn + displaced, nextSample);
            Check(Vector2.Dot(boundary.Axes(nextSample), Vector2.Normalize(-displaced)) > 0.9999f,
                "authoritative displacement near the cell edge steers back to the spawn anchor");
            Console.WriteLine($"Socket-free swarm checks passed: {checks}");
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine(error.Message);
            return 1;
        }

        void Check(bool condition, string label)
        {
            if (!condition)
                throw new InvalidOperationException(label);
            checks++;
        }
    }

    private static void Feed(FrameObservation frame, byte[] data)
    {
        if (!SwarmWire.TryReadSnapshot(data, out var chunk))
            throw new InvalidOperationException("Test fixture produced a bad chunk.");
        frame.Accept(chunk);
    }

    private static void Roster(FrameObservation frame, byte source, byte[] data)
    {
        if (!SwarmWire.TryReadSnapshot(data, out var chunk))
            throw new InvalidOperationException("Test fixture produced a bad roster chunk.");
        frame.AcceptRoster(source, chunk, allowSingleSeat: false);
    }

    private static byte[] Chunk(uint seq, byte index, byte chunks, int firstSeat, int length)
    {
        byte[] data = new byte[SwarmWire.SnapshotHeaderSize + length * SwarmWire.PositionSize];
        data[0] = SwarmWire.Snapshot;
        BinaryPrimitives.WriteUInt32LittleEndian(data.AsSpan(1), seq);
        data[5] = index;
        data[6] = chunks;
        data[7] = checked((byte)length);
        for (int i = 0; i < length; i++)
            data[SwarmWire.SnapshotHeaderSize + i * SwarmWire.PositionSize] = checked((byte)(firstSeat + i));
        return data;
    }
}
