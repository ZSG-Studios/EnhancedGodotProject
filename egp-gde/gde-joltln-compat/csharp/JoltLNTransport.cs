// Transport seam of the joltln shim. The core types never touch a socket; this adapter puts their
// byte payloads on LiteNetLib connections. LiteEntitySystem can be layered on top later without
// changing the tick, rollback or input code.
#nullable enable

using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using LiteNetLib;

namespace Gde.JoltLN
{
    /// <summary>What the shim needs from a network transport.</summary>
    public interface IJoltLNTransport
    {
        /// <summary>Raised for every shim payload received from a peer.</summary>
        event Action<byte[], int, int>? Received;

        /// <summary>Raised when a peer connects. The id is the transport's connection id.</summary>
        event Action<int>? PeerConnected;

        /// <summary>Raised when a peer disconnects.</summary>
        event Action<int>? PeerDisconnected;

        /// <summary>Sends a payload to one peer, or to every peer when id is negative.</summary>
        void Send(byte[] payload, int connectionId = -1);

        /// <summary>Polls the transport. Call once per frame.</summary>
        void Poll();

        /// <summary>Closes everything.</summary>
        void Stop();
    }

    /// <summary>Routes shim payloads over LiteNetLib reliable-ordered channels.</summary>
    public sealed class LiteNetLibTransport : IJoltLNTransport, INetEventListener
    {
        private const string ConnectionKey = "gde-joltln";
        private readonly NetManager _net;
        private readonly Dictionary<int, NetPeer> _peers = new Dictionary<int, NetPeer>();
        private int _nextConnectionId = 1;

        /// <inheritdoc />
        public event Action<byte[], int, int>? Received;

        /// <inheritdoc />
        public event Action<int>? PeerConnected;

        /// <inheritdoc />
        public event Action<int>? PeerDisconnected;

        /// <summary>True while hosting or connected.</summary>
        public bool IsRunning => _net.IsRunning;

        /// <summary>Number of connected peers.</summary>
        public int PeerCount => _net.ConnectedPeersCount;

        /// <summary>
        /// Creates the transport. Every message goes on the single reliable-ordered channel, so
        /// inputs and states reach the other side in the order they were sent.
        /// </summary>
        public LiteNetLibTransport()
        {
            _net = new NetManager(this)
            {
                UnconnectedMessagesEnabled = false,
                DisconnectTimeout = 5000,
                UpdateTime = 15,
            };
        }

        /// <summary>Hosts on a port. Every connecting peer is accepted.</summary>
        public bool Host(int port)
        {
            return _net.Start(port);
        }

        /// <summary>Connects to a host.</summary>
        public bool Connect(string address, int port)
        {
            return _net.Start() && _net.Connect(address, port, ConnectionKey) != null;
        }

        /// <inheritdoc />
        public void Send(byte[] payload, int connectionId = -1)
        {
            if (connectionId < 0)
            {
                _net.SendToAll(payload, DeliveryMethod.ReliableOrdered);
            }
            else if (_peers.TryGetValue(connectionId, out NetPeer? peer))
            {
                peer.Send(payload, DeliveryMethod.ReliableOrdered);
            }
        }

        /// <inheritdoc />
        public void Poll() => _net.PollEvents();

        /// <inheritdoc />
        public void Stop()
        {
            _net.DisconnectAll();
            _net.Stop();
            _peers.Clear();
        }

        void INetEventListener.OnPeerConnected(NetPeer peer)
        {
            int id = _nextConnectionId++;
            peer.Tag = id;
            _peers[id] = peer;
            PeerConnected?.Invoke(id);
        }

        void INetEventListener.OnPeerDisconnected(NetPeer peer, DisconnectInfo disconnectInfo)
        {
            if (peer.Tag is int id && _peers.Remove(id))
            {
                PeerDisconnected?.Invoke(id);
            }
        }

        void INetEventListener.OnNetworkError(IPEndPoint endPoint, SocketError socketError)
        {
        }

        void INetEventListener.OnNetworkLatencyUpdate(NetPeer peer, int latency)
        {
        }

        void INetEventListener.OnNetworkReceive(NetPeer peer, NetPacketReader reader, byte channel, DeliveryMethod deliveryMethod)
        {
            // The segment is the payload of this one message inside the datagram's buffer.
            ArraySegment<byte> payload = reader.GetRemainingBytesSegment();
            Received?.Invoke(payload.Array ?? Array.Empty<byte>(), payload.Offset, payload.Count);
        }

        void INetEventListener.OnNetworkReceiveUnconnected(IPEndPoint remoteEndPoint, NetPacketReader reader, UnconnectedMessageType messageType)
        {
        }

        void INetEventListener.OnConnectionRequest(ConnectionRequest request)
        {
            request.AcceptIfKey(ConnectionKey);
        }
    }
}
