#nullable enable
using System;
using System.Diagnostics;
using Godot;
using GodotLiteNet;

public partial class TestLiteNet : Node
{
    private const byte Channel = 2;
    private static readonly byte[] Request = { 0, 5, 128, 255 };
    private static readonly byte[] Reply = { 255, 128, 5, 0 };
    private readonly Stopwatch _timeout = new();
    private Node? _host;
    private Node? _client;
    private int _checks;
    private int _failures;
    private bool _sent;
    private bool _replied;

    public override void _Ready()
    {
        if (!Check("the installed extension registered LiteNetTransportBridge",
            ClassDB.ClassExists(NativeLiteNetTransport.ClassName) &&
            ClassDB.CanInstantiate(NativeLiteNetTransport.ClassName)))
        {
            Finish();
            return;
        }

        _host = NativeLiteNetTransport.Create();
        _client = NativeLiteNetTransport.Create();
        _host.Name = "Host";
        _client.Name = "Client";
        AddChild(_host);
        AddChild(_client);
        using Variant hostBound = _host.Call("is_bound");
        using Variant clientBound = _client.Call("is_bound");
        if (!Check("both native bridges bind the installed managed backend", hostBound.AsBool() && clientBound.AsBool()) ||
            !Check("the native host API binds a loopback UDP port",
                CallInt(_host, "create_server", 0, 2, "readiness", 4, true) == (int)Error.Ok) ||
            !Check("the native client API starts the loopback connection",
                CallInt(_client, "create_client", "127.0.0.1", CallInt(_host, "get_local_port"), "readiness") == (int)Error.Ok))
        {
            Finish();
            return;
        }
        _timeout.Start();
    }

    public override void _Process(double delta)
    {
        if (_timeout.Elapsed > TimeSpan.FromSeconds(10))
        {
            Check("the loopback exchange completes before the deadline", false);
            Finish();
            return;
        }
        Node client = _client!;
        Node host = _host!;
        if (!_sent && CallInt(client, "get_status") == (int)LiteNetConnectionStatus.Connected)
        {
            _sent = true;
            Check("the assigned client ID differs from the host ID",
                CallInt(client, "get_unique_id") > LiteNetTransport.TargetPeerServer);
            Check("the client sends reliable data through the native bridge",
                CallInt(client, "send", Request, LiteNetTransport.TargetPeerServer, (int)Channel) == (int)Error.Ok);
        }
        if (!_replied && CallInt(host, "get_available_packet_count") > 0)
        {
            _replied = true;
            var (received, sender, channel, mode) = ReadPacket(host);
            Check("the host receives the exact bytes, sender, channel, and delivery mode",
                received.AsSpan().SequenceEqual(Request) && sender == CallInt(client, "get_unique_id") &&
                channel == Channel && mode == LiteNetTransferMode.Reliable);
            Check("the host replies directly through the native bridge",
                CallInt(host, "send", Reply, sender, (int)Channel) == (int)Error.Ok);
        }
        if (_replied && CallInt(client, "get_available_packet_count") > 0)
        {
            var (received, sender, channel, mode) = ReadPacket(client);
            Check("the client receives the exact reply and the host's metadata",
                received.AsSpan().SequenceEqual(Reply) && sender == LiteNetTransport.TargetPeerServer &&
                channel == Channel && mode == LiteNetTransferMode.Reliable);
            Finish();
        }
    }

    private static int CallInt(Node bridge, StringName method, params Variant[] args)
    {
        using Variant result = bridge.Call(method, args);
        return result.AsInt32();
    }

    private static (byte[], int, int, LiteNetTransferMode) ReadPacket(Node bridge)
    {
        using Variant result = bridge.Call("get_next_packet");
        using var packet = result.AsGodotDictionary();
        using Variant data = packet["data"];
        using Variant sender = packet["sender_id"];
        using Variant channel = packet["channel"];
        using Variant mode = packet["transfer_mode"];
        return (data.AsByteArray(), sender.AsInt32(), channel.AsInt32(), (LiteNetTransferMode)mode.AsInt32());
    }

    private bool Check(string description, bool passed)
    {
        _checks++;
        if (!passed)
        {
            _failures++;
        }
        GD.Print((passed ? "PASS " : "FAIL ") + description);
        return passed;
    }

    private void Finish()
    {
        SetProcess(false);
        using Variant clientClosed = _client?.Call("close") ?? default;
        using Variant hostClosed = _host?.Call("close") ?? default;
        GD.Print($"[litenet] {_checks - _failures}/{_checks} passed");
        GetTree().Quit(_failures == 0 ? 0 : 1);
    }
}
