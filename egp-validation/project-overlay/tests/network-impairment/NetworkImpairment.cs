#nullable enable
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading.Tasks;
using Gde.Tests;
using Godot;
using GodotLiteNet;

public partial class NetworkImpairment : Node
{
    private const int Host = LiteNetTransport.TargetPeerServer;
    private const string Loopback = "127.0.0.1";
    private const string Key = "egp-impairment-fixture";
    private static readonly byte[] Held = Marker("held");
    private static readonly byte[] Dropped = Marker("dropped");
    private static readonly byte[] Later = Marker("later");
    private static readonly byte[] Retried = Marker("retried");
    private static readonly byte[] OldSequence = Marker("sequence-old");
    private static readonly byte[] NewSequence = Marker("sequence-new");

    public override void _Ready() => EgpTestHarness.RunReplicated(this, "network-impairment", Run);

    private async Task<string> Run(EgpTestContext context)
    {
        var server = new LiteNetTransport();
        var sender = new LiteNetTransport();
        var receiver = new LiteNetTransport();
        var peers = new HashSet<int>();
        var departures = new List<int>();
        server.PeerConnected += id => peers.Add(id);
        server.PeerDisconnected += id => { peers.Remove(id); departures.Add(id); };
        foreach (var transport in new[] { server, sender, receiver })
            AddChild(transport);

        int serverPort = 0, proxyPort = 0, senderPort = 0, receiverPort = 0;
        try
        {
            context.Require(server.CreateLoopbackServer(0, 2, Key) == Error.Ok, "binds a loopback host");
            serverPort = server.NetManager!.LocalPort;
            using var proxy = new LoopbackLink(serverPort);
            proxyPort = proxy.Port;
            context.Require(sender.CreateClient(Loopback, proxyPort, Key) == Error.Ok &&
                receiver.CreateClient(Loopback, serverPort, Key) == Error.Ok, "starts a proxied sender and direct receiver");
            senderPort = sender.NetManager!.LocalPort;
            receiverPort = receiver.NetManager!.LocalPort;
            sender.NetManager.DisconnectTimeout = 1800;
            await Wait(context, proxy, () => sender.Status == LiteNetConnectionStatus.Connected &&
                receiver.Status == LiteNetConnectionStatus.Connected && peers.Count == 2 &&
                receiver.KnownRemotePeers.Contains(sender.UniqueId), "both clients have assigned IDs");

            int senderId = sender.UniqueId, receiverId = receiver.UniqueId;
            byte[] healthy = Marker("healthy");
            Send(context, sender, healthy, receiverId, LiteNetTransferMode.Unreliable);
            await Wait(context, proxy, () => receiver.AvailablePacketCount > 0, "healthy unreliable relay delivers");
            Read(context, receiver, healthy, senderId, LiteNetTransferMode.Unreliable);
            context.Check("unreliable sends reject a nonzero channel",
                sender.Send(healthy, receiverId, 1, LiteNetTransferMode.Unreliable) == Error.InvalidParameter);

            proxy.Impair = true;
            Send(context, sender, Held, receiverId, LiteNetTransferMode.Unreliable);
            await Wait(context, proxy, () => proxy.IsHolding, "proxy captures the first unreliable datagram");
            Send(context, sender, Dropped, receiverId, LiteNetTransferMode.Unreliable);
            await Wait(context, proxy, () => proxy.Drops == 1, "proxy drops one marked unreliable datagram");
            Send(context, sender, Later, receiverId, LiteNetTransferMode.Unreliable);
            await Wait(context, proxy, () => receiver.AvailablePacketCount > 0, "later unreliable relay overtakes the held one");
            Read(context, receiver, Later, senderId, LiteNetTransferMode.Unreliable);
            context.Check("first datagram stays queued until the receiver sees the later one", proxy.IsHolding);
            await Wait(context, proxy, () => proxy.HoldMilliseconds >= 150, "held datagram accumulates at least 150 ms delay");
            proxy.Release();
            await Wait(context, proxy, () => receiver.AvailablePacketCount > 0, "held unreliable relay arrives after release");
            Read(context, receiver, Held, senderId, LiteNetTransferMode.Unreliable);

            Send(context, sender, Retried, receiverId, LiteNetTransferMode.Reliable);
            await Wait(context, proxy, () => receiver.AvailablePacketCount > 0, "reliable relay retries after a deterministic drop");
            Read(context, receiver, Retried, senderId, LiteNetTransferMode.Reliable);
            context.Check("proxy observed the initial reliable loss and retransmission",
                proxy.ReliableAttempts >= 2 && proxy.Drops == 2);
            context.Check("unreliable loss produced no retry or delivery and traffic stayed targeted",
                proxy.UnreliableAttempts == 1 && receiver.AvailablePacketCount == 0 &&
                sender.AvailablePacketCount == 0 && server.AvailablePacketCount == 0);
            Trace(context, $"impairment held_ms={proxy.ReleasedAfterMilliseconds} drops={proxy.Drops} reliable_attempts={proxy.ReliableAttempts} unreliable_attempts={proxy.UnreliableAttempts}");

            proxy.HoldMarker = OldSequence;
            Send(context, sender, OldSequence, Host, LiteNetTransferMode.UnreliableOrdered);
            await Wait(context, proxy, () => proxy.IsHolding, "proxy captures the older sequenced datagram");
            Send(context, sender, NewSequence, Host, LiteNetTransferMode.UnreliableOrdered);
            await Wait(context, proxy, () => server.AvailablePacketCount > 0, "newer sequenced datagram arrives first");
            Read(context, server, NewSequence, senderId, LiteNetTransferMode.UnreliableOrdered);
            proxy.Release();
            byte[] fence = Marker("sequence-fence");
            Send(context, sender, fence, Host, LiteNetTransferMode.UnreliableOrdered);
            await Wait(context, proxy, () => server.AvailablePacketCount > 0, "sequenced fence arrives after the stale datagram is forwarded");
            Read(context, server, fence, senderId, LiteNetTransferMode.UnreliableOrdered);
            context.Check("the sequenced channel rejects the stale datagram", server.AvailablePacketCount == 0);
            Trace(context, "sequenced_stale_discarded=true");

            server.DisconnectPeer(senderId, force: true);
            await Wait(context, proxy, () => !peers.Contains(senderId) && !receiver.KnownRemotePeers.Contains(senderId),
                "force disconnect removes the target on the server and surviving client");
            context.Check("host removes the target once and rejects stale target sends",
                departures.Count == 1 && departures[0] == senderId && peers.SetEquals(new[] { receiverId }) &&
                server.Send(healthy, senderId, 0, LiteNetTransferMode.Unreliable) == Error.DoesNotExist);
            await Wait(context, proxy, () => sender.Status == LiteNetConnectionStatus.Disconnected,
                "force-disconnected client detects the lost host");
            context.Check("disconnected client clears peer state and rejects sends",
                !sender.KnownRemotePeers.Any() &&
                sender.Send(healthy, Host, 0, LiteNetTransferMode.Unreliable) == Error.Unconfigured);

            Send(context, server, healthy, receiverId, LiteNetTransferMode.Unreliable);
            await Wait(context, proxy, () => receiver.AvailablePacketCount > 0, "surviving peer still gets targeted unreliable traffic");
            Read(context, receiver, healthy, Host, LiteNetTransferMode.Unreliable);
            Trace(context, $"cleanup forced_departures={departures.Count} surviving_peers={peers.Count}");
        }
        finally
        {
            foreach (var transport in new[] { receiver, sender, server })
            {
                transport.Close();
                transport.QueueFree();
            }
        }

        using var serverRebind = new UdpClient(new IPEndPoint(IPAddress.Loopback, serverPort));
        using var proxyRebind = new UdpClient(new IPEndPoint(IPAddress.Loopback, proxyPort));
        using var senderRebind = new UdpClient(new IPEndPoint(IPAddress.Loopback, senderPort));
        using var receiverRebind = new UdpClient(new IPEndPoint(IPAddress.Loopback, receiverPort));
        context.Check("all four UDP ports are reusable after cleanup",
            serverPort != 0 && proxyPort != 0 && senderPort != 0 && receiverPort != 0);
        Trace(context, "rebound=host,proxy,sender,receiver");
        return "healthy;unreliable-reordered-with-loss;reliable-retried;sequenced-stale-dropped;forced-peer-cleanup";
    }

