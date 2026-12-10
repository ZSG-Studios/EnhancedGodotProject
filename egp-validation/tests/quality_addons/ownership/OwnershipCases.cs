using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Gde;
using Godot;

namespace QualityAddons;

public static class OwnershipCases
{
    private sealed class Borrowed : GdeObject
    {
        public Borrowed(GodotObject native) : base(native) { }
    }

    private sealed class Owned : GdeObject
    {
        public Owned() : base("RefCounted") { }
    }

    private sealed class OwnedNode : GdeObject
    {
        public OwnedNode() : base("Node") { }
        public Node Node => (Node)Native;
    }

    // A disposed wrapper drops its native reference: reading Native then throws ObjectDisposedException.
    private static bool IsReleased(GdeObject wrapper)
    {
        try { _ = wrapper.Native; return false; }
        catch (ObjectDisposedException) { return true; }
    }

    public static async Task Run(Node owner, Func<Task> nextFrame, Action<string, bool> check)
    {
        // Two independent views must not dispose the cached singleton wrapper.
        GodotObject native = Engine.GetSingleton("PhysicsServer2D");
        var first = new Borrowed(native);
        var second = new Borrowed(native);
        check("ownership.singleton.alias-control", ReferenceEquals(first.Native, second.Native));
        first.Dispose();
        first.Dispose();
        check("ownership.borrowed.dispose-idempotent", first.IsDisposed && IsReleased(first));
        check("ownership.singleton.alias-survives", GodotObject.IsInstanceValid(second.Native));
        if (GodotObject.IsInstanceValid(second.Native))
            check("ownership.singleton.remains-callable", second.Native.HasMethod("space_create"));
        second.Dispose();

        // ClassDB construction retains the previous deterministic owned cleanup.
        var owned = new Owned();
        GodotObject ownedNative = owned.Native;
        check("ownership.owned.initially-valid", GodotObject.IsInstanceValid(ownedNative));
        owned.Dispose();
        owned.Dispose();
        check("ownership.owned.disposed", owned.IsDisposed && IsReleased(owned) &&
            !GodotObject.IsInstanceValid(ownedNative));

        // A borrowed scene Node remains caller-owned and can still be freed by its owner.
        var node = new Node();
        ulong nodeId = node.GetInstanceId();
        var view = new Borrowed(node);
        view.Dispose();
        check("ownership.borrowed-node.alive", GodotObject.IsInstanceValid(node));
        if (GodotObject.IsInstanceValid(node)) node.Free();
        else GodotObject.InstanceFromId(nodeId)?.Free();

        var cleanup = new List<ulong>();
        ulong Remember(Node value)
        {
            ulong id = value.GetInstanceId();
            cleanup.Add(id);
            return id;
        }
        async Task Drain()
        {
            await nextFrame();
            await nextFrame();
        }
        try
        {
            var unattached = new OwnedNode();
            ulong unattachedId = Remember(unattached.Node);
            unattached.Dispose();
            unattached.Dispose();
            check("ownership.owned-node-unparented.queued", unattached.IsDisposed && IsReleased(unattached) &&
                LiveNode(unattachedId)?.IsQueuedForDeletion() == true);
            await Drain();
            check("ownership.owned-node-unparented.gone-after-drain", LiveNode(unattachedId) == null);

            var parent = new Node();
            Remember(parent);
            owner.AddChild(parent);
            var attached = new OwnedNode();
            ulong attachedId = Remember(attached.Node);
            parent.AddChild(attached.Node); // Parenting retains wrapper ownership.
            attached.Dispose();
            attached.Dispose();
            check("ownership.owned-node-parented.queued", attached.IsDisposed && IsReleased(attached) &&
                LiveNode(attachedId)?.IsQueuedForDeletion() == true);
            await Drain();
            check("ownership.owned-node-parented.gone-after-drain", LiveNode(attachedId) == null);
            check("ownership.owned-node-parented.parent-survives", GodotObject.IsInstanceValid(parent));

            var borrowedParent = new Node();
            Remember(borrowedParent);
            owner.AddChild(borrowedParent);
            var borrowedNode = new Node();
            ulong borrowedId = Remember(borrowedNode);
            borrowedParent.AddChild(borrowedNode);
            var borrowedView = new Borrowed(borrowedNode);
            borrowedView.Dispose();
            check("ownership.borrowed-parented.survives-wrapper", GodotObject.IsInstanceValid(borrowedNode) &&
                borrowedNode.GetParent() == borrowedParent);
            borrowedParent.QueueFree();
            await Drain();
            check("ownership.borrowed-parented.parent-cleans-node", LiveNode(borrowedId) == null);

            var earlyParent = new Node();
            Remember(earlyParent);
            owner.AddChild(earlyParent);
            var early = new OwnedNode();
            ulong earlyId = Remember(early.Node);
            earlyParent.AddChild(early.Node);
            earlyParent.QueueFree();
            await Drain();
            check("ownership.parent-destroyed.child-gone", LiveNode(earlyId) == null);
            early.Dispose();
            early.Dispose();
            check("ownership.parent-destroyed.dispose-safe", early.IsDisposed && IsReleased(early));

            var queued = new OwnedNode();
            ulong queuedId = Remember(queued.Node);
            queued.Node.QueueFree();
            queued.Dispose();
            queued.Dispose();
            check("ownership.already-queued.dispose-safe", queued.IsDisposed && IsReleased(queued) &&
                LiveNode(queuedId)?.IsQueuedForDeletion() == true);
            await Drain();
            check("ownership.already-queued.gone-after-drain", LiveNode(queuedId) == null);
        }
        finally
        {
            // The predecessor intentionally leaks owned Nodes. Recover their IDs
            // only after recording the failure, then drain this fixture's cleanup.
            for (int index = cleanup.Count - 1; index >= 0; --index)
            {
                Node? remaining = LiveNode(cleanup[index]);
                if (remaining != null && !remaining.IsQueuedForDeletion()) remaining.QueueFree();
            }
            await Drain();
        }
    }

    private static Node? LiveNode(ulong id) => GodotObject.InstanceFromId(id) as Node;
}
