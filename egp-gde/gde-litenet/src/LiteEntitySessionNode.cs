using System;
using System.Net;
using System.Net.Sockets;
using Godot;
using LiteEntitySystem;
using LiteEntitySystem.Transport;
using LiteNetLib;
using LiteNetLib.Utils;

namespace GodotLiteNet;

/// <summary>
/// Godot <see cref="Node"/> hosting a LiteNetLib transport coupled with LiteEntitySystem's
/// <see cref="ServerEntityManager"/> or <see cref="ClientEntityManager"/>.
/// Polls network events and steps entity simulation in <see cref="_PhysicsProcess"/>.
/// </summary>
[GlobalClass]
public partial class LiteEntitySessionNode : Node, INetEventListener
{
    /// <summary>Default first byte of LiteEntitySystem packets; see <see cref="EntitySystemPacketHeader"/>.</summary>
    public const byte DefaultEntitySystemHeader = 1;

    /// <summary>Default first byte of packets sent with <see cref="SendPacket{T}"/>; see <see cref="CustomPacketHeader"/>.</summary>
    public const byte DefaultCustomPacketHeader = 2;

    // The upstream allocator starts at 1 and treats MaxPlayers as exclusive.
    private const int MaxSupportedClients = EntityManager.MaxPlayers - 1;

    /// <summary>Key a client must send to be accepted. An empty key accepts every client.</summary>
    [Export]
    public string ConnectionKey { get; set; } = "GodotLiteNet";

    /// <summary>Simulation ticks per second of the server's entity manager.</summary>
    [Export]
    public byte TickRate { get; set; } = 60;

    /// <summary>
    /// Most clients the server accepts. <see cref="StartServer"/> refuses a value below 0 or at least
    /// LiteEntitySystem's <c>EntityManager.MaxPlayers</c>.
    /// </summary>
    [Export]
    public int MaxClients { get; set; } = 64;

    /// <summary>First byte that marks a packet for LiteEntitySystem. Server and clients must use the same value.</summary>
    [Export]
    public byte EntitySystemPacketHeader { get; set; } = DefaultEntitySystemHeader;

    /// <summary>
    /// First byte that marks a packet for <see cref="PacketProcessor"/>. Server and clients must use the same value,
    /// different from <see cref="EntitySystemPacketHeader"/>.
    /// </summary>
    [Export]
    public byte CustomPacketHeader { get; set; } = DefaultCustomPacketHeader;

    /// <summary>The LiteNetLib manager of a network session, or <see langword="null"/> when none is running or the session is direct.</summary>
    public NetManager? NetManager { get; private set; }

    /// <summary>
    /// Serializes the packets sent with <see cref="SendPacket{T}"/> and dispatches received ones to their
    /// subscribers. Godot value types are registered with it when the node enters the tree.
    /// </summary>
    public NetPacketProcessor PacketProcessor { get; } = new();

    /// <summary>The server's entity manager, or <see langword="null"/> when this node is not hosting.</summary>
    public ServerEntityManager? ServerManager { get; private set; }

    /// <summary>
    /// The client's entity manager, or <see langword="null"/> when this node is not a client. A network client
    /// gets it once the connection completes; see <see cref="ClientConnected"/>.
    /// </summary>
    public ClientEntityManager? ClientManager { get; private set; }

    /// <summary>The server's entity manager when hosting, otherwise the client's, or <see langword="null"/>.</summary>
    public EntityManager? ActiveEntityManager => (EntityManager?)ServerManager ?? ClientManager;

    /// <summary>Whether a session of any kind is running.</summary>
    public bool IsRunning => NetManager != null || ServerManager != null || ClientManager != null;

    /// <summary>Whether this node hosts, over the network or in a direct local session.</summary>
    public bool IsServer => ServerManager != null;

    /// <summary>Whether this node has a client entity manager: in a direct local session, or as a network client once connected.</summary>
    public bool IsClient => ClientManager != null;

    /// <summary>The client's latest latency to the server in milliseconds, as LiteNetLib reports it; 0 otherwise.</summary>
    public int ClientPingMs { get; private set; }

