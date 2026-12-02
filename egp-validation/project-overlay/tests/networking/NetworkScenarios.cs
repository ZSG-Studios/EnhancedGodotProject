#nullable enable
using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using Stopwatch = System.Diagnostics.Stopwatch;
using System.Linq;
using System.Threading.Tasks;
using Friflo.Engine.ECS;
using Gde.FrifloLN;
using Gde.Tests;
using Godot;
using GodotLiteNet;

public partial class NetworkScenarios : Node
{
    private const string Key = "egp-friflo-scenario";
    internal static readonly bool ExtendedStress =
        System.Environment.GetEnvironmentVariable("EGP_NETWORK_STRESS") == "extended";
    private static readonly int Entities = ExtendedStress ? 128 : 64;
    private static readonly int Burst = ExtendedStress ? 60 : 24;
    private static readonly int Generations = ExtendedStress ? 3 : 2;
    private const ushort Request = 11, Reply = 12;
    private const int HostPeer = LiteNetTransport.TargetPeerServer;

    private sealed class Connection
    {
        public long OwnedId;
        public Entity OwnedEntity;
        public long TemporaryId;
        public Entity TemporaryEntity;
        public int Requests;
    }

    public override void _Ready() => EgpTestHarness.Run(this, "friflo-network-lifecycle", Run);

