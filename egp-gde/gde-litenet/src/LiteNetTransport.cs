using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using Godot;
using LiteNetLib;
using LiteNetLib.Utils;

namespace GodotLiteNet;

/// <summary>How a packet is delivered.</summary>
public enum LiteNetTransferMode
{
    /// <summary>Arrives, in order, eventually.</summary>
    Reliable = 0,
    /// <summary>May arrive late or never; never blocks later packets.</summary>
    Unreliable = 1,
    /// <summary>May be dropped, but never delivered out of order.</summary>
    UnreliableOrdered = 2,
}

/// <summary>State of a transport.</summary>
public enum LiteNetConnectionStatus
{
    /// <summary>Not hosting and not connected.</summary>
    Disconnected = 0,
    /// <summary>A client that has not completed its handshake yet.</summary>
    Connecting = 1,
    /// <summary>Hosting, or a client that completed its handshake.</summary>
    Connected = 2,
}

/// <summary>
/// LiteNetLib 2.x transport node. This engine has no MultiplayerPeer or RPC layer, so the transport
/// is self-contained: the game polls it each frame, reads packets with their sender, and sends to a
/// peer by id. A host relays client-to-client traffic, assigns every client a unique id, and supports
/// channels and delivery modes.
/// </summary>
[GlobalClass]
public partial class LiteNetTransport : Node, INetEventListener
{
    /// <summary>Id of the host, as a sender or a target.</summary>
    public const int TargetPeerServer = 1;

    /// <summary>Target that means every peer.</summary>
    public const int TargetPeerBroadcast = 0;

    private const byte ControlPacketAssignId = 1;
    private const byte ControlPacketPeerConnected = 2;
    private const byte ControlPacketPeerDisconnected = 3;
    private const byte ControlPacketRelayPayload = 4;
    private const byte ControlPacketUserPayload = 5;

    /// <summary>Largest payload accepted; LiteNetLib fragments reliable packets itself.</summary>
    public const int MaxPacketSize = ushort.MaxValue;
    private const int PayloadHeaderSize = sizeof(byte) + sizeof(int) + sizeof(ushort);

    private readonly struct IncomingPacket
    {
        public readonly byte[] Data;
        public readonly int SenderPeerId;
        public readonly byte Channel;
        public readonly LiteNetTransferMode Mode;

        public IncomingPacket(byte[] data, int senderPeerId, byte channel, LiteNetTransferMode mode)
        {
            Data = data;
            SenderPeerId = senderPeerId;
            Channel = channel;
            Mode = mode;
        }
    }

    private NetManager? _netManager;
    private NetManager? _pollingManager;
    private readonly NetDataWriter _writer = new();
    private readonly Queue<IncomingPacket> _incomingPackets = new();

    private readonly Dictionary<int, NetPeer> _idToPeer = new();
    private readonly Dictionary<NetPeer, int> _peerToId = new(ReferenceEqualityComparer.Instance);
    private readonly HashSet<NetPeer> _admittedPeers = new(ReferenceEqualityComparer.Instance);
    private readonly HashSet<int> _knownRemotePeers = new();

    private LiteNetConnectionStatus _connectionStatus = LiteNetConnectionStatus.Disconnected;
    private int _uniqueId;
    private bool _isServer;
    private bool _refuseNewConnections;
    private int _maxClients = 32;
    private string _connectionKey = "GodotLiteNet";
    private byte _channelsCount = 4;

    /// <summary>A peer connected. The argument is its id; the host has id 1 on clients.</summary>
    [Signal] public delegate void PeerConnectedEventHandler(int peerId);

    /// <summary>A peer disconnected. The argument is its id.</summary>
    [Signal] public delegate void PeerDisconnectedEventHandler(int peerId);

    /// <summary>The underlying LiteNetLib manager, for statistics.</summary>
    public NetManager? NetManager => _netManager;

    /// <summary>Round-trip time to the host in milliseconds, 0 on the host.</summary>
    public int PingMs => _netManager?.FirstPeer?.Ping ?? 0;

    /// <summary>Whether the host forwards client-to-client packets. On by default.</summary>
    [Export] public bool EnableServerRelay { get; set; } = true;

