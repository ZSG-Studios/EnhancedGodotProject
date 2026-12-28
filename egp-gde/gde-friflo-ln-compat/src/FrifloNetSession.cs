using System;
using System.Collections.Generic;
using Friflo.Engine.ECS;
using Godot;
using GodotLiteNet;

namespace Gde.FrifloLN;

/// <summary>A host-authoritative Friflo ECS session driven by the Godot scene tree.</summary>
public partial class FrifloNetSession : Node
{
    public const int MaxPayloadBytes = FrifloNetPacket.MaxPayloadBytes;
    private const string ConnectionKey = "gde-friflo-ln/1";
    private const int HostPeer = LiteNetTransport.TargetPeerServer;
    private const byte SessionChannel = 0;

    private sealed record Entry(Entity Entity, int OwnerPeer, byte[] State);

    private readonly Dictionary<long, Entry> _entities = new();
    private readonly Dictionary<Entity, long> _published = new();
    private readonly HashSet<int> _connectedPeers = new();
    private readonly HashSet<int> _readyPeers = new();
    private readonly Queue<int> _pendingDisconnects = new();
    private readonly List<long> _deleted = new();
    private LiteNetTransport? _transport;
    private EntityStore? _store;
    private long _nextId;
    private bool _sentReady;
    private bool _isHost;

    public bool IsHost => _isHost;
    public int LocalPeerId => _transport?.UniqueId ?? 0;
    public int ListenPort => IsHost ? _transport?.NetManager?.LocalPort ?? 0 : 0;

    public event Action<int>? PeerReady;
    public event Action<int>? PeerLeft;
    public event Action<long, Entity, int, ReadOnlyMemory<byte>>? ReplicaSpawned;
    public event Action<long, Entity, ReadOnlyMemory<byte>>? ReplicaStateChanged;
    public event Action<long>? ReplicaDespawned;
    public event Action<int, long, Entity, ushort, ReadOnlyMemory<byte>>? MessageReceived;
    public event Action? SessionClosed;

    /// <summary>Starts a host. Port zero lets the OS select a port.</summary>
    /// <remarks>The store stays bound until Close. To replace it, close the session, then host with the new store.</remarks>
    public Error Host(EntityStore store, int port, int maxClients = 32, string connectionKey = ConnectionKey, bool loopbackOnly = false)
    {
        ArgumentNullException.ThrowIfNull(store);
        if (_store != null)
            return Error.AlreadyInUse;
        if (port is < 0 or > 65535)
            return Error.InvalidParameter;

        LiteNetTransport transport = GetTransport();
        Error result = loopbackOnly
            ? transport.CreateLoopbackServer(port, maxClients, connectionKey, channelsCount: 1)
            : transport.CreateServer(port, maxClients, connectionKey, channelsCount: 1);
        if (result == Error.Ok)
        {
            _store = store;
            _isHost = true;
        }
        return result;
    }

    /// <summary>Connects a client. Replicas are created in the supplied store after the handshake.</summary>
    /// <remarks>The store stays bound until Close. To replace it, close the session, then join with the new store.</remarks>
    public Error Join(EntityStore store, string address, int port, string connectionKey = ConnectionKey)
    {
        ArgumentNullException.ThrowIfNull(store);
        if (_store != null)
            return Error.AlreadyInUse;
        if (port is <= 0 or > 65535)
            return Error.InvalidParameter;

        Error result = GetTransport().CreateClient(address, port, connectionKey, channelsCount: 1);
        if (result == Error.Ok)
            _store = store;
        return result;
    }

    /// <summary>Registers a host entity and returns its session-local network identity.</summary>
    public long Publish(Entity entity, ReadOnlySpan<byte> initialState = default, int ownerPeer = HostPeer)
    {
        if (!IsHost)
            throw new InvalidOperationException("Only the host can publish entities.");
        if (entity.IsNull || entity.Store != _store || _published.ContainsKey(entity))
            throw new ArgumentException("Expected an unpublished live entity from the host store.", nameof(entity));
        if (ownerPeer != HostPeer && !_readyPeers.Contains(ownerPeer))
            throw new ArgumentOutOfRangeException(nameof(ownerPeer));
        if (initialState.Length > MaxPayloadBytes)
            throw new ArgumentOutOfRangeException(nameof(initialState));

        long id = checked(++_nextId);
        var entry = new Entry(entity, ownerPeer, initialState.ToArray());
        _entities.Add(id, entry);
        _published.Add(entity, id);
        Broadcast(FrifloNetPacket.Encode(PacketKind.Spawn, id, ownerPeer, entry.State));
        return id;
    }