    private async Task Run(EgpTestContext context)
    {
        if (context.Role == EgpTestRole.Client)
        {
            await RunClient(context, context.Port);
            return;
        }

        var store = new EntityStore();
        var host = new FrifloNetSession { Name = "ScenarioHost" };
        AddChild(host);
        int remoteCount = context.Role == EgpTestRole.Local ? 1 : context.PeerCount;
        context.Require(remoteCount > 0, "the host expects at least one client");
        context.Check("host rejects a port outside the UDP range",
            host.Host(store, -1, loopbackOnly: true) == Error.InvalidParameter);
        context.Require(host.Host(store, context.Port, remoteCount + 1, Key, loopbackOnly: true) == Error.Ok &&
            host.ListenPort > 0 && host.IsHost && host.LocalPeerId == HostPeer, "the host binds only to localhost");
        context.Check("a second Host call is rejected", host.Host(store, 0) == Error.AlreadyInUse);
        var authoritative = new Entity[Entities];
        for (int i = 0; i < Entities; i++)
        {
            Entity entity = store.CreateEntity();
            authoritative[i] = entity;
            long id = host.Publish(entity, Payload(i, sizeof(int)));
            context.Require(id == i + 1 && host.TryGetEntity(id, out Entity mapped) && mapped == entity,
                $"published entity {i} has the expected host mapping");
        }
        context.Check("unknown state identity returns DoesNotExist",
            host.PublishState(long.MaxValue, Array.Empty<byte>()) == Error.DoesNotExist);
        context.Check("the host rejects state exceeding the protocol limit",
            host.PublishState(1, new byte[FrifloNetSession.MaxPayloadBytes + 1]) == Error.InvalidParameter);
        context.Check("Publish rejects duplicate, foreign-store, and unknown-owner entities",
            NetworkContracts.Throws<ArgumentException>(() => host.Publish(authoritative[0])) &&
            NetworkContracts.Throws<ArgumentException>(() => host.Publish(new EntityStore().CreateEntity())) &&
            NetworkContracts.Throws<ArgumentOutOfRangeException>(() => host.Publish(store.CreateEntity(), ownerPeer: int.MaxValue)));
        context.Check("SendMessage rejects an unknown destination",
            host.SendMessage(1, Reply, Array.Empty<byte>(), int.MaxValue) == Error.DoesNotExist);

        var peers = new Dictionary<int, Connection>();
        int departures = 0;
        int totalRequests = 0;
        long requestBytes = 0, replyBytes = 0;
        bool updated = false;
        host.PeerReady += peer =>
        {
            Entity owned = store.CreateEntity();
            Entity temporary = store.CreateEntity();
            peers.Add(peer, new Connection
            {
                OwnedId = host.Publish(owned, ownerPeer: peer), OwnedEntity = owned,
                TemporaryId = host.Publish(temporary, new byte[] { 1 }, peer), TemporaryEntity = temporary,
            });
        };
        host.MessageReceived += (sender, id, entity, type, payload) =>
        {
            if (!peers.TryGetValue(sender, out Connection? peer))
            {
                context.Check("the request comes from a known client", false);
                return;
            }
            int index = peer.Requests++;
            totalRequests++;
            requestBytes += payload.Length;
            byte[] expected = RequestBytes(index);
            context.Check($"request {index} round-trips with client ownership and ordered bytes",
                index < Burst && id == peer.OwnedId && entity == peer.OwnedEntity && type == Request &&
                payload.Span.SequenceEqual(expected));
            if (index == 0)
            {
                context.Check("Unpublish removes a temporary identity while leaving its authoritative entity",
                    host.Unpublish(peer.TemporaryId) && !host.Unpublish(peer.TemporaryId) && !peer.TemporaryEntity.IsNull);
                peer.TemporaryEntity.DeleteEntity();
            }
            if (!updated)
            {
                updated = true;
                context.Check("the host broadcasts the authoritative state change",
                    host.PublishState(1, Payload(-1, FrifloNetSession.MaxPayloadBytes)) == Error.Ok);
            }
            Error send = host.SendMessage(id, Reply, expected, sender);
            if (send == Error.Ok)
                replyBytes += expected.Length;
            context.Check("the host targets the acknowledging message to the sender", send == Error.Ok);
        };
        host.PeerLeft += peer =>
        {
            if (!peers.Remove(peer, out Connection? departed))
            {
                context.Check("departing peer has an ownership entry", false);
                return;
            }
            departures++;
            context.Check("disconnect unpublishes the owner’s replica and preserves its host entity",
                departed.Requests == Burst && !host.TryGetEntity(departed.OwnedId, out _) && !departed.OwnedEntity.IsNull);
        };

        var timer = Stopwatch.StartNew();
        try
        {
            if (context.Role != EgpTestRole.Local)
                context.SignalReady(host.ListenPort);
            // The matrix starts one remote process. A listen host supplies its second, local seat.
            if (context.Role is EgpTestRole.Local or EgpTestRole.ListenServer)
                await RunClient(context, host.ListenPort);

            await Until(context, () => departures == remoteCount * Generations, "all clients disconnect after the configured sessions");
            context.Check("every session delivered its entire deterministic burst",
                totalRequests == remoteCount * Generations * Burst);
            context.Check("disconnect preserves all host-owned mappings",
                authoritative.Select((entity, i) => host.TryGetEntity(i + 1, out Entity live) && live == entity).All(value => value));
            Entity deleted = authoritative[^1];
            deleted.DeleteEntity();
            await context.NextFrame();
            await context.NextFrame();
            context.Check("host polling removes deleted ECS identities",
                !host.TryGetEntity(Entities, out _) && !host.Unpublish(Entities));
            GD.Print($"[net-metric] friflo profile={(ExtendedStress ? "extended" : "default")} seed={context.Seed} " +
                $"entities={Entities} messages={totalRequests} request_bytes={requestBytes} reply_bytes={replyBytes} " +
                $"peers={remoteCount} disconnects={departures} reconnects={departures - remoteCount} elapsed_ms={timer.ElapsedMilliseconds}");
        }
        finally
        {
            host.Close();
            host.QueueFree();
        }
    }