    /// <summary>Id of this endpoint. 1 on the host, assigned by the host on clients, 0 while unconnected.</summary>
    public int UniqueId => _uniqueId;

    /// <summary>True while hosting.</summary>
    public bool IsServer => _isServer;

    /// <summary>Current connection state.</summary>
    public LiteNetConnectionStatus Status => _connectionStatus;

    /// <summary>Packets received but not yet read.</summary>
    public int AvailablePacketCount => _incomingPackets.Count;

    /// <summary>Ids of the other clients this client knows about.</summary>
    public IEnumerable<int> KnownRemotePeers => _knownRemotePeers;

    /// <summary>When set, the host rejects new clients.</summary>
    public bool RefuseNewConnections { get => _refuseNewConnections; set => _refuseNewConnections = value; }

    /// <summary>Polls network events once per frame; see <see cref="Poll"/>.</summary>
    /// <param name="delta">Seconds since the previous frame; not used.</param>
    public override void _Process(double delta) => Poll();

    /// <summary>Closes the transport when the node leaves the tree; see <see cref="Close"/>.</summary>
    public override void _ExitTree() => Close();

    /// <summary>Starts hosting on a port.</summary>
    public Error CreateServer(int port, int maxClients = 32, string connectionKey = "GodotLiteNet", byte channelsCount = 4)
        => StartServer(port, maxClients, connectionKey, channelsCount, loopbackOnly: false);

    /// <summary>Hosts on loopback only. Port zero lets the system pick an available port.</summary>
    public Error CreateLoopbackServer(int port = 0, int maxClients = 32, string connectionKey = "GodotLiteNet", byte channelsCount = 4)
        => StartServer(port, maxClients, connectionKey, channelsCount, loopbackOnly: true);

    /// <summary>Hosts on one explicit IPv4 address with IPv6 disabled.</summary>
    public Error CreateBoundIpv4Server(IPAddress bindAddress, int port, int maxClients = 32,
        string connectionKey = "GodotLiteNet", byte channelsCount = 4)
        => IsExplicitIpv4(bindAddress)
            ? StartServer(port, maxClients, connectionKey, channelsCount, loopbackOnly: false, bindAddress)
            : Error.InvalidParameter;

    private Error StartServer(int port, int maxClients, string connectionKey, byte channelsCount, bool loopbackOnly,
        IPAddress? bindAddress = null)
    {
        if (_connectionStatus != LiteNetConnectionStatus.Disconnected)
        {
            return Error.AlreadyInUse;
        }

        if (port is < 0 or > ushort.MaxValue || maxClients <= 0 || channelsCount is < 1 or > 64)
        {
            return Error.InvalidParameter;
        }

        GodotLiteNetBootstrap.Initialize();

        _isServer = true;
        _uniqueId = TargetPeerServer;
        _maxClients = maxClients;
        _connectionKey = connectionKey ?? string.Empty;
        _channelsCount = channelsCount;

        _netManager = CreateNetManager(channelsCount);
        if (bindAddress != null)
            _netManager.IPv6Enabled = false;
        bool started = bindAddress != null || loopbackOnly
            ? _netManager.Start(bindAddress ?? IPAddress.Loopback, IPAddress.IPv6Loopback, port)
            : _netManager.Start(port);
        if (!started)
        {
            _netManager = null;
            _isServer = false;
            _uniqueId = 0;
            return Error.CantCreate;
        }

        _connectionStatus = LiteNetConnectionStatus.Connected;
        return Error.Ok;
    }

    /// <summary>Connects to a host.</summary>
    public Error CreateClient(string address, int port, string connectionKey = "GodotLiteNet", byte channelsCount = 4)
        => StartClient(address, port, connectionKey, channelsCount);

    /// <summary>Connects to an IPv4 endpoint from an explicit local IPv4 and an ephemeral port.</summary>
    public Error CreateBoundIpv4Client(IPAddress bindAddress, IPAddress address, int port,
        string connectionKey = "GodotLiteNet", byte channelsCount = 4)
        => IsExplicitIpv4(bindAddress) && IsExplicitIpv4(address)
            ? StartClient(address.ToString(), port, connectionKey, channelsCount, bindAddress)
            : Error.InvalidParameter;

