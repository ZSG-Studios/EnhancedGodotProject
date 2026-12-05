#nullable enable
using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using Godot;
using GodotLiteNet;
using LiteNetLib;

namespace Egp.Demo;

public sealed class DemoLink : IDisposable
{
    public const int MaxBots = DemoSwarmProtocol.MaxSeats - 1;
    public const int SignalFieldCount = DemoSwarmProtocol.SignalFieldCount;
    private enum Role { Local, Listen, Dedicated, Client, Invalid }

    private const string ConnectionKey = "egp-signal-recovery-v2";
    private const byte InputPacket = 1;
    private const byte StatePacket = 2;
    private const int Host = LiteNetTransport.TargetPeerServer;
    private static readonly TimeSpan StateInterval = TimeSpan.FromMilliseconds(50);
    private static readonly TimeSpan DriverStateInterval = TimeSpan.FromMilliseconds(30);
    private static readonly TimeSpan LanBotSnapshotInterval = TimeSpan.FromMilliseconds(100);
    private static readonly TimeSpan HelloTimeout = TimeSpan.FromSeconds(5);
    private static readonly TimeSpan StatsInterval = TimeSpan.FromSeconds(1);
    private static readonly TimeSpan StatsLifetime = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan SignalFieldInterval = TimeSpan.FromSeconds(1);
    private static readonly TimeSpan DriveHeartbeat = TimeSpan.FromMilliseconds(200);
    private static readonly TimeSpan DriveTimeout = TimeSpan.FromMilliseconds(900);
    private static readonly TimeSpan PulseCooldown = TimeSpan.FromMilliseconds(250);
    private const int PilotTokenBytes = 32;
    private const int SignalFieldChunksPerPoll = 8;

    private readonly Role role;
    private readonly int port;
    private readonly string endpointLabel = "localhost";
    private readonly bool useLanSwarmFanOut;
    private readonly Node? owner;
    private readonly LiteNetTransport? transport;
    private readonly string? failure;
    private readonly byte[] outgoingState = new byte[24];
    private readonly byte[] outgoingInput = new byte[10];
    private readonly byte requestedSeat;
    private readonly byte[]? pilotToken;
    private readonly int[] seatPeers = new int[DemoSwarmProtocol.MaxSeats];
    private readonly Dictionary<int, byte> peerSeats = new();
    private readonly Dictionary<int, long> awaitingHello = new();
    private readonly DemoSwarmPosition[] swarmPositions = new DemoSwarmPosition[DemoSwarmProtocol.MaxSeats];
    private readonly DemoSwarmProtocol.SnapshotReader swarmReader = new();
    private readonly List<int> expiredPeers = new();
    private readonly List<NetPeer> statsPeers = new();
    private DemoServerStats serverStats;
    private long serverStatsPublishedAt;
    private long serverStatsSentAt;
    private long lastServerSampleSentAt;
    private uint serverStatsSequence;
    private DemoServerStats remoteServerStats;
    private uint remoteServerStatsSequence;
    private long remoteServerStatsReceivedAt;
    private DemoSwarmProtocol.SignalFieldSender? signalFieldSender;
    private DemoSwarmProtocol.SignalFieldReader? signalFieldReader;
    private long signalFieldStartedAt;
    private bool signalFieldReady;
    private bool helloSent;
    private bool accepted;
    private bool hasSwarmPositions;
    private int swarmPositionCount;
    private uint swarmSequence;
    private long lastSwarmSent;
    private long lastLanBotSwarmSent;
    private int driver;
    private bool hasState;
    private long lastStateSent;
    private bool inputSent;
    private long lastInputSent;
    private long lastDriverInput;
    private long lastDriverPulse;
    private float sentX;
    private float sentZ;
    private bool disposed;

    public DemoLink() : this(null, OS.GetCmdlineUserArgs()) { }

    public DemoLink(Node owner) : this(owner, OS.GetCmdlineUserArgs()) { }

