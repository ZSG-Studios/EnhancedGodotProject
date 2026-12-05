using System.Net;
using System.Net.Sockets;
using System.Numerics;
using LiteNetLib;

namespace Egp.Validation;

internal sealed class BotPeer(byte seat, FrameObservation? observer = null, bool allowSingleSeatRoster = false) : INetEventListener, IDisposable
{
    private NetManager? manager;
    private NetPeer? host;
    private bool intentionalClose;
    private readonly Patrol patrol = new(seat);
    private Vector2 lastAxes;
    private bool sentAxes;

    public byte Seat { get; } = seat;
    public int PeerId { get; private set; }
    public int Port => manager?.LocalPort ?? 0;
    public int RoundTripTime => host?.RoundTripTime ?? 0;
    public bool Admitted { get; private set; }
    public bool Moved => patrol.Moved;
    public string? Failure { get; private set; }
    public bool RetryableFailure { get; private set; }

    public void Start(int port)
    {
        manager = new NetManager(this)
        {
            AutoRecycle = true,
            IPv6Enabled = false,
            ChannelsCount = Egp.Demo.DemoSwarmProtocol.SignalFieldChannel + 1,
            MaxPacketPerManualReceive = 96,
            PingInterval = 500,
            DisconnectTimeout = 10_000,
        };
        if (!manager.StartInManualMode(IPAddress.Loopback, IPAddress.IPv6Loopback, 0))
            throw new InvalidOperationException($"Seat {Seat} could not bind an IPv4 loopback socket.");
        host = manager.Connect(IPAddress.Loopback.ToString(), port, SwarmWire.Key)
            ?? throw new InvalidOperationException($"Seat {Seat} could not start its handshake.");
    }

    public void Pump(float elapsedMs)
    {
        manager?.PollEvents();
        manager?.ManualUpdate(elapsedMs);
    }

    public void Drive(long now)
    {
        if (!Admitted || intentionalClose)
            return;
        Vector2 axes = patrol.Axes(now);
        if (sentAxes && Vector2.DistanceSquared(lastAxes, axes) < 0.0025f)
            return;
        lastAxes = axes;
        sentAxes = true;
        Span<byte> payload = stackalloc byte[10];
        SwarmWire.WriteInput(payload, axes);
        Send(payload);
    }

    public void BeginClose()
    {
        intentionalClose = true;
        host?.Disconnect();
    }

    public void Dispose()
    {
        intentionalClose = true;
        manager?.Stop(sendDisconnectMessages: true);
        manager = null;
    }

    private void Send(ReadOnlySpan<byte> payload)
    {
        Span<byte> data = stackalloc byte[SwarmWire.EnvelopeSize + payload.Length];
        SwarmWire.WriteEnvelope(data, PeerId, payload);
        host!.Send(data, SwarmWire.Channel, DeliveryMethod.ReliableOrdered);
    }

    public void OnPeerConnected(NetPeer peer) { }

    public void OnPeerDisconnected(NetPeer peer, DisconnectInfo info)
    {
        if (!intentionalClose && ReferenceEquals(host, peer))
        {
            Failure = $"Seat {Seat} disconnected ({info.Reason}).";
            RetryableFailure = info.Reason is DisconnectReason.Timeout or DisconnectReason.ConnectionFailed or
                DisconnectReason.ConnectionRejected or DisconnectReason.RemoteConnectionClose or DisconnectReason.PeerNotFound or
                DisconnectReason.HostUnreachable or DisconnectReason.NetworkUnreachable;
        }
    }

    public void OnNetworkReceive(NetPeer peer, NetPacketReader reader, byte channel, DeliveryMethod delivery)
    {
        if (Failure != null || !ReferenceEquals(host, peer) || channel != SwarmWire.Channel)
            return;
        ReadOnlySpan<byte> data = reader.GetRemainingBytesSpan();
        if (PeerId == 0)
        {
            if (delivery == DeliveryMethod.ReliableOrdered && SwarmWire.TryReadAssignment(data, out int id))
            {
                PeerId = id;
                Send([SwarmWire.Hello, Seat]);
            }
            return;
        }
        if (!SwarmWire.TryReadHostEnvelope(data, out var payload))
            return;
        if (delivery == DeliveryMethod.ReliableOrdered && payload.Length == 2 && payload[0] == SwarmWire.Ack)
        {
            if (payload[1] == Seat)
                Admitted = true;
            else
                Failure = $"The host granted seat {payload[1]} to bot {Seat}.";
            return;
        }
        if (!Admitted || delivery != DeliveryMethod.Unreliable || !SwarmWire.TryReadSnapshot(payload, out var chunk))
            return;

        observer?.AcceptRoster(Seat, chunk, allowSingleSeatRoster);
        for (int i = 0; i < chunk.Rows.Length; i += SwarmWire.PositionSize)
        {
            if (chunk.Rows[i] != Seat || !SnapshotChunk.TryReadPosition(chunk.Rows[i..], out Vector2 position))
                continue;
            patrol.Observe(chunk.Sequence, position, System.Diagnostics.Stopwatch.GetTimestamp());
            return;
        }
    }

    public void OnNetworkError(IPEndPoint endPoint, SocketError error)
    {
        if (!intentionalClose)
        {
            Failure = $"Seat {Seat} socket error {error}.";
            RetryableFailure = error is SocketError.ConnectionReset or SocketError.TimedOut or
                SocketError.HostUnreachable or SocketError.NetworkUnreachable;
        }
    }

    public void OnNetworkReceiveUnconnected(IPEndPoint remote, NetPacketReader reader, UnconnectedMessageType type) { }
    public void OnNetworkLatencyUpdate(NetPeer peer, int latency) { }
    public void OnConnectionRequest(ConnectionRequest request) => request.Reject();
}
