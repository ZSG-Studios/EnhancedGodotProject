using System;
using System.Threading.Tasks;
using Friflo.Engine.ECS;
using Gde.Friflo;
using Godot;

public struct SmokeTick : IComponent
{
    public long Value;
}

public partial class ManagedSmoke : Node
{
    public override async void _Ready()
    {
        try
        {
            await Run();
            GD.Print("FRIFLO_ECS_MANAGED_SMOKE PASS");
            GetTree().Quit();
        }
        catch (Exception exception)
        {
            GD.PushError(exception.ToString());
            GetTree().Quit(1);
        }
    }

    private async Task Run()
    {
        var world = new FrifloEcsWorld();
        var previous = world.Store;
        var previousEntity = previous.CreateEntity(new SmokeTick { Value = 42 });
        var store = world.ResetStore();
        Require(ReferenceEquals(world.Store, store) && !ReferenceEquals(store, previous) &&
            previousEntity.GetComponent<SmokeTick>().Value == 42, "ResetStore retains old handle identity and starts a new store");
        var tickEntity = store.CreateEntity(new SmokeTick());
        int managedTicks = 0;
        int nativeTicks = 0;
        int removableTicks = 0;
        long tick = 0;
        double elapsed = 0;
        world.PhysicsTick += (delta, index) =>
        {
            managedTicks++;
            tick = index;
            elapsed = delta;
            tickEntity.GetComponent<SmokeTick>().Value = index;
        };
        void CountRemovableTick(double delta, long index) => removableTicks++;
        world.PhysicsTick += CountRemovableTick;

        AddChild(world);
        Node host = world.GetChild(0, true);
        Require(host.IsClass("FrifloEcsHost") && host.Call("is_runtime_attached").AsBool(), "registered host attaches exactly one managed callback");
        host.Connect("physics_tick", Callable.From<double, long>((_, _) => nativeTicks++));
        host.Call("set_tick_divisor", 2);
        await WaitForTicks(() => managedTicks >= 3);
        Require(managedTicks == nativeTicks && tick == managedTicks, "managed callback matches the native physics count");
        Require(Math.Abs(elapsed - 2.0 / Engine.PhysicsTicksPerSecond) < 0.004 &&
            tickEntity.GetComponent<SmokeTick>().Value == tick, "native tick carries accumulated time and drives a real ECS component");

        Require(removableTicks == managedTicks, "both managed subscribers receive ticks before removal");
        world.PhysicsTick -= CountRemovableTick;
        int beforeRemoval = managedTicks;
        int removedCount = removableTicks;
        await WaitForTicks(() => managedTicks >= beforeRemoval + 2);
        Require(removableTicks == removedCount, "removed subscriber stays idle while the world is in the tree");
        Require(managedTicks == nativeTicks && tick == managedTicks &&
            tickEntity.GetComponent<SmokeTick>().Value == tick,
            "retained subscriber and ECS component advance once per native tick after removal");

        RemoveChild(world);
        int detachedTicks = managedTicks;
        Require(!host.Call("is_runtime_attached").AsBool(), "leaving the tree detaches the native runtime");
        for (int i = 0; i < 5; i++)
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
        Require(managedTicks == detachedTicks, "detached runtime stays idle");

        AddChild(world);
        await WaitForTicks(() => managedTicks > detachedTicks);
        Require(ReferenceEquals(world.Store, store) && tick == 1 && managedTicks == nativeTicks,
            "re-entry reattaches one callback, preserves store, and restarts native tick numbering");
        Require(removableTicks == removedCount, "tree re-entry does not restore the removed subscriber");
        world.QueueFree();
    }

    private async Task WaitForTicks(Func<bool> reached)
    {
        for (int i = 0; i < 24 && !reached(); i++)
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
        Require(reached(), "physics ticks completed within the frame budget");
    }

    private static void Require(bool result, string message)
    {
        if (!result)
            throw new InvalidOperationException(message);
        GD.Print($"[PASS] {message}");
    }
}