    private DemoLink(Node? owner, string[] arguments)
    {
        this.owner = owner;
        if (owner != null)
            owner.TreeExiting += Dispose;

        (role, port, failure) = ParseRole(arguments);
        IsSwarm = Array.IndexOf(arguments, "--demo-swarm") >= 0;
        foreach (string argument in arguments)
        {
            if (!IsSwarm || (argument != "--demo-bot" && !argument.StartsWith("--demo-bot=", StringComparison.Ordinal)))
                continue;
            if (role != Role.Client || requestedSeat != 0 ||
                argument.Length <= 11 || !byte.TryParse(argument.AsSpan(11), NumberStyles.None,
                    CultureInfo.InvariantCulture, out requestedSeat) || requestedSeat is 0 or > MaxBots)
            {
                failure = $"Choose one bot seat from 1 to {MaxBots} with --demo-swarm and --demo-join.";
                return;
            }
        }
        if (failure != null)
            return;
        var (lanAddress, lanError) = ParseLanAddress(arguments,
            IsSwarm && role == Role.Dedicated, IsSwarm && role == Role.Client && requestedSeat == 0);
        if (lanError != null)
        {
            failure = lanError;
            return;
        }
        if (role == Role.Local)
            return;

        if (lanAddress != null)
        {
            string? credential = System.Environment.GetEnvironmentVariable("EGP_DEMO_PILOT_TOKEN");
            var secret = new byte[PilotTokenBytes];
            if (credential?.Length != PilotTokenBytes * 2 ||
                Convert.FromHexString(credential.AsSpan(), secret, out _, out _) != System.Buffers.OperationStatus.Done)
            {
                failure = "Set the same private EGP_DEMO_PILOT_TOKEN on the LAN authority and human client.";
                return;
            }
            pilotToken = secret;
        }

        if (lanAddress != null)
            endpointLabel = lanAddress.ToString();
        useLanSwarmFanOut = role == Role.Dedicated && lanAddress != null;
        var link = new LiteNetTransport { EnableServerRelay = false };
        string key = IsSwarm ? DemoSwarmProtocol.ConnectionKey : ConnectionKey;
        int capacity = IsSwarm ? DemoSwarmProtocol.MaxSeats - (role == Role.Listen ? 1 : 0) : 1;
        // Only the dedicated authority and its human client use the field channel.
        byte channels = IsSwarm && (role == Role.Dedicated || role == Role.Client && requestedSeat == 0)
            ? (byte)2 : (byte)1;
        Error result = (role == Role.Client, lanAddress) switch
        {
            (true, null) => link.CreateClient("127.0.0.1", port, key, channelsCount: channels),
            (true, { } address) => link.CreateBoundIpv4Client(address, address, port, key, channelsCount: channels),
            (false, null) => link.CreateLoopbackServer(port, maxClients: capacity, connectionKey: key, channelsCount: channels),
            (false, { } address) => link.CreateBoundIpv4Server(address, port, capacity, key, channelsCount: channels),
        };
        if (result != Error.Ok)
        {
            failure = $"LiteNet could not {(role == Role.Client ? "join" : "host")} {endpointLabel}:{port} ({result}).";
            link.Free();
            return;
        }

        transport = link;
        link.PeerConnected += OnPeerConnected;
        link.PeerDisconnected += OnPeerDisconnected;
    }

    public bool IsAuthority => !disposed && failure == null && role is Role.Local or Role.Listen or Role.Dedicated;
    public bool IsDedicated => role == Role.Dedicated;
    public bool IsSwarm { get; }
    public bool HasSignalField => !disposed && signalFieldReader?.HasComplete == true;
    public bool HasHumanDriver => IsAuthority && (role == Role.Listen || (role == Role.Dedicated && driver != 0));
    public int BotCount { get; private set; }
    public bool IsConnected => !disposed &&
        (role == Role.Client ? transport?.Status == LiteNetConnectionStatus.Connected && (!IsSwarm || accepted)
            : driver != 0 || BotCount != 0);
    public int BoundPort => !disposed && role is Role.Listen or Role.Dedicated ? transport?.NetManager?.LocalPort ?? 0 : 0;
    public DemoServerStats? RemoteServerStats => !disposed && remoteServerStatsReceivedAt != 0 &&
        Stopwatch.GetElapsedTime(remoteServerStatsReceivedAt) < StatsLifetime ? remoteServerStats : null;

