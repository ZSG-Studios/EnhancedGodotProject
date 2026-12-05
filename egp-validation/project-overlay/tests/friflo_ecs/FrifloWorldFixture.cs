#nullable enable
using System;
using System.Linq;
using System.Runtime.Loader;
using System.Threading.Tasks;
using Friflo.Engine.ECS;
using Gde.Friflo;
using Gde.FrifloLN;
using Gde.Tests;
using Godot;

public struct FrifloWorldFixtureValue : IComponent
{
    public long Count;
}

public partial class FrifloWorldFixture : Node
{
    private const string CaseId = "friflo-ecs-host";

    public override void _Ready() => EgpTestHarness.RunReplicated(this, CaseId, Run);

    private async Task<string> Run(EgpTestContext context)
    {
        context.Require(ClassDB.CanInstantiate("FrifloEcsHost"), "the installed native FrifloEcsHost class can be constructed");
        await context.NextFrame();

        var world = new FrifloEcsWorld { Name = "FixtureWorld", ProcessMode = ProcessModeEnum.Pausable };
        var store = world.Store;
        var currentEntity = store.CreateEntity(new FrifloWorldFixtureValue());
        int events = 0;
        long priorTick = -1;
        bool ordered = true;
        bool goodDelta = true;
        void Tick(double delta, long tick)
        {
            goodDelta &= double.IsFinite(delta) && delta > 0;
            ordered &= priorTick < 0 || tick == priorTick + 1;
            priorTick = tick;
            currentEntity.GetComponent<FrifloWorldFixtureValue>().Count++;
            events++;
        }

        world.PhysicsTick += Tick;
        AddChild(world);
        try
        {
            await ExpectTicks(context, () => events >= 5, "native physics callbacks drive the managed Friflo store");
            var native = world.GetNodeOrNull<Node>("FrifloEcsHost");
            context.Require(native is not null && native.IsClass("FrifloEcsHost"), "the managed world owns an actual native host node");
            Node nativeHost = native!;
            context.Check("one typed ECS update occurs per consecutive native tick",
                goodDelta && ordered && NativeTickCount(nativeHost) == events && currentEntity.GetComponent<FrifloWorldFixtureValue>().Count == events);
            await CheckBridge(context, world);

            nativeHost.Set("enabled", false);
            int whileDisabled = events;
            await PhysicsFrames(5);
            context.Check("disabling the world pauses ECS updates", events == whileDisabled);

            world.ResetStore();
            context.Require(!ReferenceEquals(store, world.Store), "reset replaces the managed store");
            currentEntity = world.Store.CreateEntity(new FrifloWorldFixtureValue());
            int afterReset = events;
            priorTick = -1;
            nativeHost.Set("enabled", true);
            await ExpectTicks(context, () => events >= afterReset + 4, "reenabling the world resumes native ticks");
            context.Check("the replacement store receives exactly one update per resumed event",
                currentEntity.GetComponent<FrifloWorldFixtureValue>().Count == events - afterReset);

            RemoveChild(world);
            int whileDetached = events;
            await PhysicsFrames(4);
            using (Variant attached = nativeHost.Call("is_runtime_attached"))
                context.Check("a detached world stops receiving ticks and clears the native callback",
                    events == whileDetached && !attached.AsBool());
            priorTick = -1;
            AddChild(world);
            await ExpectTicks(context, () => events >= whileDetached + 4, "reattaching the world restores native ticks");
            context.Check("reattachment maintains one event and one update per tick",
                ordered && goodDelta && NativeTickCount(nativeHost) == events - whileDetached &&
                currentEntity.GetComponent<FrifloWorldFixtureValue>().Count == events - afterReset);
        }
        finally
        {
            world.PhysicsTick -= Tick;
            world.Free();
        }

        return "friflo-host:single-assembly:native-ticks:bridge-replica:reset:reattach";
    }

    private async Task CheckBridge(EgpTestContext context, FrifloEcsWorld world)
    {
        var assembly = typeof(EntityStore).Assembly;
        var references = typeof(Example.Systems.Drones).Assembly.GetReferencedAssemblies()
            .Where(reference => reference.Name == assembly.GetName().Name).ToArray();
        context.Check("the game binds the same managed ECS identity as the world",
            references.Length == 1 && references[0].FullName == assembly.FullName);
        var bridge = typeof(FrifloNetSession);
        context.Check("the bridge resolves the exact ECS store and entity types",
            bridge.GetMethod(nameof(FrifloNetSession.Host))?.GetParameters()[0].ParameterType == typeof(EntityStore) &&
            bridge.GetMethod(nameof(FrifloNetSession.Publish))?.GetParameters()[0].ParameterType == typeof(Entity) &&
            bridge.GetMethod(nameof(FrifloNetSession.TryGetEntity))?.GetParameters()[1].ParameterType.GetElementType() == typeof(Entity));

        var clientStore = new EntityStore();
        var host = new FrifloNetSession();
        var client = new FrifloNetSession();
        AddChild(host);
        AddChild(client);
        try
        {
            context.Require(host.Host(world.Store, 0, loopbackOnly: true) == Error.Ok && host.ListenPort > 0,
                "Friflo-LiteNet hosts on the native world's managed store");
            context.Require(client.Join(clientStore, "127.0.0.1", host.ListenPort) == Error.Ok,
                "the managed bridge joins an independent typed replica store");
            long id = host.Publish(world.Store.CreateEntity(new FrifloWorldFixtureValue()), new byte[] { 69, 71, 80 });
            Entity replica = default;
            for (int frame = 0; frame < 180 && !client.TryGetEntity(id, out replica); frame++)
                await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
            context.Require(!replica.IsNull && ReferenceEquals(replica.Store, clientStore),
                "the managed bridge replicates the hosted entity into the supplied store");
            var loaded = AppDomain.CurrentDomain.GetAssemblies().Where(item => item.GetName().Name == assembly.GetName().Name).ToArray();
            context.Check("one Friflo ECS assembly supplies game, host, and bridge types",
                loaded.Length == 1 && ReferenceEquals(loaded[0], assembly) && ReferenceEquals(typeof(Entity).Assembly, assembly));
            GD.Print($"EGP_FRIFLO_IDENTITY name={assembly.GetName().Name} mvid={assembly.ManifestModule.ModuleVersionId:D} " +
                $"context={AssemblyLoadContext.GetLoadContext(assembly)?.Name} loaded={loaded.Length}");
        }
        finally
        {
            client.Close();
            host.Close();
            client.Free();
            host.Free();
        }
    }

    private static long NativeTickCount(Node host)
    {
        using Variant value = host.Call("get_tick_count");
        return value.AsInt64();
    }
    private async Task ExpectTicks(EgpTestContext context, Func<bool> predicate, string label)
    {
        for (int frame = 0; frame < 90 && !predicate(); frame++)
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
        context.Require(predicate(), label);
    }

    private async Task PhysicsFrames(int count)
    {
        for (int frame = 0; frame < count; frame++)
            await ToSignal(GetTree(), SceneTree.SignalName.PhysicsFrame);
    }
}

