#nullable enable

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using Godot;
using GodotLiteNet;

namespace Gde.Tests;

internal static class EgpTestReplication
{
    private enum Message : byte
    {
        Hello = 1,
        Result,
        Accepted,
        Complete,
    }

    private static readonly TimeSpan TransportTimeout = TimeSpan.FromSeconds(25);

    public static async Task Run(Node owner, EgpTestContext context, Func<EgpTestContext, Task<string>> scenario)
    {
        await context.NextFrame();
        if (context.Role == EgpTestRole.Local)
        {
            await ExecuteFixture(context, scenario);
            return;
        }

        var transport = new LiteNetTransport();
        owner.AddChild(transport);
        string key = $"EGP-Test-{context.RunId}-{context.CaseId}";
        try
        {
            if (context.IsServer)
            {
                string result = await ExecuteFixture(context, scenario);
                await Serve(owner, context, transport, key, result);
            }
            else
            {
                await CheckAsClient(context, transport, key, context.Port,
                    () => ExecuteFixture(context, scenario), "external client");
            }
        }
        finally
        {
            transport.Close();
            transport.QueueFree();
        }
    }

    private static async Task<string> ExecuteFixture(EgpTestContext context, Func<EgpTestContext, Task<string>> scenario)
    {
        int checksBeforeFixture = context.Passed;
        string result = await scenario(context);
        if (context.Failed > 0)
            throw new EgpTestAssertionException("The fixture reported failed assertions.");

        context.Require(context.Passed > checksBeforeFixture, "fixture recorded its own assertions");
        context.Require(!string.IsNullOrWhiteSpace(result), "fixture produced a semantic result");
        byte[] resultBytes = Encoding.UTF8.GetBytes(result);
        context.Require(resultBytes.Length < LiteNetTransport.MaxPacketSize, "fixture result fits a reliable packet");
        context.Fingerprint = Convert.ToHexString(SHA256.HashData(resultBytes));
        return result;
    }

    private static async Task Serve(Node owner, EgpTestContext context, LiteNetTransport host, string key, string result)
    {
        context.Require(host.CreateLoopbackServer(0, context.PeerCount, key) == Error.Ok, "host bound an ephemeral loopback UDP socket");
        int port = host.NetManager!.LocalPort;
        context.SignalReady(port);
        LiteNetTransport? localClient = null;
        Task? localCheck = null;
        try
        {
            if (context.Role == EgpTestRole.ListenServer)
            {
                localClient = new LiteNetTransport();
                owner.AddChild(localClient);
                localCheck = CheckAsClient(context, localClient, key, port, () => Task.FromResult(result), "listen-local client");
            }

            var connected = new HashSet<int>();
            while (connected.Count < context.PeerCount)
            {
                var packet = await Receive(context, host, "client hello", localCheck);
                context.Require(packet.Type == Message.Hello && packet.Data.Length == 0 &&
                    packet.Sender > LiteNetTransport.TargetPeerServer && connected.Add(packet.Sender),
                    "host received a hello from a distinct client");
            }
            if (localClient is not null)
                context.Check("listen host received both the in-process and external client",
                    connected.Count == 2 && connected.Contains(localClient.UniqueId));
            else
                context.Check("dedicated host received only the external client", connected.Count == 1);

            foreach (int client in connected)
                context.Require(Send(host, Message.Result, client, result) == Error.Ok, $"host delivered fixture result to peer {client}");

            var accepted = new HashSet<int>();
            while (accepted.Count < connected.Count)
            {
                var packet = await Receive(context, host, "result acknowledgement", localCheck, context.RemainingTime);
                context.Require(packet.Type == Message.Accepted && packet.Data == result &&
                    connected.Contains(packet.Sender) && accepted.Add(packet.Sender),
                    "host received matching acknowledgement from a distinct client");
            }

            foreach (int client in connected)
                context.Require(Send(host, Message.Complete, client) == Error.Ok, $"host confirmed peer {client}'s acknowledgement");

            await Until(context, () => host.NetManager!.ConnectedPeersCount == 0, "all test clients disconnected", localCheck);
            if (localCheck is not null)
                await localCheck;
            context.Check("host released all client sessions after completion", host.NetManager!.ConnectedPeersCount == 0);
        }
        finally
        {
            localClient?.Close();
            localClient?.QueueFree();
        }
    }

    private static async Task CheckAsClient(EgpTestContext context, LiteNetTransport client, string key, int port,
        Func<Task<string>> runFixture, string label)
    {
        try
        {
            context.Require(client.CreateClient("127.0.0.1", port, key) == Error.Ok, $"{label} started joining loopback");
            await Until(context, () => client.Status == LiteNetConnectionStatus.Connected, $"{label} connected");
            context.Require(client.UniqueId > LiteNetTransport.TargetPeerServer, $"{label} was assigned a client peer ID");
            context.Require(Send(client, Message.Hello, LiteNetTransport.TargetPeerServer) == Error.Ok, $"{label} sent its hello");

            string expected = await runFixture();
            var packet = await Receive(context, client, $"{label} fixture result");
            context.Require(packet.Sender == LiteNetTransport.TargetPeerServer && packet.Type == Message.Result && packet.Data == expected,
                $"{label} verified the host's fixture result against its expected result");
            context.Require(Send(client, Message.Accepted, LiteNetTransport.TargetPeerServer, expected) == Error.Ok,
                $"{label} acknowledged the exact verified result");
            packet = await Receive(context, client, $"{label} completion");
            context.Require(packet.Sender == LiteNetTransport.TargetPeerServer && packet.Type == Message.Complete && packet.Data.Length == 0,
                $"{label} received the host's completion");
        }
        finally
        {
            client.Close();
        }
    }

    private static Error Send(LiteNetTransport transport, Message type, int target, string value = "")
    {
        var payload = new byte[1 + Encoding.UTF8.GetByteCount(value)];
        payload[0] = (byte)type;
        Encoding.UTF8.GetBytes(value, payload.AsSpan(1));
        return transport.Send(payload, target);
    }

    private static async Task<(Message Type, int Sender, string Data)> Receive(EgpTestContext context,
        LiteNetTransport transport, string label, Task? localCheck = null, TimeSpan? timeout = null)
    {
        await Until(context, () => transport.AvailablePacketCount > 0, $"received {label}", localCheck, timeout);
        byte[] payload = transport.GetNextPacket(out int sender, out byte channel, out var delivery);
        context.Require(payload.Length > 0 && channel == 0 && delivery == LiteNetTransferMode.Reliable,
            $"{label} used the reliable test channel");
        return ((Message)payload[0], sender, Encoding.UTF8.GetString(payload.AsSpan(1)));
    }

    private static async Task Until(EgpTestContext context, Func<bool> condition, string label, Task? localCheck = null,
        TimeSpan? timeout = null)
    {
        var timer = Stopwatch.StartNew();
        while (!condition() && timer.Elapsed < (timeout ?? TransportTimeout) && context.RemainingTime > TimeSpan.Zero)
        {
            if (localCheck is { IsFaulted: true })
                await localCheck;
            await context.NextFrame();
        }
        context.Require(condition(), label);
    }
}