    private static bool IsExplicitIpv4(IPAddress? address) =>
        address?.AddressFamily == AddressFamily.InterNetwork && !address.Equals(IPAddress.Any) &&
        !address.Equals(IPAddress.Broadcast);

    private Error StartClient(string address, int port, string connectionKey, byte channelsCount,
        IPAddress? bindAddress = null)
    {
        if (_connectionStatus != LiteNetConnectionStatus.Disconnected)
        {
            return Error.AlreadyInUse;
        }

        if (string.IsNullOrWhiteSpace(address) || port is < 1 or > ushort.MaxValue || channelsCount is < 1 or > 64)
        {
            return Error.InvalidParameter;
        }

        GodotLiteNetBootstrap.Initialize();

        _isServer = false;
        _uniqueId = 0;
        _connectionKey = connectionKey ?? string.Empty;
        _channelsCount = channelsCount;

        _netManager = CreateNetManager(channelsCount);
        bool localName = string.Equals(address, "localhost", StringComparison.OrdinalIgnoreCase);
        bool localAddress = IPAddress.TryParse(address, out IPAddress? destination) && IPAddress.IsLoopback(destination);
        if (bindAddress != null || (localAddress && destination?.AddressFamily == AddressFamily.InterNetwork))
            _netManager.IPv6Enabled = false;
        bool started = bindAddress != null || localName || localAddress
            ? _netManager.Start(bindAddress ?? IPAddress.Loopback, IPAddress.IPv6Loopback, 0)
            : _netManager.Start();
        if (!started)
        {
            _netManager = null;
            return Error.CantCreate;
        }

        NetPeer? serverPeer;
        try
        {
            serverPeer = _netManager.Connect(localName ? "localhost" : address, port, _connectionKey);
        }
        catch (SocketException)
        {
            serverPeer = null;
        }
        if (serverPeer == null)
        {
            _netManager.Stop();
            _netManager = null;
            return Error.CantConnect;
        }

        _connectionStatus = LiteNetConnectionStatus.Connecting;
        return Error.Ok;
    }

    private NetManager CreateNetManager(byte channelsCount)
    {
        return new NetManager(this)
        {
            AutoRecycle = true,
            ChannelsCount = channelsCount,
            EnableStatistics = true,
            UnconnectedMessagesEnabled = false,
            DisconnectTimeout = 10000,
        };
    }

    /// <summary>Processes network events now, in addition to the automatic once-per-frame poll.</summary>
    public void Poll()
    {
        // LiteNetLib can continue dispatching a detached batch after a callback replaces its manager.
        NetManager? previous = _pollingManager;
        _pollingManager = _netManager;
        try
        {
            _pollingManager?.PollEvents();
        }
        finally
        {
            _pollingManager = previous;
        }
    }

    /// <summary>Stops hosting or disconnects, and forgets every peer and unread packet.</summary>
    public void Close()
    {
        if (_netManager != null)
        {
            _netManager.Stop();
            _netManager = null;
        }

        _incomingPackets.Clear();
        _idToPeer.Clear();
        _peerToId.Clear();
        _admittedPeers.Clear();
        _knownRemotePeers.Clear();
        _connectionStatus = LiteNetConnectionStatus.Disconnected;
        _isServer = false;
        _uniqueId = 0;
    }

    /// <summary>Disconnects a peer. A client can only disconnect from the host.</summary>
    public void DisconnectPeer(int peerId, bool force = false)
    {
        if (_netManager == null)
        {
            return;
        }

        if (_isServer)
        {
            if (_idToPeer.TryGetValue(peerId, out NetPeer? peer))
            {
                if (force)
                {
                    _netManager.DisconnectPeerForce(peer);
                }
                else
                {
                    _netManager.DisconnectPeer(peer);
                }
            }
        }
        else if (peerId == TargetPeerServer && _netManager.FirstPeer != null)
        {
            if (force)
            {
                _netManager.DisconnectPeerForce(_netManager.FirstPeer);
            }
            else
            {
                _netManager.DisconnectPeer(_netManager.FirstPeer);
            }
        }
    }

