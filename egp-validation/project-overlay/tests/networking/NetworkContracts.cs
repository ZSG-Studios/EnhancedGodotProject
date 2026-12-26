#nullable enable
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Threading.Tasks;
using Friflo.Engine.ECS;
using Friflo.Engine.ECS.Serialize;
using Gde.JoltLN;
using Gde.Tests;
using Godot;
using GodotLiteNet;
using LiteEntitySystem;
using LiteEntitySystem.Transport;
using LiteNetLib;

public struct NetworkProbeState : IComponent
{
    public int Value;
}

public partial class NetworkContracts : Node
{
    private const string Address = "127.0.0.1";
    private const int HostPeer = LiteNetTransport.TargetPeerServer;
    private enum ProbeEntityId { Probe = 1 }

    private sealed class ProbeEntity(EntityParams parameters) : EntityLogic(parameters)
    {
        public SyncVar<int> Value;
    }

    private static EntityTypesMap ProbeTypes() => new EntityTypesMap<ProbeEntityId>()
        .Register(ProbeEntityId.Probe, parameters => new ProbeEntity(parameters));

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "network-contracts", Run);

    private async Task<string> Run(EgpTestContext context)
    {
        string digest = CheckEcs(context);
        await CheckNativeBridge(context);
        await CheckManagedRelay(context);
        await CheckJoltLn(context);
        return "ecs:" + digest + ";native:max-packet;relay:routing;joltln:application-and-state";
    }

    private static string CheckEcs(EgpTestContext context)
    {
        int entityCount = NetworkScenarios.ExtendedStress ? 1024 : 256;
        int updates = NetworkScenarios.ExtendedStress ? 16384 : 4096;
        var timer = System.Diagnostics.Stopwatch.StartNew();
        var store = new EntityStore();
        var entities = new Entity[entityCount];
        for (int i = 0; i < entities.Length; i++)
            entities[i] = store.CreateEntity(new NetworkProbeState { Value = i });

        var rng = new Random(context.Seed);
        int[] expected = new int[entityCount];
        for (int i = 0; i < entities.Length; i++)
            expected[i] = i;
        for (int i = 0; i < updates; i++)
        {
            int slot = rng.Next(entities.Length);
            int delta = rng.Next(-100, 101);
            entities[slot].GetComponent<NetworkProbeState>().Value += delta;
            expected[slot] += delta;
        }
        int mismatches = 0;
        var payload = new byte[entityCount * sizeof(int)];
        for (int i = 0; i < entities.Length; i++)
        {
            int value = entities[i].GetComponent<NetworkProbeState>().Value;
            if (value != expected[i])
                mismatches++;
            System.Buffers.Binary.BinaryPrimitives.WriteInt32LittleEndian(payload.AsSpan(i * sizeof(int)), value);
        }
        context.Check($"{entityCount} Friflo entities match their reference state after {updates} seeded updates", mismatches == 0);
        var independent = new EntityStore();
        var serializer = new EntitySerializer();
        using var serialized = new MemoryStream();
        serializer.WriteStore(store, serialized);
        serialized.Position = 0;
        serializer.ReadIntoStore(independent, serialized);
        for (int i = 0; i < entities.Length; i++)
        {
            Entity restored = independent.GetEntityById(entities[i].Id);
            context.Require(!restored.IsNull && restored.Store == independent &&
                restored.GetComponent<NetworkProbeState>().Value == expected[i], $"Friflo serializer restores entity {i}");
        }
        Entity other = independent.GetEntityById(entities[0].Id);
        entities[0].DeleteEntity();
        context.Check("deletion invalidates the original handle and leaves the independent entity live",
            entities[0].IsNull && !other.IsNull);
        string digest = Convert.ToHexString(SHA256.HashData(payload));
        GD.Print($"[net-metric] ecs seed={context.Seed} entities={entityCount} updates={updates} digest={digest} elapsed_ms={timer.ElapsedMilliseconds}");
        return digest;
    }

    private async Task CheckNativeBridge(EgpTestContext context)
    {
        context.Require(ClassDB.CanInstantiate(NativeLiteNetTransport.ClassName), "the native LiteNet bridge is registered");
        Node host = NativeLiteNetTransport.Create();
        Node client = NativeLiteNetTransport.Create();
        AddChild(host);
        AddChild(client);
        using Variant instance = ClassDB.Instantiate(NativeLiteNetTransport.ClassName);
        Node unbound = (Node)instance.AsGodotObject()!;
        int connected = 0, disconnected = 0;
        host.Connect("peer_connected", Callable.From<int>(peer => connected++));
        host.Connect("peer_disconnected", Callable.From<int>(peer => disconnected++));
        try
        {
            using Variant hostBound = host.Call("is_bound");
            using Variant clientBound = client.Call("is_bound");
            context.Check("unbound native creation and packet methods reject dispatch",
                CallInt(unbound, "create_server", 0) == (int)Error.Unconfigured &&
                CallInt(unbound, "send", new byte[4], HostPeer) == (int)Error.Unconfigured);
            context.Check("the native bridge rejects a second managed backend",
                Throws<InvalidOperationException>(() => NativeLiteNetTransport.Bind(host)));
            context.Check("both native nodes expose a bound managed backend", hostBound.AsBool() && clientBound.AsBool());
            context.Check("native server rejects unsupported channel count",
                CallInt(host, "create_server", 0, 2, "egp-native-contract", 65, true) == (int)Error.InvalidParameter);
            context.Check("native client rejects an invalid port",
                CallInt(client, "create_client", Address, 0) == (int)Error.InvalidParameter);
            context.Require(CallInt(host, "create_server", 0, 2, "egp-native-contract", 4, true) == (int)Error.Ok,
                "native loopback server binds an ephemeral port");
            int port = CallInt(host, "get_local_port");
            context.Require(port > 0 && CallInt(client, "create_client", Address, port, "egp-native-contract", 4) == (int)Error.Ok,
                "native client connects to the ephemeral port");
            await NetworkScenarios.Until(context, () => connected == 1 &&
                CallInt(client, "get_status") == (int)LiteNetConnectionStatus.Connected, "native peer connected signal and status");
            int clientId = CallInt(client, "get_unique_id");
            context.Check("native client identity is distinct from the server", clientId > HostPeer);
            context.Check("connected native nodes reject duplicate creation",
                CallInt(host, "create_server", 0) == (int)Error.AlreadyInUse &&
                CallInt(client, "create_client", Address, port) == (int)Error.AlreadyInUse);

            byte[] maximum = NetworkScenarios.Payload(7, LiteNetTransport.MaxPacketSize);
            context.Check("native sends reject an oversized payload, invalid channel, and unreliable fragmentation",
                CallInt(client, "send", new byte[maximum.Length + 1], HostPeer, 0, 0) == (int)Error.InvalidParameter &&
                CallInt(client, "send", new byte[4], HostPeer, 4, 0) == (int)Error.InvalidParameter &&
                CallInt(client, "send", maximum, HostPeer, 0, (int)LiteNetTransferMode.Unreliable) == (int)Error.InvalidParameter);
            context.Require(CallInt(client, "send", maximum, HostPeer, 3, (int)LiteNetTransferMode.Reliable) == (int)Error.Ok,
                "native bridge accepts its maximum reliable payload");
            await NetworkScenarios.Until(context, () => CallInt(host, "get_available_packet_count") == 1,
                "native fragmentation reassembles exactly one logical packet");
            CheckPacket(context, host, maximum, clientId, 3);
            context.Require(CallInt(host, "send", maximum, clientId, 2, (int)LiteNetTransferMode.Reliable) == (int)Error.Ok,
                "native host can target a client with a maximum-size reply");
            await NetworkScenarios.Until(context, () => CallInt(client, "get_available_packet_count") == 1,
                "the reply arrives on the native client");
            CheckPacket(context, client, maximum, HostPeer, 2);
            using Variant closed = client.Call("close");
            await NetworkScenarios.Until(context, () => disconnected == 1, "native host observes disconnect exactly once");
            context.Check("the closed native client rejects sends as unconfigured",
                CallInt(client, "send", new byte[4], HostPeer, 0, 0) == (int)Error.Unconfigured);
            using Variant noPacket = client.Call("get_next_packet");
            using var empty = noPacket.AsGodotDictionary();
            context.Check("native Close clears identity, status and packets",
                CallInt(client, "get_status") == (int)LiteNetConnectionStatus.Disconnected &&
                CallInt(client, "get_unique_id") == 0 && empty.Count == 0);
        }
        finally
        {
            using Variant clientClosed = client.Call("close");
            using Variant hostClosed = host.Call("close");
            client.QueueFree();
            host.QueueFree();
            unbound.Free();
        }
    }

    private async Task CheckManagedRelay(EgpTestContext context)
    {
        const string key = "egp-relay-contract";
        const byte channel = 2;
        var host = new LiteNetTransport();
        var first = new LiteNetTransport();
        var second = new LiteNetTransport();
        var rejected = new LiteNetTransport();
        LiteNetTransport[] participants = { host, first, second, rejected };
        var hostPeers = new HashSet<int>();
        host.PeerConnected += id => hostPeers.Add(id);
        host.PeerDisconnected += id => hostPeers.Remove(id);
        foreach (LiteNetTransport participant in participants)
            AddChild(participant);

        try
        {
            context.Require(host.CreateLoopbackServer(0, 2, key) == Error.Ok, "managed relay host binds localhost");
            int port = host.NetManager!.LocalPort;
            context.Require(first.CreateClient(Address, port, key) == Error.Ok &&
                second.CreateClient(Address, port, key) == Error.Ok, "two relay clients request connection");
            await NetworkScenarios.Until(context, () =>
                first.Status == LiteNetConnectionStatus.Connected && second.Status == LiteNetConnectionStatus.Connected &&
                first.KnownRemotePeers.Contains(second.UniqueId) && second.KnownRemotePeers.Contains(first.UniqueId),
                "both clients learn each other's assigned identities");
            int firstId = first.UniqueId;
            int secondId = second.UniqueId;
            context.Check("relay host sees both unique peers",
                firstId != secondId && hostPeers.SetEquals(new[] { firstId, secondId }));
            byte[] relayed = NetworkScenarios.Payload(21, 1400);
            first.EnableServerRelay = false;
            context.Check("client with relay disabled rejects peer-directed sends",
                first.Send(relayed, secondId, channel) == Error.Unauthorized);
            first.EnableServerRelay = true;
            context.Require(first.Send(relayed, secondId, channel) == Error.Ok, "client targets a second peer through host relay");
            await NetworkScenarios.Until(context, () => second.AvailablePacketCount == 1, "relay delivers one packet");
            ReadManagedPacket(context, second, relayed, firstId, channel);
            int missing = HostPeer + 1;
            while (hostPeers.Contains(missing))
                missing++;
            context.Check("host rejects a missing positive peer and an invalid exclusion ID",
                host.Send(relayed, missing, channel) == Error.DoesNotExist &&
                host.Send(relayed, int.MinValue, channel) == Error.InvalidParameter);

            byte[] exclusion = NetworkScenarios.Payload(22, 4), marker = NetworkScenarios.Payload(23, 4);
            context.Require(host.Send(exclusion, -firstId, channel) == Error.Ok &&
                host.Send(marker, LiteNetTransport.TargetPeerBroadcast, channel) == Error.Ok,
                "host sends exclusion and broadcast on the same ordered channel");
            await NetworkScenarios.Until(context, () => first.AvailablePacketCount >= 1 && second.AvailablePacketCount >= 2,
                "broadcast reaches both peers and exclusion reaches the other peer");
            ReadManagedPacket(context, first, marker, HostPeer, channel);
            ReadManagedPacket(context, second, exclusion, HostPeer, channel);
            ReadManagedPacket(context, second, marker, HostPeer, channel);
            context.Check("the excluded peer does not receive the exclusion packet", first.AvailablePacketCount == 0);

            context.Require(rejected.CreateClient(Address, port, key) == Error.Ok, "an excess client requests admission");
            await NetworkScenarios.Until(context, () => rejected.Status == LiteNetConnectionStatus.Disconnected,
                "a server at capacity rejects the extra client");
            rejected.Close();
            host.DisconnectPeer(firstId);
            await NetworkScenarios.Until(context, () => first.Status == LiteNetConnectionStatus.Disconnected &&
                !hostPeers.Contains(firstId) && !second.KnownRemotePeers.Contains(firstId),
                "DisconnectPeer propagates removal to the host and surviving client");

            host.RefuseNewConnections = true;
            context.Require(rejected.CreateClient(Address, port, key) == Error.Ok, "client asks to join a closed host");
            await NetworkScenarios.Until(context, () => rejected.Status == LiteNetConnectionStatus.Disconnected,
                "RefuseNewConnections rejects a client despite available capacity");
            rejected.Close();
            host.RefuseNewConnections = false;
            context.Require(rejected.CreateClient(Address, port, "wrong-key") == Error.Ok, "client tries a mismatched key");
            await NetworkScenarios.Until(context, () => rejected.Status == LiteNetConnectionStatus.Disconnected,
                "the host rejects a wrong connection key");
            context.Check("the surviving client remains connected throughout rejected joins",
                second.Status == LiteNetConnectionStatus.Connected && hostPeers.SetEquals(new[] { secondId }));
        }
        finally
        {
            foreach (LiteNetTransport participant in participants)
            {
                participant.Close();
                participant.QueueFree();
            }
        }
    }

    private static void ReadManagedPacket(EgpTestContext context, LiteNetTransport transport, byte[] expected, int sender, byte channel)
    {
        byte[] payload = transport.GetNextPacket(out int actualSender, out byte actualChannel, out LiteNetTransferMode mode);
        context.Check("managed routing preserves the exact bytes, origin, channel and delivery mode",
            payload.AsSpan().SequenceEqual(expected) && actualSender == sender && actualChannel == channel &&
            mode == LiteNetTransferMode.Reliable);
    }

    private static async Task CheckJoltLn(EgpTestContext context)
    {
        using var host = new JoltLNSession(ProbeTypes);
        using var client = new JoltLNSession(ProbeTypes);
        int joins = 0, left = 0, connected = 0, disconnected = 0, hosted = 0;
        NetPeer? peer = null;
        ProbeEntity? replica = null;
        byte[] request = NetworkScenarios.Payload(8, 2048), response = NetworkScenarios.Payload(9, 4096);
        var timer = System.Diagnostics.Stopwatch.StartNew();
        bool requestReceived = false, responseReceived = false;
        host.PlayerJoined += player => { joins++; peer = player.GetLiteNetLibNetPeer().NetPeer as NetPeer; };
        host.PlayerLeft += _ => left++;
        host.Hosted += () => hosted++;
        client.Disconnected += () => disconnected++;
        client.Connected += () =>
        {
            connected++;
            client.Client!.GetEntities<ProbeEntity>().SubscribeToConstructed(entity => replica = entity, callOnExisting: true);
        };
        client.ApplicationPacketReceived += (sender, bytes) =>
        {
            responseReceived = bytes.AsSpan().SequenceEqual(response);
            client.SendApplicationPacket(request, sender);
        };
        host.ApplicationPacketReceived += (sender, bytes) =>
            requestReceived = sender == peer && bytes.AsSpan().SequenceEqual(request);
        context.Require(host.Host(0, loopbackOnly: true) == Error.Ok && host.BoundPort > 0 &&
            client.Join(Address, host.BoundPort) == Error.Ok,
            "JoltLN establishes a loopback session");
        void Poll() { host.Update(); client.Update(); }
        await NetworkScenarios.Until(context, () => joins == 1 && connected == 1 && peer != null,
            "JoltLN creates both network managers and exposes the joined peer", Poll);
        context.Check("JoltLN exposes the correct server and client roles",
            host.IsHosting && client.IsConnected && hosted == 1 && host.TickRate == 60 &&
            host.Manager == host.Server && client.Manager == client.Client && client.BoundPort == 0);
        bool rejected = false;
        try { host.SendApplicationPacket(new[] { JoltLNSession.HeaderByte }, peer!); }
        catch (ArgumentException) { rejected = true; }
        context.Check("the application API reserves the replication header", rejected);
        host.SendApplicationPacket(response, peer!);
        await NetworkScenarios.Until(context, () => requestReceived && responseReceived,
            "JoltLN routes fragmented application data both ways independent of entity packets", Poll);
        var authority = host.Server!.AddEntity<ProbeEntity>(entity => entity.Value.Value = 41);
        await NetworkScenarios.Until(context, () => replica?.Value.Value == 41,
            "JoltLN reconstructs the initial synchronized state", Poll);
        const int updates = 8;
        for (int i = 1; i <= updates; i++)
        {
            int expected = 41 + i;
            authority.Value.Value = expected;
            await NetworkScenarios.Until(context, () => replica?.Value.Value == expected,
                $"JoltLN synchronizes state update {i}", Poll);
        }
        authority.Destroy();
        await NetworkScenarios.Until(context, () => replica!.IsDestroyed, "JoltLN replicates destruction", Poll);
        int port = host.BoundPort;
        client.Close();
        await NetworkScenarios.Until(context, () => left == 1, "JoltLN reports the departed client", host.Update);
        context.Check("closing the client releases its local manager", !client.IsConnected && client.Manager == null);
        context.Require(client.Join(Address, port) == Error.Ok, "JoltLN client reconnects to the same bound host");
        await NetworkScenarios.Until(context, () => joins == 2 && connected == 2, "JoltLN rejoins with a new session", Poll);
        host.Close();
        await NetworkScenarios.Until(context, () => disconnected == 1, "JoltLN client observes host shutdown", client.Update);
        context.Check("host and client release their managers and the host clears its port",
            !host.IsHosting && host.BoundPort == 0 && host.Manager == null && !client.IsConnected && client.Manager == null);
        GD.Print($"[net-metric] joltln application_bytes={request.Length + response.Length} replicated_updates={updates} elapsed_ms={timer.ElapsedMilliseconds}");
    }

    internal static bool Throws<TException>(Action action) where TException : Exception
    {
        try { action(); }
        catch (TException) { return true; }
        return false;
    }

    private static int CallInt(Node bridge, StringName method, params Variant[] arguments)
    {
        using Variant result = bridge.Call(method, arguments);
        return result.AsInt32();
    }

    private static void CheckPacket(EgpTestContext context, Node bridge, byte[] expected, int sender, int channel)
    {
        using Variant result = bridge.Call("get_next_packet");
        using var packet = result.AsGodotDictionary();
        using Variant data = packet["data"];
        using Variant senderValue = packet["sender_id"];
        using Variant channelValue = packet["channel"];
        using Variant mode = packet["transfer_mode"];
        context.Check("native reassembly preserves all bytes, sender, channel, and reliable mode",
            data.AsByteArray().AsSpan().SequenceEqual(expected) && senderValue.AsInt32() == sender &&
            channelValue.AsInt32() == channel && mode.AsInt32() == (int)LiteNetTransferMode.Reliable);
        context.Check("native dequeue consumes exactly one logical packet", CallInt(bridge, "get_available_packet_count") == 0);
    }
}