    /// <summary>Replaces the host's complete state payload for an entity.</summary>
    public Error PublishState(long id, ReadOnlySpan<byte> state)
    {
        if (!IsHost)
            return Error.Unauthorized;
        if (state.Length > MaxPayloadBytes)
            return Error.InvalidParameter;
        if (!_entities.TryGetValue(id, out Entry? entry) || entry.Entity.IsNull)
            return Error.DoesNotExist;

        _entities[id] = entry with { State = state.ToArray() };
        return Broadcast(FrifloNetPacket.Encode(PacketKind.State, id, data: state));
    }

    /// <summary>Removes a network identity. The host keeps its original Friflo entity.</summary>
    public bool Unpublish(long id)
    {
        if (!IsHost || !_entities.Remove(id, out Entry? entry))
            return false;

        _published.Remove(entry.Entity);
        Broadcast(FrifloNetPacket.Encode(PacketKind.Despawn, id));
        return true;
    }

    /// <summary>Looks up the Friflo entity corresponding to a live network identity.</summary>
    public bool TryGetEntity(long id, out Entity entity)
    {
        if (_entities.TryGetValue(id, out Entry? entry) && !entry.Entity.IsNull)
        {
            entity = entry.Entity;
            return true;
        }

        entity = default;
        return false;
    }

    /// <summary>Routes a message about an entity. A client may send only for an entity it owns.</summary>
    public Error SendMessage(long id, ushort type, ReadOnlySpan<byte> payload, int peerId = 0)
    {
        if (_store == null || _transport?.Status != LiteNetConnectionStatus.Connected)
            return Error.Unconfigured;
        if (payload.Length > MaxPayloadBytes)
            return Error.InvalidParameter;
        if (!_entities.TryGetValue(id, out Entry? entry) || entry.Entity.IsNull)
            return Error.DoesNotExist;

        if (!IsHost)
        {
            if (entry.OwnerPeer != LocalPeerId || (peerId != 0 && peerId != HostPeer))
                return Error.Unauthorized;
            return Send(FrifloNetPacket.Encode(PacketKind.Message, id, type, payload), HostPeer);
        }

        if (peerId != 0 && !_readyPeers.Contains(peerId))
            return Error.DoesNotExist;
        byte[] packet = FrifloNetPacket.Encode(PacketKind.Message, id, type, payload);
        return peerId == 0 ? Broadcast(packet) : Send(packet, peerId);
    }

    public override void _Process(double delta)
    {
        if (_store == null || _transport == null)
            return;

        _transport.Poll();
        if (_transport.Status == LiteNetConnectionStatus.Disconnected)
        {
            Close();
            return;
        }

        if (IsHost)
        {
            while (_pendingDisconnects.TryDequeue(out int peer))
            {
                if (_readyPeers.Remove(peer))
                {
                    foreach ((long id, Entry entry) in _entities)
                    {
                        if (entry.OwnerPeer == peer)
                            _deleted.Add(id);
                    }
                    UnpublishDeletedEntries();
                    PeerLeft?.Invoke(peer);
                }
                if (_store == null)
                    return;
            }

            foreach ((long id, Entry entry) in _entities)
            {
                if (entry.Entity.IsNull)
                    _deleted.Add(id);
            }
            UnpublishDeletedEntries();
        }
        else if (!_sentReady && _transport.Status == LiteNetConnectionStatus.Connected)
        {
            _sentReady = Send(FrifloNetPacket.Encode(PacketKind.Ready), HostPeer) == Error.Ok;
        }

        while (_store != null && _transport.AvailablePacketCount != 0)
        {
            byte[] bytes = _transport.GetNextPacket(out int sender, out byte channel, out LiteNetTransferMode mode);
            if (channel != SessionChannel || mode != LiteNetTransferMode.Reliable || !FrifloNetPacket.TryRead(bytes, out var packet))
                continue;

            if (IsHost)
                ReceiveFromClient(sender, packet);
            else if (sender == HostPeer && _sentReady)
                ReceiveFromHost(packet);
        }
    }