    private static byte[] Marker(string label) => Encoding.ASCII.GetBytes("EGP/network-impairment/v1/" + label);

    private static void Send(EgpTestContext context, LiteNetTransport sender, byte[] packet, int target, LiteNetTransferMode mode)
        => context.Require(sender.Send(packet, target, 0, mode) == Error.Ok, $"sends {Encoding.ASCII.GetString(packet)}");

    private static void Read(EgpTestContext context, LiteNetTransport receiver, byte[] expected, int sender, LiteNetTransferMode mode)
    {
        byte[] payload = receiver.GetNextPacket(out int actualSender, out byte channel, out LiteNetTransferMode actualMode);
        context.Require(payload.AsSpan().SequenceEqual(expected) && sender == actualSender && channel == 0 && actualMode == mode,
            $"receives {Encoding.ASCII.GetString(expected)} with correct sender, channel and mode");
    }

    private static async Task Wait(EgpTestContext context, LoopbackLink proxy, Func<bool> condition, string description)
    {
        var watch = Stopwatch.StartNew();
        while (!condition() && watch.ElapsedMilliseconds < 5000)
        {
            proxy.Pump();
            await context.NextFrame();
        }
        Trace(context, $"phase={description} elapsed_ms={watch.ElapsedMilliseconds}");
        context.Require(condition(), description);
    }