    public string Status
    {
        get
        {
            if (disposed)
                return "Session closed";
            if (failure != null)
                return failure;
            if (IsSwarm && role is Role.Listen or Role.Dedicated)
                return $"{(role == Role.Listen ? "Hosting" : "Dedicated")} on {endpointLabel}:{BoundPort} · Bots {BotCount}/{MaxBots}";
            return role switch
            {
                Role.Local => "Local session",
                Role.Listen => $"Hosting on localhost:{BoundPort}" + (IsConnected ? " · Client joined" : " · Waiting for client"),
                Role.Dedicated => $"Dedicated on localhost:{BoundPort}" + (IsConnected ? " · Client joined" : " · Waiting for client"),
                Role.Client when IsConnected => $"Joined {endpointLabel}:{port}",
                Role.Client when transport?.Status == LiteNetConnectionStatus.Connecting ||
                    (IsSwarm && transport?.Status == LiteNetConnectionStatus.Connected) => $"Joining {endpointLabel}:{port}",
                _ => $"Disconnected from {endpointLabel}:{port}"
            };
        }
    }

    public event Action<float, float, int, bool, bool>? StateReceived;
    public event Action<float, float, bool>? InputReceived;
    public event Action<bool, bool, bool, bool, float, float, float>? CalibrationReceived;
    public event Action<int, bool>? BotConnectionChanged;
    public event Action<int, float, float, bool>? BotInputReceived;
    public event Action<ReadOnlyMemory<DemoSwarmPosition>>? SwarmReceived;
    /// <summary>Reports a complete field. Its memory is retained until the next completed callback. Empty marks disconnect.</summary>
    public event Action<ReadOnlyMemory<ushort>>? SignalFieldReceived;

    /// <summary>Copies one exact field for the dedicated human client, with strengths from 0 through 511.</summary>
    public void PublishSignalField(ReadOnlySpan<ushort> strengths)
    {
        if (IsSwarm && IsDedicated && IsAuthority && transport != null && strengths.Length == SignalFieldCount)
            (signalFieldSender ??= new()).Publish(strengths);
    }

    /// <summary>Reads transport-wide session totals and measured RTT for connected transport peers.</summary>
    /// <remarks>Reliable loss signals count ACK gaps and do not measure total packet loss.</remarks>
    public DemoNetworkStats GetNetworkStats()
    {
        if (disposed || transport?.NetManager is not { } manager)
            return default;

        manager.GetPeers(statsPeers, ConnectionState.Connected);
        long totalRtt = 0;
        int measured = 0;
        foreach (var peer in statsPeers)
        {
            int rtt = peer.RoundTripTime;
            // LiteNet reports zero before a sample and does not expose whether zero was measured.
            if (rtt <= 0)
                continue;
            totalRtt += rtt;
            measured++;
        }
        double? rttMs = measured == 0 ? null : (double)totalRtt / measured;
        int peerCount = statsPeers.Count;
        statsPeers.Clear();
        if (!manager.EnableStatistics)
            return new DemoNetworkStats(peerCount, rttMs, null, null, null, null, null);

        var stats = manager.Statistics;
        return new DemoNetworkStats(peerCount, rttMs, stats.BytesReceived, stats.BytesSent,
            stats.PacketsReceived, stats.PacketsSent, stats.PacketLoss);
    }

    /// <summary>Makes a recent authoritative performance sample available to the swarm human client.</summary>
    public void PublishServerStats(float? renderFps, float? physicsTicksPerSecond, long physicsTick)
    {
        if (!IsSwarm || !IsAuthority || transport == null || physicsTick < 0 ||
            !DemoSwarmProtocol.ValidRate(renderFps) || !DemoSwarmProtocol.ValidRate(physicsTicksPerSecond))
            return;

        serverStats = new DemoServerStats(renderFps, physicsTicksPerSecond, physicsTick, GetNetworkStats());
        serverStatsPublishedAt = Stopwatch.GetTimestamp();
    }

