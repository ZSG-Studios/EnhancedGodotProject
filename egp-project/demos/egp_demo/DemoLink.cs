#nullable enable
using System;
using System.Buffers.Binary;
using System.Diagnostics;
using System.Globalization;
using Godot;
using GodotLiteNet;

namespace Egp.Demo;

public sealed class DemoLink : IDisposable
{
    private enum Role { Local, Listen, Dedicated, Client, Invalid }

    private const string ConnectionKey = "egp-signal-recovery-v2";
    private const byte InputPacket = 1;
    private const byte StatePacket = 2;
    private const int Host = LiteNetTransport.TargetPeerServer;
    private static readonly TimeSpan StateInterval = TimeSpan.FromMilliseconds(50);

    private readonly Role role;
    private readonly int port;
    private readonly Node? owner;
    private readonly LiteNetTransport? transport;
    private readonly string? failure;
    private readonly byte[] outgoingState = new byte[24];
    private readonly byte[] outgoingInput = new byte[10];
    private int driver;
    private bool hasState;
    private long lastStateSent;
    private bool inputSent;
    private float sentX;
    private float sentZ;
    private bool disposed;

    public DemoLink() : this(null, OS.GetCmdlineUserArgs()) { }

    public DemoLink(Node owner) : this(owner, OS.GetCmdlineUserArgs()) { }

    private DemoLink(Node? owner, string[] arguments)
    {
        this.owner = owner;
        if (owner != null)
            owner.TreeExiting += Dispose;

        (role, port, failure) = ParseRole(arguments);
        if (role is Role.Local or Role.Invalid)
            return;

        var link = new LiteNetTransport { EnableServerRelay = false };
        Error result = role == Role.Client
            ? link.CreateClient("127.0.0.1", port, ConnectionKey, channelsCount: 1)
            : link.CreateLoopbackServer(port, maxClients: 1, connectionKey: ConnectionKey, channelsCount: 1);
        if (result != Error.Ok)
        {
            failure = $"LiteNet could not {(role == Role.Client ? "join" : "host")} port {port} ({result}).";
            link.Free();
            return;
        }

        transport = link;
        link.PeerConnected += OnPeerConnected;
        link.PeerDisconnected += OnPeerDisconnected;
    }

    public bool IsAuthority => !disposed && failure == null && role is Role.Local or Role.Listen or Role.Dedicated;
    public bool IsDedicated => role == Role.Dedicated;
    public bool IsConnected => !disposed &&
        (role == Role.Client ? transport?.Status == LiteNetConnectionStatus.Connected : driver != 0);
    public int BoundPort => !disposed && role is Role.Listen or Role.Dedicated ? transport?.NetManager?.LocalPort ?? 0 : 0;

    public string Status
    {
        get
        {
            if (disposed)
                return "Session closed";
            if (failure != null)
                return failure;
            return role switch
            {
                Role.Local => "Local session",
                Role.Listen => $"Hosting on localhost:{BoundPort}" + (IsConnected ? " · Client joined" : " · Waiting for client"),
                Role.Dedicated => $"Dedicated on localhost:{BoundPort}" + (IsConnected ? " · Client joined" : " · Waiting for client"),
                Role.Client when IsConnected => $"Joined localhost:{port}",
                Role.Client when transport?.Status == LiteNetConnectionStatus.Connecting => $"Joining localhost:{port}",
                _ => $"Disconnected from localhost:{port}"
            };
        }
    }

    public event Action<float, float, int, bool, bool>? StateReceived;
    public event Action<float, float, bool>? InputReceived;
    public event Action<bool, bool, bool, bool, float, float, float>? CalibrationReceived;

    /// <summary>Call on the main thread before processing input and advancing the simulation.</summary>
    public void Poll()
    {
        if (disposed || transport == null)
            return;

        transport.Poll();
        for (int i = 0; !disposed && i < 64 && transport.AvailablePacketCount != 0; i++)
        {
            byte[] packet = transport.GetNextPacket(out int peer, out byte channel, out LiteNetTransferMode mode);
            if (channel == 0)
                Receive(packet, peer, mode);
        }

        if (!disposed && IsAuthority && driver != 0 && hasState &&
            (lastStateSent == 0 || Stopwatch.GetElapsedTime(lastStateSent) >= StateInterval))
        {
            if (transport.Send(outgoingState, driver, mode: LiteNetTransferMode.UnreliableOrdered) == Error.Ok)
                lastStateSent = Stopwatch.GetTimestamp();
        }
    }

    /// <summary>Stores the latest authoritative snapshot for the current and any late-joining driver.</summary>
    public void Publish(float x, float z, int recovered, bool calibrated, bool complete)
    {
        if (!IsAuthority || transport == null || !float.IsFinite(x) || !float.IsFinite(z) || recovered is < 0 or > 3)
            return;

        outgoingState[0] = StatePacket;
        WriteAxes(outgoingState, x, z);
        outgoingState[9] = (byte)recovered;
        outgoingState[10] = (byte)((calibrated ? 1 : 0) | (complete ? 2 : 0));
        hasState = true;
    }