    /// <summary>On the server: a client connected and was added as a player.</summary>
    public event Action<NetPeer, NetPlayer>? ServerPlayerJoined;

    /// <summary>On the server: a player's client disconnected and the player was removed.</summary>
    public event Action<NetPeer, DisconnectInfo>? ServerPlayerLeft;

    /// <summary>On a client: the connection to the server completed and <see cref="ClientManager"/> was created.</summary>
    public event Action<NetPeer, ClientEntityManager>? ClientConnected;

    /// <summary>On a client: the connection to the server ended and <see cref="ClientManager"/> was reset.</summary>
    public event Action<DisconnectInfo>? ClientDisconnected;

    /// <summary>
    /// A packet whose first byte is neither <see cref="EntitySystemPacketHeader"/> nor <see cref="CustomPacketHeader"/>
    /// arrived. The reader is positioned at that first byte; the arguments are the sender, the reader, the channel
    /// and the delivery method.
    /// </summary>
    public event Action<NetPeer, NetPacketReader, byte, DeliveryMethod>? CustomPacketReceived;

    private EntityTypesMap? _typesMap;
    private MaxHistorySize _maxHistorySize = MaxHistorySize.Size32;
    private DirectConnection? _directConnection;
    private readonly NetDataWriter _writer = new();

    /// <summary>Initializes the libraries and registers Godot value types with <see cref="PacketProcessor"/>.</summary>
    public override void _EnterTree()
    {
        GodotLiteNetBootstrap.Initialize();
        GodotLiteNetBootstrap.RegisterGodotPacketTypes(PacketProcessor);
    }

    /// <summary>Stops the session when the node leaves the tree; see <see cref="Stop"/>.</summary>
    public override void _ExitTree()
    {
        Stop();
    }

    /// <summary>
    /// Polls network events, then steps the server's and the client's entity managers, passing packets of a
    /// direct local session between them.
    /// </summary>
    /// <param name="delta">Seconds since the previous physics frame; not used.</param>
    public override void _PhysicsProcess(double delta)
    {
        NetManager?.PollEvents();
        _directConnection?.Pump();
        ServerManager?.Update();
        _directConnection?.Pump();
        ClientManager?.Update();
    }

    /// <summary>Stops any running session and hosts on a port with a server entity manager.</summary>
    /// <param name="port">UDP port to listen on.</param>
    /// <param name="typesMap">The entity types both sides register.</param>
    /// <param name="sendRate">How often the server sends state, relative to <see cref="TickRate"/>.</param>
    /// <param name="maxHistorySize">How many past states the entity manager keeps.</param>
    /// <returns><see langword="false"/> when <see cref="MaxClients"/> is out of range or the port cannot be opened.</returns>
    public bool StartServer(
        int port,
        EntityTypesMap typesMap,
        ServerSendRate sendRate = ServerSendRate.ThirdOfFPS,
        MaxHistorySize maxHistorySize = MaxHistorySize.Size32)
    {
        if (MaxClients is < 0 or > MaxSupportedClients)
            return false;

        Stop();
        GodotLiteNetBootstrap.Initialize();

        _typesMap = typesMap;
        _maxHistorySize = maxHistorySize;

        ServerManager = new ServerEntityManager(
            typesMap,
            EntitySystemPacketHeader,
            TickRate,
            sendRate,
            maxHistorySize);

        NetManager = new NetManager(this)
        {
            AutoRecycle = true,
            EnableStatistics = true,
            PacketPoolSize = 1000,
        };

        if (!NetManager.Start(port))
        {
            Stop();
            return false;
        }

        return true;
    }