    /// <summary>Call on the main thread before processing input and advancing the simulation.</summary>
    public void Poll()
    {
        if (disposed || transport == null)
            return;

        transport.Poll();
        int packetBudget = IsSwarm ? 2048 : 64;
        for (int i = 0; !disposed && i < packetBudget && transport.AvailablePacketCount != 0; i++)
        {
            byte[] packet = transport.GetNextPacket(out int peer, out byte channel, out LiteNetTransferMode mode);
            if (channel == 0)
                Receive(packet, peer, mode);
            else if (IsSwarm && channel == DemoSwarmProtocol.SignalFieldChannel && mode == LiteNetTransferMode.Reliable)
                ReceiveSignalField(packet, peer);
        }

        if (!disposed && lastDriverInput != 0 && Stopwatch.GetElapsedTime(lastDriverInput) >= DriveTimeout)
        {
            lastDriverInput = 0;
            InputReceived?.Invoke(0, 0, false);
        }

        if (!disposed && IsSwarm)
        {
            PollSwarm();
            SendServerStats();
            SendSignalField();
        }

        if (!disposed && IsAuthority && driver != 0 && hasState &&
            (lastStateSent == 0 || Stopwatch.GetElapsedTime(lastStateSent) >= DriverStateInterval))
        {
            if (transport.Send(outgoingState, driver, mode: LiteNetTransferMode.UnreliableOrdered) == Error.Ok)
                lastStateSent = Stopwatch.GetTimestamp();
        }
    }

    /// <summary>Stores a complete swarm snapshot. Each position must have a distinct seat.</summary>
    public void PublishSwarm(ReadOnlySpan<DemoSwarmPosition> positions)
    {
        if (!IsSwarm || !IsAuthority || transport == null || positions.Length > swarmPositions.Length)
            return;
        Span<bool> seen = stackalloc bool[DemoSwarmProtocol.MaxSeats];
        seen.Clear();
        foreach (var position in positions)
        {
            if (position.Seat > MaxBots || seen[position.Seat] || !float.IsFinite(position.X) || !float.IsFinite(position.Z))
                return;
            seen[position.Seat] = true;
        }
        if (IsDedicated && !HasHumanDriver && seen[0])
        {
            swarmPositionCount = 0;
            foreach (var position in positions)
                if (position.Seat != 0)
                    swarmPositions[swarmPositionCount++] = position;
        }
        else
        {
            positions.CopyTo(swarmPositions);
            swarmPositionCount = positions.Length;
        }
        hasSwarmPositions = true;
    }

    /// <summary>Stores the latest authoritative snapshot for the current and any late-joining driver.</summary>
    public void Publish(float x, float z, int recovered, bool calibrated, bool complete)
    {
        if (!IsAuthority || transport == null || !float.IsFinite(x) || !float.IsFinite(z) || recovered is < 0 or > 3)
            return;

        outgoingState[0] = StatePacket;
        WriteAxes(outgoingState, x, z);
        outgoingState[9] = (byte)recovered;
        outgoingState[10] = (byte)((calibrated ? 1 : 0) | (complete ? 2 : 0));
        hasState = true;
    }

    /// <summary>Includes the authority's rig and timing indication in the next gameplay snapshot.</summary>
    public void PublishCalibration(bool open, bool ready, bool inFlight, bool missed, float gateY, float puckX, float puckY)
    {
        if (!IsAuthority || transport == null || !float.IsFinite(gateY) || !float.IsFinite(puckX) || !float.IsFinite(puckY))
            return;

        outgoingState[11] = (byte)((open ? 1 : 0) | (ready ? 2 : 0) | (inFlight ? 4 : 0) | (missed ? 8 : 0));
        BinaryPrimitives.WriteSingleLittleEndian(outgoingState.AsSpan(12), gateY);
        BinaryPrimitives.WriteSingleLittleEndian(outgoingState.AsSpan(16), puckX);
        BinaryPrimitives.WriteSingleLittleEndian(outgoingState.AsSpan(20), puckY);
    }

    /// <summary>Sends changed controls and every pulse edge reliably, including the return to neutral.</summary>
    public void SendInput(float x, float z, bool pulse)
    {
        if (disposed || role != Role.Client || !IsConnected || transport == null || !float.IsFinite(x) || !float.IsFinite(z))
            return;

        x = Math.Clamp(x, -1f, 1f);
        z = Math.Clamp(z, -1f, 1f);
        if (!pulse && inputSent && x == sentX && z == sentZ &&
            (requestedSeat != 0 || Stopwatch.GetElapsedTime(lastInputSent) < DriveHeartbeat))
            return;

        outgoingInput[0] = InputPacket;
        WriteAxes(outgoingInput, x, z);
        outgoingInput[9] = pulse ? (byte)1 : (byte)0;
        if (transport.Send(outgoingInput, Host) == Error.Ok)
        {
            (inputSent, sentX, sentZ) = (true, x, z);
            lastInputSent = Stopwatch.GetTimestamp();
        }
    }

