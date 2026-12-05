#nullable enable
using System;
using System.Buffers.Binary;
using System.Diagnostics;
using Friflo.Engine.ECS;
using Gde.FrifloLN;
using Godot;
using GodotLiteNet;

public struct ReadinessHealth : IComponent
{
    public int Value;
}

public partial class TestEcsLiteNet : Node
{
    private readonly EntityStore _hostStore = new();
    private readonly EntityStore _clientStore = new();
    private readonly Stopwatch _timeout = new();
    private FrifloNetSession _host = null!;
    private FrifloNetSession _client = null!;
    private Entity _original;
    private Entity _replica;
    private long _id;
    private bool _checkingTeardown;
    private int _checks;
    private int _failures;

    public override void _Ready()
    {
        _host = new FrifloNetSession { Name = "Host" };
        _client = new FrifloNetSession { Name = "Client" };
        AddChild(_host);
        AddChild(_client);
        _host.PeerReady += peer => Check("the host sees the assigned client ID",
            peer == _client.LocalPeerId && peer > LiteNetTransport.TargetPeerServer);
        _client.ReplicaSpawned += OnReplicaSpawned;
        _client.ReplicaStateChanged += OnReplicaStateChanged;
        _client.MessageReceived += OnMessageReceived;
        _client.ReplicaDespawned += OnReplicaDespawned;
        _client.SessionClosed += OnSessionClosed;

        if (!Check("the Friflo host listens on an assigned port",
            _host.Host(_hostStore, 0, loopbackOnly: true) == Error.Ok && _host.ListenPort > 0))
        {
            Finish();
            return;
        }
        _original = _hostStore.CreateEntity(new ReadinessHealth { Value = 75 });
        _id = _host.Publish(_original, HealthPacket(_original.GetComponent<ReadinessHealth>().Value));
        Check("the host maps the published identity to the original ECS entity",
            _id > 0 && _host.TryGetEntity(_id, out Entity published) && published == _original);
        if (!Check("a separate Godot session joins the Friflo host over UDP",
            _client.Join(_clientStore, "127.0.0.1", _host.ListenPort) == Error.Ok))
        {
            Finish();
            return;
        }
        _timeout.Start();
    }

    private void OnReplicaSpawned(long id, Entity replica, int owner, ReadOnlyMemory<byte> state)
    {
        if (_checkingTeardown)
        {
            Check("the client has a new live replica before host teardown", id == _id && replica.Store == _clientStore);
            _replica = replica;
            _host.QueueFree();
            return;
        }

        if (!Check("a late-joining client receives the existing entity and its initial state",
            id == _id && owner == LiteNetTransport.TargetPeerServer && replica.Store == _clientStore &&
            _client.TryGetEntity(id, out Entity mapped) && mapped == replica &&
            state.Span.SequenceEqual(HealthPacket(75))))
        {
            Finish();
            return;
        }
        _replica = replica;
        _replica.AddComponent(new ReadinessHealth { Value = BinaryPrimitives.ReadInt32LittleEndian(state.Span) });
        _original.GetComponent<ReadinessHealth>().Value = 42;
        Check("the host publishes updated ECS state",
            _host.PublishState(id, HealthPacket(_original.GetComponent<ReadinessHealth>().Value)) == Error.Ok);
    }

    private void OnReplicaStateChanged(long id, Entity replica, ReadOnlyMemory<byte> state)
    {
        if (!Check("the update targets the existing replica and carries the new value",
            id == _id && replica == _replica && state.Span.SequenceEqual(HealthPacket(42))))
        {
            Finish();
            return;
        }
        _replica.GetComponent<ReadinessHealth>().Value = BinaryPrimitives.ReadInt32LittleEndian(state.Span);
        Check("the replica's ECS component matches the host after applying the update",
            _replica.GetComponent<ReadinessHealth>().Value == _original.GetComponent<ReadinessHealth>().Value);
        Check("the client cannot send a command for a host-owned entity",
            _client.SendMessage(id, 7, new byte[] { 9 }) == Error.Unauthorized);
        Check("the host sends a typed message about the entity",
            _host.SendMessage(id, 7, new byte[] { 9 }, _client.LocalPeerId) == Error.Ok);
    }

    private void OnMessageReceived(int sender, long id, Entity replica, ushort type, ReadOnlyMemory<byte> payload)
    {
        Check("the client receives the message on the correct replica",
            sender == LiteNetTransport.TargetPeerServer && id == _id && replica == _replica &&
            type == 7 && payload.Span.SequenceEqual(new byte[] { 9 }));
        Check("the host unpublishes the network identity", _host.Unpublish(_id));
    }

    private void OnReplicaDespawned(long id)
    {
        if (!Check("despawn deletes the replica and preserves the authoritative entity",
            id == _id && _replica.IsNull && !_client.TryGetEntity(id, out _) && !_original.IsNull))
        {
            Finish();
            return;
        }
        _checkingTeardown = true;
        _id = _host.Publish(_original, HealthPacket(_original.GetComponent<ReadinessHealth>().Value));
    }

    private void OnSessionClosed()
    {
        if (!_checkingTeardown || !IsProcessing())
            return;
        Check("freeing the host node preserves the published ECS entity",
            !_original.IsNull && _original.GetComponent<ReadinessHealth>().Value == 42);
        Check("host teardown clears the remote replica and its session identity",
            _replica.IsNull && !_client.TryGetEntity(_id, out _));
        Finish();
    }

    public override void _Process(double delta)
    {
        if (_timeout.Elapsed > TimeSpan.FromSeconds(10))
        {
            Check("ECS replication completes before the deadline", false);
            Finish();
        }
    }

    private static byte[] HealthPacket(int value)
    {
        var packet = new byte[sizeof(int)];
        BinaryPrimitives.WriteInt32LittleEndian(packet, value);
        return packet;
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
        GD.Print($"[ecs-litenet] {_checks - _failures}/{_checks} passed");
        GetTree().Quit(_failures == 0 ? 0 : 1);
    }
}