    /// <summary>
    /// Stops any running session and connects to a server. <see cref="ClientManager"/> is created when the
    /// connection completes, with <see cref="ClientConnected"/>.
    /// </summary>
    /// <param name="address">Host name or IP address of the server.</param>
    /// <param name="port">UDP port of the server.</param>
    /// <param name="typesMap">The entity types both sides register.</param>
    /// <param name="maxHistorySize">How many past states the entity manager keeps.</param>
    /// <returns><see langword="false"/> when the socket cannot be opened or the connection cannot be started.</returns>
    public bool StartClient(
        string address,
        int port,
        EntityTypesMap typesMap,
        MaxHistorySize maxHistorySize = MaxHistorySize.Size32)
    {
        Stop();
        GodotLiteNetBootstrap.Initialize();

        _typesMap = typesMap;
        _maxHistorySize = maxHistorySize;

        NetManager = new NetManager(this)
        {
            AutoRecycle = true,
            EnableStatistics = true,
            PacketPoolSize = 1000,
        };

        if (!NetManager.Start())
        {
            Stop();
            return false;
        }

        if (NetManager.Connect(address, port, ConnectionKey) == null)
        {
            Stop();
            return false;
        }

        return true;
    }

    /// <summary>
    /// Starts an in-process server and client connected via LiteEntitySystem's zero-latency
    /// <see cref="DirectConnection"/> transport (ideal for singleplayer or local testing).
    /// </summary>
    public (ServerEntityManager Server, ClientEntityManager Client, NetPlayer LocalPlayer) StartDirectLocal(
        EntityTypesMap typesMap,
        ServerSendRate sendRate = ServerSendRate.EqualToFPS,
        MaxHistorySize maxHistorySize = MaxHistorySize.Size32)
    {
        Stop();
        GodotLiteNetBootstrap.Initialize();

        _typesMap = typesMap;
        _maxHistorySize = maxHistorySize;

        _directConnection = new DirectConnection();
        ServerManager = new ServerEntityManager(
            typesMap,
            EntitySystemPacketHeader,
            TickRate,
            sendRate,
            maxHistorySize);
        ClientManager = new ClientEntityManager(
            typesMap,
            _directConnection.ClientPeer,
            EntitySystemPacketHeader,
            maxHistorySize);
        _directConnection.ServerPeer.PacketReceived += data =>
            ServerManager?.Deserialize(_directConnection.ServerPeer, data.Span);
        _directConnection.ClientPeer.PacketReceived += data =>
            ClientManager?.Deserialize(data.Span);
        NetPlayer localPlayer = ServerManager.AddPlayer(_directConnection.ServerPeer);
        return (ServerManager, ClientManager, localPlayer);
    }

    /// <summary>
    /// Closes the session. Connected peers are told first so that <see cref="ServerPlayerLeft"/> and
    /// <see cref="ClientDisconnected"/> fire on this side too; <c>NetManager.Stop()</c> alone drops
    /// the local disconnect events because it clears its event queue before they are dispatched.
    /// </summary>
    public void Stop()
    {
        if (NetManager is { IsRunning: true } net)
        {
            if (net.ConnectedPeersCount > 0)
            {
                net.DisconnectAll();
                // One poll is enough to dispatch the local peer-disconnected events the disconnect produced.
                net.PollEvents();
            }
            net.Stop();
        }
        NetManager = null;
        _directConnection = null;

        ServerManager?.Reset();
        ServerManager = null;

        ClientManager?.Reset();
        ClientManager = null;

        ClientPingMs = 0;
    }

    /// <summary>
    /// Sends a packet to a peer: <see cref="CustomPacketHeader"/>, then the packet serialized by
    /// <see cref="PacketProcessor"/>, which dispatches it to its subscribers on the other side.
    /// </summary>
    /// <typeparam name="T">The packet class, as registered with <see cref="PacketProcessor"/>.</typeparam>
    /// <param name="peer">The receiver.</param>
    /// <param name="packet">The packet to send.</param>
    /// <param name="deliveryMethod">How LiteNetLib delivers it.</param>
    public void SendPacket<T>(NetPeer peer, T packet, DeliveryMethod deliveryMethod = DeliveryMethod.ReliableOrdered)
        where T : class, new()
    {
        _writer.Reset();
        _writer.Put(CustomPacketHeader);
        PacketProcessor.Write(_writer, packet);
        peer.Send(_writer, deliveryMethod);
    }