    /// <summary>Sends a payload to a peer id, to everyone with <see cref="TargetPeerBroadcast"/>, or to all but one with a negative id.</summary>
    public Error Send(byte[] payload, int targetPeer, byte channel = 0, LiteNetTransferMode mode = LiteNetTransferMode.Reliable)
    {
        if (_netManager == null || _connectionStatus != LiteNetConnectionStatus.Connected)
        {
            return Error.Unconfigured;
        }

        DeliveryMethod method = ToDeliveryMethod(mode);
        if (payload == null || payload.Length > MaxPacketSize || targetPeer == int.MinValue ||
            !Enum.IsDefined(mode) || channel >= _channelsCount || (mode == LiteNetTransferMode.Unreliable && channel != 0))
        {
            return Error.InvalidParameter;
        }

        if (_isServer)
        {
            return SendFromServer(_uniqueId, targetPeer, payload, channel, method);
        }

        NetPeer? serverPeer = _netManager.FirstPeer;
        if (serverPeer == null)
        {
            return Error.ConnectionError;
        }

        if (!CanSend(serverPeer, payload.Length, method))
        {
            return Error.InvalidParameter;
        }

        _writer.Reset();
        if (targetPeer == TargetPeerServer)
        {
            _writer.Put(ControlPacketUserPayload);
            _writer.Put(_uniqueId);
            _writer.PutBytesWithLength(payload);
        }
        else if (EnableServerRelay)
        {
            _writer.Put(ControlPacketRelayPayload);
            _writer.Put(targetPeer);
            _writer.PutBytesWithLength(payload);
        }
        else
        {
            return Error.Unauthorized;
        }

        serverPeer.Send(_writer, channel, method);
        return Error.Ok;
    }

    /// <summary>Takes the next packet off the queue.</summary>
    /// <returns>The payload, or empty when nothing is queued.</returns>
    public byte[] GetNextPacket(out int senderPeerId, out byte channel, out LiteNetTransferMode mode)
    {
        if (_incomingPackets.Count == 0)
        {
            senderPeerId = 0;
            channel = 0;
            mode = LiteNetTransferMode.Reliable;
            return Array.Empty<byte>();
        }

        IncomingPacket packet = _incomingPackets.Dequeue();
        senderPeerId = packet.SenderPeerId;
        channel = packet.Channel;
        mode = packet.Mode;
        return packet.Data;
    }

    private Error SendFromServer(int senderId, int targetPeer, byte[] payload, byte channel, DeliveryMethod method)
    {
        if (targetPeer > 0 && !_idToPeer.ContainsKey(targetPeer))
        {
            return Error.DoesNotExist;
        }

        foreach (var (id, peer) in _idToPeer)
        {
            if (IsRecipient(id, senderId, targetPeer) && !CanSend(peer, payload.Length, method))
            {
                return Error.InvalidParameter;
            }
        }

        _writer.Reset();
        _writer.Put(ControlPacketUserPayload);
        _writer.Put(senderId);
        _writer.PutBytesWithLength(payload);
        foreach (var (id, peer) in _idToPeer)
        {
            if (IsRecipient(id, senderId, targetPeer))
            {
                peer.Send(_writer, channel, method);
            }
        }
        return Error.Ok;
    }

    private static bool IsRecipient(int peerId, int senderId, int targetPeer) =>
        peerId != senderId && (targetPeer <= 0 ? peerId != -targetPeer : peerId == targetPeer);

    private static bool CanSend(NetPeer peer, int payloadSize, DeliveryMethod method) =>
        method == DeliveryMethod.ReliableOrdered || payloadSize + PayloadHeaderSize <= peer.GetMaxSinglePacketSize(method);

    private int AllocateUniquePeerId()
    {
        int id;
        do
        {
            id = (int)GD.Randi();
        } while (id <= 1 || _idToPeer.ContainsKey(id));

        return id;
    }

    void INetEventListener.OnConnectionRequest(ConnectionRequest request)
    {
        if (!ReferenceEquals(_pollingManager, _netManager))
            return;
        if (!_isServer || _refuseNewConnections || _admittedPeers.Count >= _maxClients)
        {
            request.Reject();
            return;
        }

        // Reserve immediately because the join callback runs on a later poll.
        NetPeer? peer = string.IsNullOrEmpty(_connectionKey) ? request.Accept() : request.AcceptIfKey(_connectionKey);
        if (peer != null)
            _admittedPeers.Add(peer);
    }

