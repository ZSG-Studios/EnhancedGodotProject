#nullable enable
using System;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Threading.Tasks;
using Friflo.Engine.ECS;
using Gde.BoxLN;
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

    private sealed class ProbeEntity(EntityParams parameters) : EntityLogic(parameters);

    private static EntityTypesMap ProbeTypes() => new EntityTypesMap<ProbeEntityId>()
        .Register(ProbeEntityId.Probe, parameters => new ProbeEntity(parameters));

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "network-contracts", Run);

    private async Task<string> Run(EgpTestContext context)
    {
        string digest = CheckEcs(context);
        await CheckNativeBridge(context);
        await CheckBoxLn(context);
        return "ecs:" + digest + ";native:max-packet;boxln:application-round-trip";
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
        int deserialized = System.Buffers.Binary.BinaryPrimitives.ReadInt32LittleEndian(payload);
        Entity other = independent.CreateEntity(new NetworkProbeState { Value = deserialized });
        context.Check("a recreated serialized value maps to an independent store",
            other.Store == independent && other != entities[0] &&
            other.GetComponent<NetworkProbeState>().Value == entities[0].GetComponent<NetworkProbeState>().Value);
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
        int connected = 0, disconnected = 0;
        host.Connect("peer_connected", Callable.From<int>(peer => connected++));
        host.Connect("peer_disconnected", Callable.From<int>(peer => disconnected++));
        try
        {
            using Variant hostBound = host.Call("is_bound");
            using Variant clientBound = client.Call("is_bound");
            context.Check("both native nodes expose a bound managed backend", hostBound.AsBool() && clientBound.AsBool());
            context.Require(CallInt(host, "create_server", 0, 2, "egp-native-contract", 4, true) == (int)Error.Ok,
                "native loopback server binds an ephemeral port");
            int port = CallInt(host, "get_local_port");
            context.Require(port > 0 && CallInt(client, "create_client", Address, port, "egp-native-contract", 4) == (int)Error.Ok,
                "native client connects to the ephemeral port");
            await NetworkScenarios.Until(context, () => connected == 1 &&
                CallInt(client, "get_status") == (int)LiteNetConnectionStatus.Connected, "native peer connected signal and status");
            int clientId = CallInt(client, "get_unique_id");
            context.Check("native client identity is distinct from the server", clientId > HostPeer);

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
        }
        finally
        {
            using Variant clientClosed = client.Call("close");
            using Variant hostClosed = host.Call("close");
            client.QueueFree();
            host.QueueFree();
        }
    }

    private static async Task CheckBoxLn(EgpTestContext context)
    {
        int port;
        using (var probe = new UdpClient(new IPEndPoint(IPAddress.Loopback, 0)))
            port = ((IPEndPoint)probe.Client.LocalEndPoint!).Port;
        using var host = new BoxLNSession(ProbeTypes);
        using var client = new BoxLNSession(ProbeTypes);
        int joins = 0, left = 0, connected = 0;
        NetPeer? peer = null;
        byte[] request = NetworkScenarios.Payload(8, 2048), response = NetworkScenarios.Payload(9, 4096);
        var timer = System.Diagnostics.Stopwatch.StartNew();
        bool requestReceived = false, responseReceived = false;
        host.PlayerJoined += player => { joins++; peer = player.GetLiteNetLibNetPeer().NetPeer as NetPeer; };
        host.PlayerLeft += _ => left++;
        client.Connected += () => connected++;
        client.ApplicationPacketReceived += (sender, bytes) =>
        {
            responseReceived = bytes.AsSpan().SequenceEqual(response);
            client.SendApplicationPacket(request, sender);
        };
        host.ApplicationPacketReceived += (sender, bytes) =>
            requestReceived = sender == peer && bytes.AsSpan().SequenceEqual(request);
        context.Require(host.Host(port, loopbackOnly: true) == Error.Ok && client.Join(Address, port) == Error.Ok,
            "BoxLN establishes a loopback session");
        void Poll() { host.Update(); client.Update(); }
        await NetworkScenarios.Until(context, () => joins == 1 && connected == 1 && peer != null,
            "BoxLN creates both network managers and exposes the joined peer", Poll);
        context.Check("BoxLN exposes the correct server and client roles", host.IsHosting && client.IsConnected);
        bool rejected = false;
        try { host.SendApplicationPacket(new[] { BoxLNSession.HeaderByte }, peer!); }
        catch (ArgumentException) { rejected = true; }
        context.Check("the application API reserves the replication header", rejected);
        host.SendApplicationPacket(response, peer!);
        await NetworkScenarios.Until(context, () => requestReceived && responseReceived,
            "BoxLN routes fragmented application data both ways independent of entity packets", Poll);
        client.Close();
        await NetworkScenarios.Until(context, () => left == 1, "BoxLN reports the departed client", host.Update);
        context.Check("closing the client releases its local manager", !client.IsConnected && client.Manager == null);
        GD.Print($"[net-metric] boxln application_bytes={request.Length + response.Length} elapsed_ms={timer.ElapsedMilliseconds}");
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
