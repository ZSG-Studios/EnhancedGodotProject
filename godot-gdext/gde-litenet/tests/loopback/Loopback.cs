using System;
using System.Collections.Generic;
using Godot;
using GodotLiteNet;

public partial class Loopback : Node
{
    private const int Host = LiteNetTransport.TargetPeerServer;
    private const int Broadcast = LiteNetTransport.TargetPeerBroadcast;
    private const string Key = "test-loopback";
    private readonly HashSet<int> _hostPeers = new();
    private Node _host = null!, _nativeClient = null!;
    private LiteNetTransport _directClient = null!, _hostTransport = null!;
    private int _port, _phase, _checked, _failed;
    private bool _nativeSawHost, _nativeLostHost;
    private int _originalDirectId, _originalNativeId;
    private byte[] _big = null!;
    private ulong _deadline;

    public override void _Ready()
    {
        try
        {
            Setup();
        }
        catch (Exception error)
        {
            GD.PushError(error.ToString());
            Check("the Godot loopback fixture starts", false);
            Finish();
        }
    }

    private void Setup()
    {
        Check("the native GDE registers LiteNetTransportBridge with ClassDB", ClassDB.ClassExists(NativeLiteNetTransport.ClassName));
        using Variant unbound = ClassDB.Instantiate(NativeLiteNetTransport.ClassName);
        _host = (Node)unbound.AsGodotObject();
        AddChild(_host);
        Check("an unbound native bridge returns Unconfigured",
            CallInt(_host, "send", Array.Empty<byte>(), Host) == (int)Error.Unconfigured);
        _hostTransport = NativeLiteNetTransport.Bind(_host);
        _nativeClient = NativeLiteNetTransport.Create();
        _directClient = new LiteNetTransport();
        AddChild(_nativeClient);
        AddChild(_directClient);

        _host.Connect("peer_connected", Callable.From<int>(id => { _hostPeers.Add(id); }));
        _host.Connect("peer_disconnected", Callable.From<int>(id => { _hostPeers.Remove(id); }));
        _nativeClient.Connect("peer_connected", Callable.From<int>(id => { if (id == Host) _nativeSawHost = true; }));
        _nativeClient.Connect("peer_disconnected", Callable.From<int>(id => { if (id == Host) _nativeLostHost = true; }));
        bool started = CallInt(_host, "create_server", 0, 2, Key, 4, true) == (int)Error.Ok;
        _port = CallInt(_host, "get_local_port");
        Check("the native bridge binds the shared backend to an ephemeral loopback port", started && _port > 0);
        Check("the direct C# transport can join the native host", _directClient.CreateClient("127.0.0.1", _port, Key) == Error.Ok);
        Check("a native bridge client can join the same host", CallInt(_nativeClient, "create_client", "127.0.0.1", _port, Key) == (int)Error.Ok);
        Next(1);
    }