    private async Task RunClient(EgpTestContext context, int port)
    {
        var client = new FrifloNetSession { Name = "ScenarioClient" };
        AddChild(client);
        var store = new EntityStore();
        var received = new Dictionary<long, Entity>();
        long owned = 0, temporary = 0;
        int replies = 0, closed = 0;
        bool finalState = false, explicitDespawn = false;
        client.SessionClosed += () => closed++;
        client.ReplicaSpawned += (id, entity, owner, state) =>
        {
            received.Add(id, entity);
            if (id <= Entities)
            {
                bool capturedUpdate = id == 1 && state.Span.SequenceEqual(Payload(-1, FrifloNetSession.MaxPayloadBytes));
                context.Check($"late snapshot {id} preserves identity, store and payload",
                    entity.Store == store && owner == HostPeer &&
                    (capturedUpdate || state.Span.SequenceEqual(Payload((int)id - 1, sizeof(int)))));
                finalState |= capturedUpdate;
            }
            else if (owner == client.LocalPeerId)
            {
                if (state.IsEmpty)
                    owned = id;
                else if (state.Span.SequenceEqual(new byte[] { 1 }))
                    temporary = id;
            }
        };
        client.ReplicaDespawned += id =>
        {
            bool found = received.Remove(id, out Entity removed);
            if (id == temporary)
            {
                explicitDespawn = true;
                context.Check("ReplicaDespawned removes the temporary replica from the store and session",
                    found && removed.IsNull && !client.TryGetEntity(id, out _));
            }
        };
        client.ReplicaStateChanged += (id, entity, state) =>
        {
            if (id == 1 && received.TryGetValue(id, out Entity mapped) && mapped == entity)
                finalState = state.Span.SequenceEqual(Payload(-1, FrifloNetSession.MaxPayloadBytes));
        };
        client.MessageReceived += (sender, id, entity, type, payload) =>
        {
            int index = replies++;
            context.Check($"reply {index} returns on the same owned replica",
                index < Burst && sender == HostPeer && id == owned && type == Reply &&
                received.TryGetValue(id, out Entity mapped) && mapped == entity &&
                payload.Span.SequenceEqual(RequestBytes(index)));
        };

        try
        {
            context.Check("Join rejects port zero before touching the transport",
                client.Join(store, "127.0.0.1", 0, Key) == Error.InvalidParameter);
            context.Check("SendMessage rejects an unconfigured session",
                client.SendMessage(1, Request, Array.Empty<byte>()) == Error.Unconfigured);
            for (int generation = 0; generation < Generations; generation++)
            {
                received.Clear();
                owned = 0;
                temporary = 0;
                replies = 0;
                finalState = false;
                explicitDespawn = false;
                context.Require(client.Join(store, "127.0.0.1", port, Key) == Error.Ok, "client joins over localhost");
                context.Check("reentrant Join is rejected", client.Join(store, "127.0.0.1", port, Key) == Error.AlreadyInUse);
                await Until(context, () => owned > Entities && temporary > Entities &&
                    received.Keys.Count(id => id <= Entities) == Entities,
                    "client owns an identity and receives the entire late snapshot");
                context.Check("Publish rejects a client session",
                    NetworkContracts.Throws<InvalidOperationException>(() => client.Publish(store.CreateEntity())));
                context.Check("client cannot publish state or unpublish a host identity",
                    client.PublishState(1, Array.Empty<byte>()) == Error.Unauthorized && !client.Unpublish(1));
                context.Check("client cannot message for a host-owned entity",
                    client.SendMessage(1, Request, Array.Empty<byte>()) == Error.Unauthorized);
                context.Check("client cannot address an owned command to another client",
                    client.SendMessage(owned, Request, Array.Empty<byte>(), HostPeer + 1) == Error.Unauthorized);
                context.Check("client rejects an oversized command",
                    client.SendMessage(owned, Request, new byte[FrifloNetSession.MaxPayloadBytes + 1]) == Error.InvalidParameter);
                for (int index = 0; index < Burst; index++)
                    context.Require(client.SendMessage(owned, Request, RequestBytes(index)) == Error.Ok, $"send command {index}");
                await Until(context, () => replies == Burst && finalState && explicitDespawn,
                    "ordered replies, updated fragmented state and explicit despawn arrive");
                Entity originalReplica = received[1];
                client.Close();
                context.Check("Close removes client replicas and emits one lifecycle event",
                    originalReplica.IsNull && !client.TryGetEntity(1, out _) && closed == generation + 1);
                client.Close();
                context.Check("Close is idempotent", closed == generation + 1);
                await context.NextFrame();
            }
        }
        finally
        {
            client.Close();
            client.QueueFree();
        }
    }

    internal static async Task Until(EgpTestContext context, Func<bool> condition, string description, Action? poll = null)
    {
        var timeout = Stopwatch.StartNew();
        while (!condition() && timeout.Elapsed < TimeSpan.FromSeconds(ExtendedStress ? 40 : 25))
        {
            poll?.Invoke();
            await context.NextFrame();
        }
        context.Require(condition(), description);
    }

    internal static byte[] Payload(int index, int count)
    {
        var bytes = new byte[count];
        BinaryPrimitives.WriteInt32LittleEndian(bytes, index);
        for (int i = sizeof(int); i < count; i++)
            bytes[i] = unchecked((byte)(index * 31 + i * 17));
        return bytes;
    }

    private static byte[] RequestBytes(int index) =>
        Payload(index, index % 3 == 0 ? FrifloNetSession.MaxPayloadBytes : index % 3 == 1 ? 1400 : sizeof(int));
}