    /// <summary>
    /// On a network client, sends a packet to the server as <see cref="SendPacket{T}"/> does. When this node hosts,
    /// or runs a direct local session, it does nothing.
    /// </summary>
    /// <typeparam name="T">The packet class, as registered with <see cref="PacketProcessor"/>.</typeparam>
    /// <param name="packet">The packet to send.</param>
    /// <param name="deliveryMethod">How LiteNetLib delivers it.</param>
    public void SendPacketToServer<T>(T packet, DeliveryMethod deliveryMethod = DeliveryMethod.ReliableOrdered)
        where T : class, new()
    {
        // On a server, FirstPeer is a client, not the server.
        if (!IsServer && NetManager?.FirstPeer is { } serverPeer)
        {
            SendPacket(serverPeer, packet, deliveryMethod);
        }
    }

    void INetEventListener.OnConnectionRequest(ConnectionRequest request)
    {
        if (!IsServer ||
            (NetManager != null && NetManager.ConnectedPeersCount >= Math.Min(MaxClients, MaxSupportedClients)))
        {
            request.Reject();
            return;
        }

        if (string.IsNullOrEmpty(ConnectionKey))
        {
            request.Accept();
        }
        else
        {
            request.AcceptIfKey(ConnectionKey);
        }
    }

    void INetEventListener.OnPeerConnected(NetPeer peer)
    {
        if (ServerManager != null)
        {
            if (ServerManager.PlayersCount >= Math.Min(MaxClients, MaxSupportedClients))
            {
                peer.Disconnect();
                return;
            }

            var transportPeer = new LiteNetLibNetPeer(peer, assignToTag: true);
            NetPlayer player = ServerManager.AddPlayer(transportPeer);
            ServerPlayerJoined?.Invoke(peer, player);
        }
        else if (_typesMap != null)
        {
            var transportPeer = new LiteNetLibNetPeer(peer, assignToTag: true);
            ClientManager = new ClientEntityManager(
                _typesMap,
                transportPeer,
                EntitySystemPacketHeader,
                _maxHistorySize);
            ClientConnected?.Invoke(peer, ClientManager);
        }
    }

    void INetEventListener.OnPeerDisconnected(NetPeer peer, DisconnectInfo disconnectInfo)
    {
        if (ServerManager != null)
        {
            if (peer.Tag is LiteNetLibNetPeer transportPeer)
            {
                ServerManager.RemovePlayer(transportPeer);
                ServerPlayerLeft?.Invoke(peer, disconnectInfo);
            }
        }
        else
        {
            ClientManager?.Reset();
            ClientManager = null;
            ClientDisconnected?.Invoke(disconnectInfo);
        }
    }

    void INetEventListener.OnNetworkError(IPEndPoint endPoint, SocketError socketError)
    {
        GD.PushWarning($"[LiteEntitySessionNode] Network error ({endPoint}): {socketError}");
    }

    void INetEventListener.OnNetworkReceive(NetPeer peer, NetPacketReader reader, byte channelNumber, DeliveryMethod deliveryMethod)
    {
        if (reader.AvailableBytes < 1)
        {
            return;
        }

        byte header = reader.PeekByte();
        if (header == EntitySystemPacketHeader)
        {
            ReadOnlySpan<byte> span = reader.RawData.AsSpan(reader.Position, reader.AvailableBytes);
            if (ServerManager != null && peer.Tag is LiteNetLibNetPeer transportPeer)
            {
                ServerManager.Deserialize(transportPeer, span);
            }
            else if (ClientManager != null)
            {
                ClientManager.Deserialize(span);
            }
            return;
        }

        if (header == CustomPacketHeader)
        {
            reader.GetByte();
            PacketProcessor.ReadAllPackets(reader, peer);
            return;
        }

        CustomPacketReceived?.Invoke(peer, reader, channelNumber, deliveryMethod);
    }

    void INetEventListener.OnNetworkReceiveUnconnected(IPEndPoint remoteEndPoint, NetPacketReader reader, UnconnectedMessageType messageType) { }

    void INetEventListener.OnNetworkLatencyUpdate(NetPeer peer, int latency)
    {
        if (IsClient)
        {
            ClientPingMs = latency;
        }
    }
}