    private void PollSwarm()
    {
        if (transport == null)
            return;
        if (role == Role.Client)
        {
            if (!helloSent && transport.Status == LiteNetConnectionStatus.Connected)
            {
                byte[] hello = new byte[2 + (pilotToken?.Length ?? 0)];
                hello[0] = DemoSwarmProtocol.Hello;
                hello[1] = requestedSeat;
                pilotToken?.CopyTo(hello, 2);
                helloSent = transport.Send(hello, Host) == Error.Ok;
            }
            if (accepted && requestedSeat == 0 && !signalFieldReady)
                signalFieldReady = transport.Send(new[] { DemoSwarmProtocol.SignalField }, Host,
                    DemoSwarmProtocol.SignalFieldChannel) == Error.Ok;
            return;
        }

        foreach (var (peer, connectedAt) in awaitingHello)
        {
            if (Stopwatch.GetElapsedTime(connectedAt) >= HelloTimeout)
                expiredPeers.Add(peer);
        }
        foreach (int peer in expiredPeers)
        {
            awaitingHello.Remove(peer);
            transport.DisconnectPeer(peer, force: true);
        }
        expiredPeers.Clear();

        if (!hasSwarmPositions || peerSeats.Count == 0)
            return;
        if (useLanSwarmFanOut)
        {
            SendLanSwarm(transport);
            return;
        }
        if (lastSwarmSent != 0 && Stopwatch.GetElapsedTime(lastSwarmSent) < StateInterval)
            return;

        lastSwarmSent = Stopwatch.GetTimestamp();
        uint sequence = unchecked(++swarmSequence);
        int chunks = DemoSwarmProtocol.ChunkCount(swarmPositionCount);
        for (int index = 0; index < chunks; index++)
        {
            byte[] packet = EncodeSwarmRosterChunk(sequence, index, chunks);
            foreach (int peer in peerSeats.Keys)
                transport.Send(packet, peer, mode: LiteNetTransferMode.Unreliable);
        }
    }

    private byte[] EncodeSwarmRosterChunk(uint sequence, int index, int chunks)
    {
        int first = index * DemoSwarmProtocol.RowsPerChunk;
        int count = Math.Min(swarmPositionCount - first, DemoSwarmProtocol.RowsPerChunk);
        return DemoSwarmProtocol.EncodeChunk(sequence, index, chunks, swarmPositions.AsSpan(first, count));
    }

    internal static int LanObserverSeat(ReadOnlySpan<int> connectedPeers)
    {
        for (int seat = 1; seat < connectedPeers.Length; seat++)
            if (connectedPeers[seat] != 0)
                return seat;
        return 0;
    }

    private void SendLanSwarm(LiteNetTransport link)
    {
        long now = Stopwatch.GetTimestamp();
        bool sendHuman = driver != 0 && (lastSwarmSent == 0 || Stopwatch.GetElapsedTime(lastSwarmSent, now) >= StateInterval);
        bool sendBots = BotCount > 0 && (lastLanBotSwarmSent == 0 ||
            Stopwatch.GetElapsedTime(lastLanBotSwarmSent, now) >= LanBotSnapshotInterval);
        if (!sendHuman && !sendBots)
            return;

        if (sendHuman)
            lastSwarmSent = now;
        if (sendBots)
            lastLanBotSwarmSent = now;
        int observerSeat = sendBots ? LanObserverSeat(seatPeers) : 0;
        uint sequence = unchecked(++swarmSequence);
        if (sendHuman || observerSeat != 0)
        {
            int chunks = DemoSwarmProtocol.ChunkCount(swarmPositionCount);
            for (int index = 0; index < chunks; index++)
            {
                byte[] packet = EncodeSwarmRosterChunk(sequence, index, chunks);
                if (sendHuman)
                    link.Send(packet, driver, mode: LiteNetTransferMode.Unreliable);
                if (observerSeat != 0)
                    link.Send(packet, seatPeers[observerSeat], mode: LiteNetTransferMode.Unreliable);
            }
        }
        if (!sendBots)
            return;

        for (int index = 0; index < swarmPositionCount; index++)
        {
            int seat = swarmPositions[index].Seat;
            if (seat == 0 || seat == observerSeat || seatPeers[seat] == 0)
                continue;
            byte[] packet = DemoSwarmProtocol.EncodeChunk(sequence, 0, 1, swarmPositions.AsSpan(index, 1));
            link.Send(packet, seatPeers[seat], mode: LiteNetTransferMode.Unreliable);
        }
    }

