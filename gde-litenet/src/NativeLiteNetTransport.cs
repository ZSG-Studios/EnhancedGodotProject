using System;
using Godot;
using Godot.Collections;
using GodotArray = Godot.Collections.Array;

namespace GodotLiteNet;

/// <summary>Connects the native ClassDB bridge to the same managed transport used directly from C#.</summary>
public static class NativeLiteNetTransport
{
    /// <summary>The ClassDB name of the native bridge node that the gde_litenet GDExtension registers.</summary>
    public const string ClassName = "LiteNetTransportBridge";

    /// <summary>Creates a bound native node. Add the returned node to the scene tree to poll it.</summary>
    public static Node Create()
    {
        using Variant instance = ClassDB.Instantiate(ClassName);
        if (instance.AsGodotObject() is not Node bridge)
        {
            throw new InvalidOperationException("Load the gde_litenet GDExtension before creating a transport bridge.");
        }

        try
        {
            Bind(bridge);
            return bridge;
        }
        catch
        {
            bridge.Free();
            throw;
        }
    }

    /// <summary>Binds a native bridge already authored in a scene and returns its managed backend.</summary>
    public static LiteNetTransport Bind(Node bridge)
    {
        ArgumentNullException.ThrowIfNull(bridge);
        if (!bridge.IsClass(ClassName))
        {
            throw new ArgumentException("Expected a LiteNetTransportBridge node.", nameof(bridge));
        }

        var backend = new LiteNetTransport();
        using Variant bound = bridge.Call("bind_transport",
            Callable.From<StringName, GodotArray, Variant>((operation, args) => Dispatch(backend, operation, args)));
        if (bound.AsInt32() != (int)Error.Ok)
        {
            backend.Free();
            throw new InvalidOperationException($"Could not bind LiteNetTransportBridge ({(Error)bound.AsInt32()}).");
        }

        backend.PeerConnected += peerId => bridge.EmitSignal("peer_connected", peerId);
        backend.PeerDisconnected += peerId => bridge.EmitSignal("peer_disconnected", peerId);
        bridge.AddChild(backend);
        return backend;
    }

    private static Variant Dispatch(LiteNetTransport backend, StringName operation, GodotArray args)
    {
        switch (operation.ToString())
        {
            case "create_server":
                int serverChannels = args[3].AsInt32();
                if (serverChannels is < 1 or > 64)
                {
                    return (int)Error.InvalidParameter;
                }
                return (int)(args[4].AsBool()
                    ? backend.CreateLoopbackServer(args[0].AsInt32(), args[1].AsInt32(), args[2].AsString(), (byte)serverChannels)
                    : backend.CreateServer(args[0].AsInt32(), args[1].AsInt32(), args[2].AsString(), (byte)serverChannels));
            case "create_client":
                int clientChannels = args[3].AsInt32();
                return clientChannels is < 1 or > 64 ? (int)Error.InvalidParameter
                    : (int)backend.CreateClient(args[0].AsString(), args[1].AsInt32(), args[2].AsString(), (byte)clientChannels);
            case "send":
                int channel = args[2].AsInt32();
                return channel is < 0 or > byte.MaxValue ? (int)Error.InvalidParameter
                    : (int)backend.Send(args[0].AsByteArray(), args[1].AsInt32(), (byte)channel, (LiteNetTransferMode)args[3].AsInt32());
            case "get_next_packet":
                return NextPacket(backend);
            case "get_available_packet_count":
                return backend.AvailablePacketCount;
            case "get_unique_id":
                return backend.UniqueId;
            case "get_local_port":
                return backend.NetManager?.LocalPort ?? 0;
            case "get_status":
                return (int)backend.Status;
            case "close":
                backend.Close();
                return default;
            default:
                return (int)Error.MethodNotFound;
        }
    }

    private static Dictionary NextPacket(LiteNetTransport transport)
    {
        if (transport.AvailablePacketCount == 0)
        {
            return new Dictionary();
        }
        byte[] payload = transport.GetNextPacket(out int sender, out byte channel, out LiteNetTransferMode mode);
        return new Dictionary { ["data"] = payload, ["sender_id"] = sender, ["channel"] = channel, ["transfer_mode"] = (int)mode };
    }
}