    public override void _Process(double delta)
    {
        if (_phase == 0)
        {
            return;
        }
        if (Time.GetTicksMsec() >= _deadline)
        {
            Check($"traffic phase {_phase} completes before its deadline", false);
            Finish();
            return;
        }

        switch (_phase)
        {
            case 1:
                if (_hostPeers.Count != 2 || !_nativeSawHost || _directClient.Status != LiteNetConnectionStatus.Connected)
                {
                    return;
                }
                _originalDirectId = _directClient.UniqueId;
                _originalNativeId = CallInt(_nativeClient, "get_unique_id");
                Check("both clients get distinct ids and the host uses id 1",
                    _originalDirectId > Host && _originalNativeId > Host && _originalDirectId != _originalNativeId
                    && CallInt(_host, "get_unique_id") == Host && _hostPeers.SetEquals(new[] { _originalDirectId, _originalNativeId }));
                using (Godot.Collections.Dictionary empty = ReadPacket(_host))
                {
                    Check("empty native packet queue returns an empty Dictionary", empty.Count == 0);
                }
                _big = new byte[LiteNetTransport.MaxPacketSize];
                for (int i = 0; i < _big.Length; i++)
                {
                    _big[i] = (byte)i;
                }
                Check("reliable sends accept the wire payload limit", _directClient.Send(_big, Host, 2) == Error.Ok);
                Check("payloads beyond the wire limit are rejected instead of truncated",
                    _directClient.Send(new byte[_big.Length + 1], Host) == Error.InvalidParameter);
                Check("oversized sequenced sends are rejected",
                    CallInt(_nativeClient, "send", _big, Host, 0, (int)LiteNetTransferMode.UnreliableOrdered) == (int)Error.InvalidParameter);
                Check("unchanneled unreliable traffic rejects a nonzero channel",
                    _directClient.Send(new byte[] { 5 }, Host, 2, LiteNetTransferMode.Unreliable) == Error.InvalidParameter);
                Next(2);
                break;

            case 2:
                if (CallInt(_host, "get_available_packet_count") == 0)
                {
                    return;
                }
                using (Godot.Collections.Dictionary packet = ReadPacket(_host))
                {
                    Check("native host receives reliable fragments intact with sender and channel",
                        Matches(packet, _big, _originalDirectId, 2, LiteNetTransferMode.Reliable));
                }
                Check("the native client can send sequenced traffic via host relay",
                    CallInt(_nativeClient, "send", new byte[] { 8, 4 }, _originalDirectId, 3,
                        (int)LiteNetTransferMode.UnreliableOrdered) == (int)Error.Ok);
                Next(3);
                break;

            case 3:
                if (_directClient.AvailablePacketCount == 0)
                {
                    return;
                }
                byte[] relay = _directClient.GetNextPacket(out int sender, out byte channel, out LiteNetTransferMode mode);
                Check("the relayed packet preserves the originating client and delivery channel",
                    relay.AsSpan().SequenceEqual(new byte[] { 8, 4 }) && sender == _originalNativeId &&
                    channel == 3 && mode == LiteNetTransferMode.UnreliableOrdered);
                Check("the host can address all clients except one",
                    CallInt(_host, "send", new byte[] { 2 }, -_originalDirectId, 1) == (int)Error.Ok);
                Next(4);
                break;

            case 4:
                if (CallInt(_nativeClient, "get_available_packet_count") == 0)
                {
                    return;
                }
                using (Godot.Collections.Dictionary packet = ReadPacket(_nativeClient))
                {
                    Check("only the selected native client receives the host broadcast",
                        Matches(packet, new byte[] { 2 }, Host, 1, LiteNetTransferMode.Reliable)
                        && _directClient.AvailablePacketCount == 0);
                }
                _hostTransport.EnableServerRelay = false;
                Check("a direct client can send normal host traffic with relay disabled on the host",
                    _directClient.Send(new byte[] { 3 }, Broadcast, 1) == Error.Ok &&
                    _directClient.Send(new byte[] { 4 }, Host, 1) == Error.Ok);
                Next(5);
                break;

            case 5:
                if (CallInt(_host, "get_available_packet_count") == 0)
                {
                    return;
                }
                using (Godot.Collections.Dictionary packet = ReadPacket(_host))
                {
                    Check("disabling relay drops the client broadcast and keeps direct host traffic",
                        Matches(packet, new byte[] { 4 }, _originalDirectId, 1, LiteNetTransferMode.Reliable)
                        && CallInt(_nativeClient, "get_available_packet_count") == 0);
                }
                _host.Call("close").Dispose();
                Next(6);
                break;

            case 6:
                if (!_nativeLostHost || _directClient.Status != LiteNetConnectionStatus.Disconnected)
                {
                    return;
                }
                Check("host shutdown signals clients and releases the direct client's socket", _directClient.NetManager == null &&
                    CallInt(_nativeClient, "get_status") == (int)LiteNetConnectionStatus.Disconnected);
                Check("the same bridge can host again", CallInt(_host, "create_server", 0, 2, Key, 4, true) == (int)Error.Ok);
                _port = CallInt(_host, "get_local_port");
                Check("the same C# node can reconnect after a remote disconnect", _directClient.CreateClient("127.0.0.1", _port, Key) == Error.Ok);
                Next(7);
                break;

            case 7:
                if (_directClient.Status != LiteNetConnectionStatus.Connected)
                {
                    return;
                }
                var net = _hostTransport.NetManager;
                RemoveChild(_host);
                Check("removing the native node stops the managed socket", net is { IsRunning: false });
                _host.Free();
                Finish();
                break;
        }
    }

    private void Next(int phase)
    {
        _phase = phase;
        _deadline = Time.GetTicksMsec() + 5000;
    }

    private static int CallInt(Node node, StringName method, params Variant[] args)
    {
        using Variant result = node.Call(method, args);
        return result.AsInt32();
    }

    private static Godot.Collections.Dictionary ReadPacket(Node node)
    {
        using Variant result = node.Call("get_next_packet");
        return result.AsGodotDictionary();
    }

    private static bool Matches(Godot.Collections.Dictionary packet, byte[] payload, int sender, int channel, LiteNetTransferMode mode) =>
        packet.Count == 4 && packet["data"].AsByteArray().AsSpan().SequenceEqual(payload)
        && packet["sender_id"].AsInt32() == sender && packet["channel"].AsInt32() == channel
        && packet["transfer_mode"].AsInt32() == (int)mode;

    private void Check(string label, bool passed)
    {
        _checked++;
        if (!passed)
        {
            _failed++;
        }
        GD.Print($"[{(passed ? "PASS" : "FAIL")}] {label}");
    }

    private void Finish()
    {
        _phase = 0;
        GD.Print($"LiteNet loopback: {_checked - _failed}/{_checked} passed");
        GetTree().Quit(_failed);
    }
}
