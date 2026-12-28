// The LiteEntitySystem session the joltln shim runs on. It wires one LiteNetLib manager to a
// ServerEntityManager or a ClientEntityManager and routes packets by a header byte, so the game can
// put its own packets on the same connection with a different header.
using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using Godot;
using LiteEntitySystem;
using LiteEntitySystem.Transport;
using LiteNetLib;

#nullable enable

namespace Gde.JoltLN
{
    /// <summary>One networked simulation: a host, or a client joined to a host.</summary>
    public sealed class JoltLNSession : INetEventListener, IDisposable
    {
        /// <summary>First byte of every packet the entity system sends. Packets with other first bytes are the game's own.</summary>
        public const byte HeaderByte = 0x42;

        private readonly Func<EntityTypesMap> _types;
        private readonly byte _tickRate;
        private readonly string _connectionKey;
        private readonly Dictionary<NetPeer, NetPlayer> _players = new();
        private NetManager? _net;

        /// <summary>The host's entity manager, when hosting.</summary>
        public ServerEntityManager? Server { get; private set; }

        /// <summary>The client's entity manager, when connected to a host.</summary>
        public ClientEntityManager? Client { get; private set; }

        /// <summary>Whichever manager is running.</summary>
        public EntityManager? Manager => Server ?? (EntityManager?)Client;

        /// <summary>Logic ticks per second. Fixed by the host; clients pick it up from the host.</summary>
        public int TickRate => _tickRate;

        /// <summary>True while hosting.</summary>
        public bool IsHosting => Server != null;

        /// <summary>The host's bound UDP port, or zero when this session is not hosting.</summary>
        public int BoundPort => IsHosting ? _net?.LocalPort ?? 0 : 0;

        /// <summary>True while connected to a host.</summary>
        public bool IsConnected => Client != null;

        /// <summary>A client finished joining. The game creates the player's entities here.</summary>
        public event Action<NetPlayer>? PlayerJoined;

        /// <summary>A client left.</summary>
        public event Action<NetPlayer>? PlayerLeft;

        /// <summary>This endpoint connected to the host. The client manager exists from here on.</summary>
        public event Action? Connected;

        /// <summary>
        /// This endpoint started hosting. The host's entity manager exists from here on: create
        /// host-side entities in this handler or any time after <see cref="Host"/> returned.
        /// </summary>
        public event Action? Hosted;

        /// <summary>This endpoint lost its host.</summary>
        public event Action? Disconnected;
        internal event Action? Updated;
        internal event Action? Closed;

        /// <summary>A packet whose first byte is not <see cref="HeaderByte"/> arrived: the game's own protocol.</summary>
        public event Action<NetPeer, byte[]>? ApplicationPacketReceived;

        /// <param name="types">Builds the entity type map. Must register the same classes under the same ids on every peer.</param>
        /// <param name="tickRate">Logic ticks per second. Only used when hosting.</param>
        /// <param name="connectionKey">Shared secret clients must present.</param>
        public JoltLNSession(Func<EntityTypesMap> types, byte tickRate = 60, string connectionKey = "joltln")
        {
            _types = types ?? throw new ArgumentNullException(nameof(types));
            _tickRate = tickRate;
            _connectionKey = connectionKey ?? string.Empty;
        }

        /// <summary>Starts hosting on a port. Pass zero to let the OS choose <see cref="BoundPort"/>.</summary>
        public Error Host(int port, int maxPlayers = 32, bool loopbackOnly = false)
        {
            Close();
            var net = new NetManager(this)
            {
                AutoRecycle = true,
                UnconnectedMessagesEnabled = false,
                DisconnectTimeout = 10000,
            };
            // Loopback-only needs no firewall exception; it is what tests and a host playing on the same machine use.
            bool started = loopbackOnly ? net.Start(IPAddress.Loopback, IPAddress.IPv6Loopback, port) : net.Start(port);
            if (!started)
            {
                net.Stop();
                return Error.CantCreate;
            }
            _net = net;
            Server = new ServerEntityManager(_types(), HeaderByte, _tickRate, ServerSendRate.EqualToFPS);
            Hosted?.Invoke();
            return Error.Ok;
        }