    /// <summary>Ends the session, removes client replicas, and releases the transport.</summary>
    public void Close()
    {
        if (_store == null)
            return;

        // Godot exits the transport child first, so its server flag may already be cleared.
        bool deleteReplicas = !_isHost;
        _isHost = false;
        _store = null;
        _transport?.Close();
        var entries = new List<Entry>(_entities.Values);
        _entities.Clear();
        _published.Clear();
        _connectedPeers.Clear();
        _readyPeers.Clear();
        _pendingDisconnects.Clear();
        _sentReady = false;

        if (deleteReplicas)
        {
            foreach (Entry entry in entries)
            {
                if (!entry.Entity.IsNull)
                    entry.Entity.DeleteEntity();
            }
        }
        SessionClosed?.Invoke();
    }

    public override void _ExitTree() => Close();

    private LiteNetTransport GetTransport()
    {
        if (_transport == null)
        {
            _transport = new LiteNetTransport { EnableServerRelay = false, ProcessMode = ProcessModeEnum.Disabled };
            _transport.PeerConnected += peer => _connectedPeers.Add(peer);
            _transport.PeerDisconnected += peer =>
            {
                _connectedPeers.Remove(peer);
                _pendingDisconnects.Enqueue(peer);
            };
            AddChild(_transport);
        }
        return _transport;
    }

    private void ReceiveFromClient(int sender, FrifloNetPacket packet)
    {
        // Poll may queue a Ready before disconnecting the same peer.
        if (packet.Kind == PacketKind.Ready && sender > HostPeer &&
            _connectedPeers.Contains(sender) && _readyPeers.Add(sender))
        {
            foreach ((long id, Entry entry) in _entities)
            {
                if (!entry.Entity.IsNull)
                    Send(FrifloNetPacket.Encode(PacketKind.Spawn, id, entry.OwnerPeer, entry.State), sender);
            }
            PeerReady?.Invoke(sender);
        }
        else if (packet.Kind == PacketKind.Message && _readyPeers.Contains(sender) &&
                 _entities.TryGetValue(packet.Id, out Entry? entry) && entry.OwnerPeer == sender && !entry.Entity.IsNull)
        {
            MessageReceived?.Invoke(sender, packet.Id, entry.Entity, (ushort)packet.Route, packet.Data);
        }
    }

    private void ReceiveFromHost(FrifloNetPacket packet)
    {
        if (packet.Kind == PacketKind.Spawn && !_entities.ContainsKey(packet.Id))
        {
            Entity entity = _store!.CreateEntity();
            _entities.Add(packet.Id, new Entry(entity, packet.Route, Array.Empty<byte>()));
            ReplicaSpawned?.Invoke(packet.Id, entity, packet.Route, packet.Data);
        }
        else if (packet.Kind == PacketKind.Despawn && _entities.Remove(packet.Id, out Entry? removed))
        {
            if (!removed.Entity.IsNull)
                removed.Entity.DeleteEntity();
            ReplicaDespawned?.Invoke(packet.Id);
        }
        else if (TryGetEntity(packet.Id, out Entity entity))
        {
            if (packet.Kind == PacketKind.State)
                ReplicaStateChanged?.Invoke(packet.Id, entity, packet.Data);
            else if (packet.Kind == PacketKind.Message)
                MessageReceived?.Invoke(HostPeer, packet.Id, entity, (ushort)packet.Route, packet.Data);
        }
    }

    private Error Send(byte[] packet, int peer) => _transport!.Send(packet, peer, SessionChannel, LiteNetTransferMode.Reliable);

    private void UnpublishDeletedEntries()
    {
        foreach (long id in _deleted)
            Unpublish(id);
        _deleted.Clear();
    }

    private Error Broadcast(byte[] packet)
    {
        Error result = Error.Ok;
        foreach (int peer in _readyPeers)
        {
            Error sent = Send(packet, peer);
            if (sent != Error.Ok)
                result = sent;
        }
        return result;
    }
}