    private static void Trace(EgpTestContext context, string body) =>
        GD.Print($"[impairment] role={context.Role} seed={context.Seed} {body}");

    // The relay only sees synthetic UDP traffic. The payload markers select the few
    // datagrams to impair while handshake, acknowledgements and pings pass through.
    private sealed class LoopbackLink(int hostPort) : IDisposable
    {
        private readonly UdpClient socket = new(new IPEndPoint(IPAddress.Loopback, 0));
        private readonly IPEndPoint host = new(IPAddress.Loopback, hostPort);
        private IPEndPoint? client;
        private byte[]? held;
        private readonly Stopwatch heldTime = new();
        public int Port => ((IPEndPoint)socket.Client.LocalEndPoint!).Port;
        public int Drops { get; private set; }
        public int ReliableAttempts { get; private set; }
        public int UnreliableAttempts { get; private set; }
        public bool IsHolding => held != null;
        public long HoldMilliseconds => heldTime.ElapsedMilliseconds;
        public long ReleasedAfterMilliseconds { get; private set; }
        public bool Impair { get; set; }
        public byte[] HoldMarker { get; set; } = Held;

        public void Pump()
        {
            for (int i = 0; i < 64 && socket.Available > 0; i++)
            {
                IPEndPoint from = new(IPAddress.Loopback, 0);
                byte[] datagram = socket.Receive(ref from);
                if (from.Equals(host))
                {
                    if (client != null)
                        socket.Send(datagram, datagram.Length, client);
                    continue;
                }
                client ??= from;
                if (!from.Equals(client) || (Impair && Intercept(datagram)))
                    continue;
                socket.Send(datagram, datagram.Length, host);
            }
        }

        private bool Intercept(byte[] datagram)
        {
            if (datagram.AsSpan().IndexOf(HoldMarker) >= 0)
            {
                held = datagram;
                heldTime.Restart();
                return true;
            }
            if (datagram.AsSpan().IndexOf(Dropped) >= 0)
            {
                UnreliableAttempts++;
                Drops++;
                return true;
            }
            if (datagram.AsSpan().IndexOf(Retried) >= 0 && ++ReliableAttempts == 1)
            {
                Drops++;
                return true;
            }
            return false;
        }

        public void Release()
        {
            byte[] datagram = held ?? throw new InvalidOperationException("No held datagram");
            held = null;
            ReleasedAfterMilliseconds = heldTime.ElapsedMilliseconds;
            socket.Send(datagram, datagram.Length, host);
        }

        public void Dispose() => socket.Dispose();
    }
}