        /// <summary>Connects to a host.</summary>
        public Error Join(string address, int port)
        {
            Close();
            _net = new NetManager(this)
            {
                AutoRecycle = true,
                UnconnectedMessagesEnabled = false,
                DisconnectTimeout = 10000,
            };
            bool localName = string.Equals(address, "localhost", StringComparison.OrdinalIgnoreCase);
            bool localAddress = IPAddress.TryParse(address, out IPAddress? destination) && IPAddress.IsLoopback(destination);
            if (localAddress && destination?.AddressFamily == AddressFamily.InterNetwork)
                _net.IPv6Enabled = false;
            bool started = localName || localAddress
                ? _net.Start(IPAddress.Loopback, IPAddress.IPv6Loopback, 0)
                : _net.Start();
            if (!started)
            {
                Close();
                return Error.CantCreate;
            }
            if (_net.Connect(localName ? "localhost" : address, port, _connectionKey) == null)
            {
                Close();
                return Error.CantConnect;
            }
            return Error.Ok;
        }

        /// <summary>Polls the socket and advances the simulation by however many logic ticks are due. Call once per frame.</summary>
        public void Update()
        {
            _net?.PollEvents();
            Manager?.Update();
            Updated?.Invoke();
        }

        /// <summary>Sends a game packet. Its first byte must not be <see cref="HeaderByte"/>.</summary>
        public void SendApplicationPacket(byte[] payload, NetPeer peer, DeliveryMethod method = DeliveryMethod.ReliableOrdered)
        {
            if (payload.Length > 0 && payload[0] == HeaderByte)
            {
                throw new ArgumentException($"The first byte of an application packet must differ from the entity system header 0x{HeaderByte:X2}.", nameof(payload));
            }
            peer.Send(payload, method);
        }

        /// <summary>Stops hosting or disconnects, and drops every entity.</summary>
        public void Close()
        {
            _net?.Stop();
            _net = null;
            Server?.Reset();
            Client?.Reset();
            Server = null;
            Client = null;
            _players.Clear();
            Closed?.Invoke();
        }

        /// <inheritdoc />
        public void Dispose() => Close();

        void INetEventListener.OnConnectionRequest(ConnectionRequest request)
        {
            if (Server == null)
            {
                request.Reject();
            }
            else if (string.IsNullOrEmpty(_connectionKey))
            {
                request.Accept();
            }
            else
            {
                request.AcceptIfKey(_connectionKey);
            }
        }

        void INetEventListener.OnPeerConnected(NetPeer peer)
        {
            var litePeer = new LiteNetLibNetPeer(peer, assignToTag: true);
            if (Server != null)
            {
                NetPlayer player = Server.AddPlayer(litePeer);
                _players[peer] = player;
                PlayerJoined?.Invoke(player);
            }
            else
            {
                Client = new ClientEntityManager(_types(), litePeer, HeaderByte);
                Connected?.Invoke();
            }
        }

        void INetEventListener.OnPeerDisconnected(NetPeer peer, DisconnectInfo disconnectInfo)
        {
            if (Server != null)
            {
                if (_players.Remove(peer, out NetPlayer? player))
                {
                    Server.RemovePlayer(player);
                    PlayerLeft?.Invoke(player);
                }
            }
            else if (Client != null)
            {
                Client.Reset();
                Client = null;
                Disconnected?.Invoke();
            }
        }

        void INetEventListener.OnNetworkReceive(NetPeer peer, NetPacketReader reader, byte channel, DeliveryMethod deliveryMethod)
        {
            if (reader.AvailableBytes == 0)
            {
                return;
            }
            if (reader.PeekByte() == HeaderByte)
            {
                // The manager expects its header byte to still be in the buffer it is handed.
                ReadOnlySpan<byte> payload = reader.GetRemainingBytesSpan();
                if (Server != null)
                {
                    if (_players.TryGetValue(peer, out NetPlayer? player))
                    {
                        Server.Deserialize(player.Peer, payload);
                    }
                }
                else
                {
                    Client?.Deserialize(payload);
                }
                return;
            }
            ApplicationPacketReceived?.Invoke(peer, reader.GetRemainingBytes());
        }

        void INetEventListener.OnNetworkReceiveUnconnected(IPEndPoint remoteEndPoint, NetPacketReader reader, UnconnectedMessageType messageType)
        {
        }

        void INetEventListener.OnNetworkError(IPEndPoint endPoint, System.Net.Sockets.SocketError socketError)
        {
            GD.PushWarning($"[JoltLNSession] Socket error ({endPoint}): {socketError}");
        }

        void INetEventListener.OnNetworkLatencyUpdate(NetPeer peer, int latency)
        {
        }
    }
}