    void INetEventListener.OnPeerConnected(NetPeer peer)
    {
        if (!ReferenceEquals(peer.NetManager, _netManager))
            return;
        if (_isServer)
        {
            if (!_admittedPeers.Contains(peer) || _peerToId.ContainsKey(peer))
                return;
            int newPeerId = AllocateUniquePeerId();
            _idToPeer[newPeerId] = peer;
            _peerToId[peer] = newPeerId;

            // Assign unique ID to the newly connected client.
            _writer.Reset();
            _writer.Put(ControlPacketAssignId);
            _writer.Put(newPeerId);
            peer.Send(_writer, 0, DeliveryMethod.ReliableOrdered);

            if (EnableServerRelay)
            {
                // Inform the new client about existing clients, and existing clients about the new client.
                foreach (KeyValuePair<int, NetPeer> existing in _idToPeer)
                {
                    if (existing.Key == newPeerId)
                    {
                        continue;
                    }

                    _writer.Reset();
                    _writer.Put(ControlPacketPeerConnected);
                    _writer.Put(existing.Key);
                    peer.Send(_writer, 0, DeliveryMethod.ReliableOrdered);

                    _writer.Reset();
                    _writer.Put(ControlPacketPeerConnected);
                    _writer.Put(newPeerId);
                    existing.Value.Send(_writer, 0, DeliveryMethod.ReliableOrdered);
                }
            }

            EmitSignal(SignalName.PeerConnected, newPeerId);
        }
        else
        {
            // Wait for ControlPacketAssignId from server before transitioning to Connected.
            _connectionStatus = LiteNetConnectionStatus.Connecting;
        }
    }

    void INetEventListener.OnPeerDisconnected(NetPeer peer, DisconnectInfo disconnectInfo)
    {
        if (!ReferenceEquals(peer.NetManager, _netManager))
            return;
        if (_isServer)
        {
            _admittedPeers.Remove(peer);
            if (!_peerToId.Remove(peer, out int peerId))
            {
                return;
            }

            _idToPeer.Remove(peerId);

            if (EnableServerRelay)
            {
                _writer.Reset();
                _writer.Put(ControlPacketPeerDisconnected);
                _writer.Put(peerId);
                foreach (NetPeer remaining in _idToPeer.Values)
                {
                    remaining.Send(_writer, 0, DeliveryMethod.ReliableOrdered);
                }
            }

            EmitSignal(SignalName.PeerDisconnected, peerId);
        }
        else
        {
            bool wasConnected = _connectionStatus == LiteNetConnectionStatus.Connected;
            var remotePeers = new List<int>(_knownRemotePeers);
            Close();
            if (wasConnected)
            {
                foreach (int remoteId in remotePeers)
                {
                    EmitSignal(SignalName.PeerDisconnected, remoteId);
                }
                EmitSignal(SignalName.PeerDisconnected, TargetPeerServer);
            }
        }
    }

    void INetEventListener.OnNetworkError(IPEndPoint endPoint, SocketError socketError)
    {
        if (_pollingManager != null && ReferenceEquals(_pollingManager, _netManager))
            GD.PushWarning($"[LiteNetTransport] Socket error ({endPoint}): {socketError}");
    }