    private void ReceiveHello(int peer, byte seat, ReadOnlySpan<byte> credential)
    {
        if (transport == null)
            return;
        bool authorized = seat == 0 && pilotToken is not null
            ? CryptographicOperations.FixedTimeEquals(credential, pilotToken)
            : credential.IsEmpty;
        if (peerSeats.TryGetValue(peer, out byte existing))
        {
            if (existing == seat && authorized)
                transport.Send(new[] { DemoSwarmProtocol.Accepted, seat }, peer);
            return;
        }
        if (!awaitingHello.Remove(peer))
            return;
        if (!authorized || seat > MaxBots || (seat == 0 && role != Role.Dedicated) || seatPeers[seat] != 0 ||
            transport.Send(new[] { DemoSwarmProtocol.Accepted, seat }, peer) != Error.Ok)
        {
            transport.DisconnectPeer(peer, force: true);
            return;
        }

        peerSeats.Add(peer, seat);
        seatPeers[seat] = peer;
        if (!useLanSwarmFanOut || seat == 0)
            lastSwarmSent = 0;
        if (seat == 0)
        {
            driver = peer;
            lastStateSent = 0;
            serverStatsSentAt = 0;
            lastServerSampleSentAt = 0;
            signalFieldStartedAt = 0;
        }
        else
        {
            BotCount++;
            BotConnectionChanged?.Invoke(seat, true);
        }
    }

    private void SendServerStats()
    {
        if (transport == null || !IsAuthority || driver == 0 || serverStatsPublishedAt == lastServerSampleSentAt ||
            Stopwatch.GetElapsedTime(serverStatsPublishedAt) >= StatsLifetime ||
            (serverStatsSentAt != 0 && Stopwatch.GetElapsedTime(serverStatsSentAt) < StatsInterval))
            return;

        byte[] packet = DemoSwarmProtocol.EncodeServerStats(unchecked(++serverStatsSequence), serverStats);
        serverStatsSentAt = Stopwatch.GetTimestamp();
        if (transport.Send(packet, driver, mode: LiteNetTransferMode.Unreliable) == Error.Ok)
            lastServerSampleSentAt = serverStatsPublishedAt;
    }

    private void SendSignalField()
    {
        if (transport == null || !IsDedicated || driver == 0 || !signalFieldReady || signalFieldSender is not { } sender)
            return;
        if (!sender.HasChunk && (signalFieldStartedAt == 0 || Stopwatch.GetElapsedTime(signalFieldStartedAt) >= SignalFieldInterval) &&
            sender.TryStart())
            signalFieldStartedAt = Stopwatch.GetTimestamp();

        for (int i = 0; i < SignalFieldChunksPerPoll && sender.HasChunk; i++)
        {
            if (transport.Send(sender.CurrentChunk(), driver, DemoSwarmProtocol.SignalFieldChannel) != Error.Ok)
                break;
            sender.Advance();
        }
    }

    private void ReceiveSignalField(byte[] packet, int peer)
    {
        if (IsDedicated && peer != 0 && peer == driver)
        {
            // The client has consumed the channel-0 seat acceptance before it opens channel 1.
            if (packet.Length == 1 && packet[0] == DemoSwarmProtocol.SignalField)
                signalFieldReady = true;
            else if (signalFieldReady && DemoSwarmProtocol.TryReadSignalFieldAck(packet, out uint acknowledged))
                signalFieldSender?.Acknowledge(acknowledged);
            return;
        }
        if (role != Role.Client || requestedSeat != 0 || peer != Host || !signalFieldReady || transport == null)
            return;
        if ((signalFieldReader ??= new()).Receive(packet, out uint epoch, out var strengths))
        {
            transport.Send(DemoSwarmProtocol.EncodeSignalFieldAck(epoch), Host, DemoSwarmProtocol.SignalFieldChannel);
            SignalFieldReceived?.Invoke(strengths);
        }
    }

