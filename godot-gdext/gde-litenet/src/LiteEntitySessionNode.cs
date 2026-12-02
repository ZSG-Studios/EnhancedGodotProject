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
    public const byte DefaultEntitySystemHeader = 1;
    public const byte DefaultCustomPacketHeader = 2;

    [Export]
    public string ConnectionKey { get; set; } = "GodotLiteNet";

    [Export]
    public byte TickRate { get; set; } = 60;

    [Export]
    public int MaxClients { get; set; } = 64;

    [Export]
    public byte EntitySystemPacketHeader { get; set; } = DefaultEntitySystemHeader;

    [Export]
    public byte CustomPacketHeader { get; set; } = DefaultCustomPacketHeader;

    public NetManager? NetManager { get; private set; }
    public NetPacketProcessor PacketProcessor { get; } = new();
    public ServerEntityManager? ServerManager { get; private set; }
    public ClientEntityManager? ClientManager { get; private set; }
    public EntityManager? ActiveEntityManager => (EntityManager?)ServerManager ?? ClientManager;

    public bool IsRunning => NetManager != null || ServerManager != null || ClientManager != null;
    public bool IsServer => ServerManager != null;
    public bool IsClient => ClientManager != null;
    public int ClientPingMs { get; private set; }

    public event Action<NetPeer, NetPlayer>? ServerPlayerJoined;
    public event Action<NetPeer, DisconnectInfo>? ServerPlayerLeft;
    public event Action<NetPeer, ClientEntityManager>? ClientConnected;
    public event Action<DisconnectInfo>? ClientDisconnected;
    public event Action<NetPeer, NetPacketReader, byte, DeliveryMethod>? CustomPacketReceived;

    private EntityTypesMap? _typesMap;
    private MaxHistorySize _maxHistorySize = MaxHistorySize.Size32;
    private DirectConnection? _directConnection;
    private readonly NetDataWriter _writer = new();

    public override void _EnterTree()
    {
        GodotLiteNetBootstrap.Initialize();
        GodotLiteNetBootstrap.RegisterGodotPacketTypes(PacketProcessor);
    }

    public override void _ExitTree()
    {
        Stop();
    }

    public override void _PhysicsProcess(double delta)
    {
        NetManager?.PollEvents();
        _directConnection?.Pump();
        ServerManager?.Update();
        _directConnection?.Pump();
        ClientManager?.Update();
    }

    public bool StartServer(
        int port,
        EntityTypesMap typesMap,
        ServerSendRate sendRate = ServerSendRate.ThirdOfFPS,
        MaxHistorySize maxHistorySize = MaxHistorySize.Size32)
    {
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

    public void SendPacket<T>(NetPeer peer, T packet, DeliveryMethod deliveryMethod = DeliveryMethod.ReliableOrdered)
        where T : class, new()
    {
        _writer.Reset();
        _writer.Put(CustomPacketHeader);
        PacketProcessor.Write(_writer, packet);
        peer.Send(_writer, deliveryMethod);
    }

    public void SendPacketToServer<T>(T packet, DeliveryMethod deliveryMethod = DeliveryMethod.ReliableOrdered)
        where T : class, new()
    {
        if (NetManager?.FirstPeer is { } serverPeer)
        {
            SendPacket(serverPeer, packet, deliveryMethod);
        }
    }

    void INetEventListener.OnConnectionRequest(ConnectionRequest request)
    {
        if (!IsServer || (NetManager != null && NetManager.ConnectedPeersCount >= MaxClients))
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
            }
            ServerPlayerLeft?.Invoke(peer, disconnectInfo);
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