    void INetEventListener.OnNetworkReceive(NetPeer peer, NetPacketReader reader, byte channelNumber, DeliveryMethod deliveryMethod)
    {
        if (!ReferenceEquals(peer.NetManager, _netManager) || reader.AvailableBytes < 1)
        {
            return;
        }

        byte packetKind = reader.GetByte();
        LiteNetTransferMode mode = FromDeliveryMethod(deliveryMethod);

        if (_isServer)
        {
            if (!_peerToId.TryGetValue(peer, out int senderId))
            {
                return;
            }

            switch (packetKind)
            {
                case ControlPacketUserPayload:
                {
                    if (!TryReadPayload(reader, out _, out byte[] payload))
                    {
                        return;
                    }
                    _incomingPackets.Enqueue(new IncomingPacket(payload, senderId, channelNumber, mode));
                    break;
                }
                case ControlPacketRelayPayload:
                {
                    if (!TryReadPayload(reader, out int targetPeer, out byte[] payload) || targetPeer == int.MinValue)
                    {
                        return;
                    }

                    if (targetPeer == TargetPeerServer)
                    {
                        _incomingPackets.Enqueue(new IncomingPacket(payload, senderId, channelNumber, mode));
                    }
                    else if (EnableServerRelay)
                    {
                        if (targetPeer == TargetPeerBroadcast || (targetPeer < 0 && -targetPeer != TargetPeerServer))
                        {
                            _incomingPackets.Enqueue(new IncomingPacket(payload, senderId, channelNumber, mode));
                        }
                        SendFromServer(senderId, targetPeer, payload, channelNumber, deliveryMethod);
                    }
                    break;
                }
            }
        }
        else
        {
            switch (packetKind)
            {
                case ControlPacketAssignId:
                {
                    if (_connectionStatus != LiteNetConnectionStatus.Connecting || !TryReadPeerId(reader, out int assignedId))
                    {
                        return;
                    }
                    _uniqueId = assignedId;
                    _connectionStatus = LiteNetConnectionStatus.Connected;
                    EmitSignal(SignalName.PeerConnected, TargetPeerServer);
                    break;
                }
                case ControlPacketPeerConnected:
                {
                    if (_connectionStatus != LiteNetConnectionStatus.Connected || !TryReadPeerId(reader, out int remotePeerId))
                    {
                        return;
                    }
                    if (remotePeerId != _uniqueId && _knownRemotePeers.Add(remotePeerId))
                    {
                        EmitSignal(SignalName.PeerConnected, remotePeerId);
                    }
                    break;
                }
                case ControlPacketPeerDisconnected:
                {
                    if (_connectionStatus != LiteNetConnectionStatus.Connected || !TryReadPeerId(reader, out int remotePeerId))
                    {
                        return;
                    }
                    if (_knownRemotePeers.Remove(remotePeerId))
                    {
                        EmitSignal(SignalName.PeerDisconnected, remotePeerId);
                    }
                    break;
                }
                case ControlPacketUserPayload:
                {
                    if (!TryReadPayload(reader, out int senderId, out byte[] payload) || senderId < TargetPeerServer)
                    {
                        return;
                    }
                    _incomingPackets.Enqueue(new IncomingPacket(payload, senderId, channelNumber, mode));
                    break;
                }
            }
        }
    }

    private static bool TryReadPeerId(NetDataReader reader, out int id) =>
        reader.TryGetInt(out id) && id > TargetPeerServer && reader.AvailableBytes == 0;

    private static bool TryReadPayload(NetDataReader reader, out int id, out byte[] payload)
    {
        payload = Array.Empty<byte>();
        if (!reader.TryGetInt(out id) || !reader.TryGetBytesWithLength(out byte[] data) || reader.AvailableBytes != 0)
        {
            return false;
        }
        payload = data;
        return true;
    }

    void INetEventListener.OnNetworkReceiveUnconnected(IPEndPoint remoteEndPoint, NetPacketReader reader, UnconnectedMessageType messageType) { }

    void INetEventListener.OnNetworkLatencyUpdate(NetPeer peer, int latency) { }

    private static DeliveryMethod ToDeliveryMethod(LiteNetTransferMode mode) => mode switch
    {
        LiteNetTransferMode.Unreliable => DeliveryMethod.Unreliable,
        LiteNetTransferMode.UnreliableOrdered => DeliveryMethod.Sequenced,
        _ => DeliveryMethod.ReliableOrdered,
    };

    private static LiteNetTransferMode FromDeliveryMethod(DeliveryMethod method) => method switch
    {
        DeliveryMethod.Unreliable => LiteNetTransferMode.Unreliable,
        DeliveryMethod.Sequenced or DeliveryMethod.ReliableSequenced => LiteNetTransferMode.UnreliableOrdered,
        _ => LiteNetTransferMode.Reliable,
    };
}