    private void Receive(byte[] packet, int peer, LiteNetTransferMode mode)
    {
        if (IsSwarm && IsAuthority && mode == LiteNetTransferMode.Reliable &&
            packet.Length is 2 or (2 + PilotTokenBytes) && packet[0] == DemoSwarmProtocol.Hello)
        {
            ReceiveHello(peer, packet[1], packet.AsSpan(2));
            return;
        }
        if (IsSwarm && role == Role.Client && peer == Host)
        {
            if (mode == LiteNetTransferMode.Reliable && packet.Length == 2 &&
                packet[0] == DemoSwarmProtocol.Accepted && packet[1] == requestedSeat && helloSent)
                accepted = true;
            if (!accepted)
                return;
            if (mode == LiteNetTransferMode.Unreliable)
            {
                if (requestedSeat == 0 && DemoSwarmProtocol.TryReadServerStats(packet, out uint sequence, out var stats) &&
                    (remoteServerStatsReceivedAt == 0 || DemoSwarmProtocol.IsNewer(sequence, remoteServerStatsSequence)))
                {
                    remoteServerStats = stats;
                    remoteServerStatsSequence = sequence;
                    remoteServerStatsReceivedAt = Stopwatch.GetTimestamp();
                    return;
                }
                if (swarmReader.Receive(packet) is { } positions)
                    SwarmReceived?.Invoke(positions);
                return;
            }
        }

        if (IsAuthority && (IsSwarm ? peerSeats.ContainsKey(peer) : peer == driver) &&
            mode == LiteNetTransferMode.Reliable &&
            packet.Length == outgoingInput.Length && packet[0] == InputPacket && packet[9] <= 1 &&
            ReadAxes(packet, out float inputX, out float inputZ) && Math.Abs(inputX) <= 1f && Math.Abs(inputZ) <= 1f)
        {
            if (IsSwarm && peerSeats[peer] != 0)
                BotInputReceived?.Invoke(peerSeats[peer], inputX, inputZ, packet[9] == 1);
            else
            {
                long now = Stopwatch.GetTimestamp();
                lastDriverInput = now;
                bool pulse = packet[9] == 1 && (lastDriverPulse == 0 ||
                    Stopwatch.GetElapsedTime(lastDriverPulse, now) >= PulseCooldown);
                if (pulse)
                    lastDriverPulse = now;
                InputReceived?.Invoke(inputX, inputZ, pulse);
            }
        }
        else if (role == Role.Client && peer == Host && mode == LiteNetTransferMode.UnreliableOrdered &&
            packet.Length == outgoingState.Length && packet[0] == StatePacket && packet[9] <= 3 && packet[10] <= 3 &&
            packet[11] <= 15 && ReadAxes(packet, out float stateX, out float stateZ))
        {
            float gateY = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(12));
            float puckX = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(16));
            float puckY = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(20));
            if (!float.IsFinite(gateY) || !float.IsFinite(puckX) || !float.IsFinite(puckY))
                return;

            StateReceived?.Invoke(stateX, stateZ, packet[9], (packet[10] & 1) != 0, (packet[10] & 2) != 0);
            if (!disposed)
                CalibrationReceived?.Invoke((packet[11] & 1) != 0, (packet[11] & 2) != 0, (packet[11] & 4) != 0,
                    (packet[11] & 8) != 0, gateY, puckX, puckY);
        }
    }

    private void OnPeerConnected(int peer)
    {
        if (IsAuthority)
        {
            if (IsSwarm)
            {
                awaitingHello[peer] = Stopwatch.GetTimestamp();
                return;
            }
            driver = peer;
            lastStateSent = 0;
        }
        else
        {
            inputSent = false;
        }
    }

    private void OnPeerDisconnected(int peer)
    {
        if (IsSwarm && IsAuthority)
        {
            awaitingHello.Remove(peer);
            if (!peerSeats.Remove(peer, out byte seat))
                return;
            seatPeers[seat] = 0;
            if (seat != 0)
            {
                BotCount--;
                BotConnectionChanged?.Invoke(seat, false);
                return;
            }
        }
        if (IsAuthority && peer == driver)
        {
            driver = 0;
            lastDriverInput = lastDriverPulse = 0;
            if (IsDedicated)
            {
                int human = Array.FindIndex(swarmPositions, 0, swarmPositionCount, static row => row.Seat == 0);
                if (human >= 0)
                {
                    swarmPositionCount--;
                    Array.Copy(swarmPositions, human + 1, swarmPositions, human, swarmPositionCount - human);
                }
            }
            signalFieldReady = false;
            signalFieldSender?.ResetPeer();
            InputReceived?.Invoke(0, 0, false);
        }
        else
        {
            inputSent = false;
            helloSent = false;
            accepted = false;
            signalFieldReady = false;
            swarmReader.Reset();
            remoteServerStatsReceivedAt = 0;
            bool cleared = signalFieldReader?.HasComplete == true;
            signalFieldReader?.Reset();
            if (cleared)
                SignalFieldReceived?.Invoke(ReadOnlyMemory<ushort>.Empty);
        }
    }

    public void Dispose()
    {
        if (disposed)
            return;
        disposed = true;
        driver = 0;
        BotCount = 0;
        peerSeats.Clear();
        awaitingHello.Clear();
        if (owner != null)
            owner.TreeExiting -= Dispose;
        if (transport == null)
            return;

        transport.PeerConnected -= OnPeerConnected;
        transport.PeerDisconnected -= OnPeerDisconnected;
        transport.Close();
        transport.Free();
    }

    private static void WriteAxes(byte[] packet, float x, float z)
    {
        BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(1), x);
        BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(5), z);
    }

    private static bool ReadAxes(byte[] packet, out float x, out float z)
    {
        x = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(1));
        z = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(5));
        return float.IsFinite(x) && float.IsFinite(z);
    }

    internal static (IPAddress? Address, string? Error) ParseLanAddress(string[] arguments,
        bool allowBind, bool allowConnect)
    {
        IPAddress? endpoint = null;
        foreach (string argument in arguments)
        {
            int separator = argument.IndexOf('=');
            string option = separator < 0 ? argument : argument[..separator];
            if (option is not ("--demo-bind" or "--demo-connect"))
                continue;
            if (endpoint != null || (option == "--demo-bind" ? !allowBind : !allowConnect))
                return (null, "Use --demo-bind for a dedicated swarm server or --demo-connect for the PC human swarm client.");
            if (separator < 0 || !TryReadPrivateIpv4(argument[(separator + 1)..], out endpoint))
                return (null, $"{option} requires the PC's private IPv4 address in dotted decimal.");
        }
        return (endpoint, null);
    }

    private static bool TryReadPrivateIpv4(string text, out IPAddress? address)
    {
        if (!IPAddress.TryParse(text, out address) || address.AddressFamily != AddressFamily.InterNetwork ||
            address.ToString() != text)
            return false;

        byte[] octets = address.GetAddressBytes();
        return octets[0] == 10 || (octets[0] == 172 && octets[1] is >= 16 and <= 31) ||
            (octets[0] == 192 && octets[1] == 168);
    }

    private static (Role Role, int Port, string? Error) ParseRole(string[] arguments)
    {
        Role selected = Role.Local;
        int port = 0;
        foreach (string argument in arguments)
        {
            int separator = argument.IndexOf('=');
            string option = separator >= 0 ? argument[..separator] : argument;
            Role candidate = option switch
            {
                "--demo-host" => Role.Listen,
                "--demo-dedicated" => Role.Dedicated,
                "--demo-join" => Role.Client,
                _ => Role.Local
            };
            if (candidate == Role.Local)
                continue;
            if (selected != Role.Local)
                return (Role.Invalid, 0, "Choose one demo network role.");
            if (separator < 0 || !int.TryParse(argument.AsSpan(separator + 1), NumberStyles.None, CultureInfo.InvariantCulture, out port) ||
                port < (candidate == Role.Client ? 1 : 0) || port > ushort.MaxValue)
                return (Role.Invalid, 0, $"{option} requires a valid UDP port.");
            selected = candidate;
        }
        return (selected, port, null);
    }
}