    /// <summary>Includes the authority's rig and timing indication in the next gameplay snapshot.</summary>
    public void PublishCalibration(bool open, bool ready, bool inFlight, bool missed, float gateY, float puckX, float puckY)
    {
        if (!IsAuthority || transport == null || !float.IsFinite(gateY) || !float.IsFinite(puckX) || !float.IsFinite(puckY))
            return;

        outgoingState[11] = (byte)((open ? 1 : 0) | (ready ? 2 : 0) | (inFlight ? 4 : 0) | (missed ? 8 : 0));
        BinaryPrimitives.WriteSingleLittleEndian(outgoingState.AsSpan(12), gateY);
        BinaryPrimitives.WriteSingleLittleEndian(outgoingState.AsSpan(16), puckX);
        BinaryPrimitives.WriteSingleLittleEndian(outgoingState.AsSpan(20), puckY);
    }

    /// <summary>Sends changed controls and every pulse edge reliably, including the return to neutral.</summary>
    public void SendInput(float x, float z, bool pulse)
    {
        if (disposed || role != Role.Client || !IsConnected || transport == null || !float.IsFinite(x) || !float.IsFinite(z))
            return;

        x = Math.Clamp(x, -1f, 1f);
        z = Math.Clamp(z, -1f, 1f);
        if (!pulse && inputSent && x == sentX && z == sentZ)
            return;

        outgoingInput[0] = InputPacket;
        WriteAxes(outgoingInput, x, z);
        outgoingInput[9] = pulse ? (byte)1 : (byte)0;
        if (transport.Send(outgoingInput, Host) == Error.Ok)
            (inputSent, sentX, sentZ) = (true, x, z);
    }

    private void Receive(byte[] packet, int peer, LiteNetTransferMode mode)
    {
        if (IsAuthority && peer == driver && mode == LiteNetTransferMode.Reliable &&
            packet.Length == outgoingInput.Length && packet[0] == InputPacket && packet[9] <= 1 &&
            ReadAxes(packet, out float inputX, out float inputZ) && Math.Abs(inputX) <= 1f && Math.Abs(inputZ) <= 1f)
        {
            InputReceived?.Invoke(inputX, inputZ, packet[9] == 1);
        }
        else if (role == Role.Client && peer == Host && mode == LiteNetTransferMode.UnreliableOrdered &&
            packet.Length == outgoingState.Length && packet[0] == StatePacket && packet[9] <= 3 && packet[10] <= 3 &&
            packet[11] <= 15 && ReadAxes(packet, out float stateX, out float stateZ))
        {
            float gateY = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(12));
            float puckX = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(16));
            float puckY = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(20));
            if (!float.IsFinite(gateY) || !float.IsFinite(puckX) || !float.IsFinite(puckY))
                return;

            StateReceived?.Invoke(stateX, stateZ, packet[9], (packet[10] & 1) != 0, (packet[10] & 2) != 0);
            if (!disposed)
                CalibrationReceived?.Invoke((packet[11] & 1) != 0, (packet[11] & 2) != 0, (packet[11] & 4) != 0,
                    (packet[11] & 8) != 0, gateY, puckX, puckY);
        }
    }

    private void OnPeerConnected(int peer)
    {
        if (IsAuthority)
        {
            driver = peer;
            lastStateSent = 0;
        }
        else
        {
            inputSent = false;
        }
    }

    private void OnPeerDisconnected(int peer)
    {
        if (IsAuthority && peer == driver)
        {
            driver = 0;
            InputReceived?.Invoke(0, 0, false);
        }
        else
        {
            inputSent = false;
        }
    }

    public void Dispose()
    {
        if (disposed)
            return;
        disposed = true;
        driver = 0;
        if (owner != null)
            owner.TreeExiting -= Dispose;
        if (transport == null)
            return;

        transport.PeerConnected -= OnPeerConnected;
        transport.PeerDisconnected -= OnPeerDisconnected;
        transport.Close();
        transport.Free();
    }

    private static void WriteAxes(byte[] packet, float x, float z)
    {
        BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(1), x);
        BinaryPrimitives.WriteSingleLittleEndian(packet.AsSpan(5), z);
    }

    private static bool ReadAxes(byte[] packet, out float x, out float z)
    {
        x = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(1));
        z = BinaryPrimitives.ReadSingleLittleEndian(packet.AsSpan(5));
        return float.IsFinite(x) && float.IsFinite(z);
    }

    private static (Role Role, int Port, string? Error) ParseRole(string[] arguments)
    {
        Role selected = Role.Local;
        int port = 0;
        foreach (string argument in arguments)
        {
            int separator = argument.IndexOf('=');
            string option = separator >= 0 ? argument[..separator] : argument;
            Role candidate = option switch
            {
                "--demo-host" => Role.Listen,
                "--demo-dedicated" => Role.Dedicated,
                "--demo-join" => Role.Client,
                _ => Role.Local
            };
            if (candidate == Role.Local)
                continue;
            if (selected != Role.Local)
                return (Role.Invalid, 0, "Choose one demo network role.");
            if (separator < 0 || !int.TryParse(argument.AsSpan(separator + 1), NumberStyles.None, CultureInfo.InvariantCulture, out port) ||
                port < (candidate == Role.Client ? 1 : 0) || port > ushort.MaxValue)
                return (Role.Invalid, 0, $"{option} requires a valid UDP port.");
            selected = candidate;
        }
        return (selected, port, null);
    }
}
