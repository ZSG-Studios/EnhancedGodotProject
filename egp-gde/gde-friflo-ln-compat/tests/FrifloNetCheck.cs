using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Threading.Tasks;
using Friflo.Engine.ECS;
using Gde.FrifloLN;
using Godot;
using GodotLiteNet;

public partial class FrifloNetCheck : Node
{
    private int _passes;

    public override async void _Ready()
    {
        var host = new FrifloNetSession();
        var client = new FrifloNetSession();
        var lateClient = new FrifloNetSession();
        AddChild(host);
        AddChild(client);
        AddChild(lateClient);

        int exitCode = 0;
        try
        {
            await Verify(host, client, lateClient);
        }
        catch (Exception exception)
        {
            GD.PushError(exception.ToString());
            exitCode = 1;
        }
        finally
        {
            client.Close();
            lateClient.Close();
            host.Close();
            GD.Print($"FrifloNetCheck: {_passes} passed, exit {exitCode}");
            GetTree().Quit(exitCode);
        }
    }

    private async Task Verify(FrifloNetSession host, FrifloNetSession client, FrifloNetSession lateClient)
    {
        var hostStore = new EntityStore();
        var clientStore = new EntityStore();
        var lateStore = new EntityStore();
        clientStore.CreateEntity();
        int peerReady = 0;
        int peerLeft = 0;
        host.PeerReady += peer => peerReady = peer;
        host.PeerLeft += peer => peerLeft = peer;

        Check(host.Host(hostStore, 0, loopbackOnly: true) == Error.Ok && host.ListenPort > 0, "host uses a real loopback UDP socket");
        Entity source = hostStore.CreateEntity();
        long id = host.Publish(source, new byte[] { 11 });
        Check(host.TryGetEntity(id, out Entity resolved) && resolved == source, "host network identity resolves the source entity");
        var clientSpawn = new Dictionary<long, byte>();
        var lateSpawn = new Dictionary<long, byte>();
        client.ReplicaSpawned += (entityId, entity, _, bytes) =>
        {
            clientSpawn[entityId] = bytes.Span[0];
            entity.AddComponent(new Position(bytes.Span[0], 0, 0));
        };
        lateClient.ReplicaSpawned += (entityId, _, _, bytes) => lateSpawn[entityId] = bytes.Span[0];
        Check(client.Join(clientStore, "127.0.0.1", host.ListenPort) == Error.Ok, "client starts connecting");
        await WaitFor(() => clientSpawn.ContainsKey(id));
        Check(clientSpawn[id] == 11 && client.TryGetEntity(id, out Entity replica) && replica.Store == clientStore && replica.Id != source.Id,
            "client creates a replica with independent ECS identity and initial state");
        Check(peerReady == client.LocalPeerId && peerReady > 1, "host identifies the authenticated ready peer");
        Check(client.SendMessage(id, 1, new byte[] { 1 }) == Error.Unauthorized, "client cannot send for a host-owned entity");
        Check(client.PublishState(id, new byte[] { 99 }) == Error.Unauthorized, "client cannot publish state");

        client.ReplicaStateChanged += (entityId, entity, bytes) =>
        {
            if (entityId == id && entity.Store == clientStore)
                entity.GetComponent<Position>().x = bytes.Span[0];
        };
        Check(host.PublishState(id, new byte[] { 21 }) == Error.Ok, "host publishes replacement state");
        await WaitFor(() => client.TryGetEntity(id, out Entity liveReplica) && liveReplica.GetComponent<Position>().x == 21);
        Check(client.TryGetEntity(id, out Entity updated) && updated.GetComponent<Position>().x == 21,
            "state handler updates a component on the corresponding replica");
        Check(host.PublishState(id, new byte[FrifloNetSession.MaxPayloadBytes + 1]) == Error.InvalidParameter, "oversized state is rejected");

        Entity owned = hostStore.CreateEntity();
        long ownedId = host.Publish(owned, new byte[] { 31 }, client.LocalPeerId);
        await WaitFor(() => clientSpawn.ContainsKey(ownedId));
        int received = 0;
        int unexpected = 0;
        host.MessageReceived += (sender, entityId, entity, type, bytes) =>
        {
            if (sender == client.LocalPeerId && entityId == ownedId && entity == owned && type == 7 && bytes.Span[0] == 42)
                received++;
            else
                unexpected++;
        };
        Check(client.SendMessage(ownedId, 7, new byte[] { 42 }) == Error.Ok, "owner can send a message to the host");
        await WaitFor(() => received == 1);
        Check(received == 1, "host sees the sender, identity, type and payload");

        bool serverMessage = false;
        client.MessageReceived += (sender, entityId, _, type, bytes) =>
            serverMessage = sender == 1 && entityId == ownedId && type == 8 && bytes.Span[0] == 54;
        Check(host.SendMessage(ownedId, 8, new byte[] { 54 }, client.LocalPeerId) == Error.Ok, "host can target a ready peer");
        await WaitFor(() => serverMessage);
        Check(serverMessage, "client receives the targeted host message");

        Check(lateClient.Join(lateStore, "127.0.0.1", host.ListenPort) == Error.Ok, "second client starts connecting");
        await WaitFor(() => lateSpawn.Count == 2);
        Check(lateSpawn[id] == 21 && lateSpawn[ownedId] == 31, "late join gets both entities and their latest state");
        Check(lateClient.SendMessage(ownedId, 7, new byte[] { 43 }) == Error.Unauthorized, "second client cannot send for the first client");

        var rawClient = client.GetChild<LiteNetTransport>(0);
        byte[] forged = new byte[17] { (byte)'F', (byte)'L', 1, 5, 0, 0, 0, 0, 0, 0, 0, 0, 7, 0, 0, 0, 43 };
        BinaryPrimitives.WriteInt64LittleEndian(forged.AsSpan(4), id);
        Check(rawClient.Send(forged, 1) == Error.Ok && rawClient.Send(new byte[] { (byte)'F' }, 1) == Error.Ok,
            "forged and malformed packets reach the transport for rejection");
        Check(client.SendMessage(ownedId, 7, new byte[] { 42 }) == Error.Ok, "ordered message follows the invalid packets");
        await WaitFor(() => received == 2);
        Check(unexpected == 0, "the host routed no forged or malformed message");

        int disconnectedId = client.LocalPeerId;
        client.Close();
        await WaitFor(() => peerLeft == disconnectedId && !lateClient.TryGetEntity(ownedId, out _));
        Check(!client.TryGetEntity(id, out _) && clientStore.Count == 1, "client close removes only remote replicas");
        Check(!owned.IsNull && !host.TryGetEntity(ownedId, out _), "owner disconnect withdraws network identity and keeps the host entity");

        source.DeleteEntity();
        await WaitFor(() => !lateClient.TryGetEntity(id, out _));
        Check(!host.TryGetEntity(id, out _) && lateStore.Count == 0, "host ECS deletion removes the client replica");
        Entity replacement = hostStore.CreateEntity();
        long replacementId = host.Publish(replacement, new byte[] { 61 });
        await WaitFor(() => lateClient.TryGetEntity(replacementId, out _));
        Check(replacementId > ownedId && host.Unpublish(replacementId), "network IDs are not reused after removal");
        await WaitFor(() => !lateClient.TryGetEntity(replacementId, out _));
        Check(!replacement.IsNull && lateStore.Count == 0, "explicit unpublish leaves the source entity alive");

        long closingId = host.Publish(replacement, new byte[] { 71 });
        await WaitFor(() => lateClient.TryGetEntity(closingId, out _));
        host.Close();
        await WaitFor(() => !lateClient.TryGetEntity(closingId, out _));
        Check(!replacement.IsNull && lateStore.Count == 0, "host shutdown clears remote replicas and preserves its store");
    }

    private async Task WaitFor(Func<bool> predicate)
    {
        ulong deadline = Time.GetTicksMsec() + 5000;
        while (!predicate())
        {
            if (Time.GetTicksMsec() >= deadline)
                throw new TimeoutException("Timed out waiting for the next Friflo network event");
            await ToSignal(GetTree().CreateTimer(0.01), SceneTreeTimer.SignalName.Timeout);
        }
    }

    private void Check(bool passes, string name)
    {
        if (!passes)
            throw new InvalidOperationException(name);
        _passes++;
        GD.Print($"[PASS] {name}");
    }
}
