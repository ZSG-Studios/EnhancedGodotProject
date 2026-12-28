using System;
using Friflo.Engine.ECS;
using Godot;

namespace Gde.Friflo;

/// <summary>Owns a managed ECS store and ticks it through the native Friflo ECS host.</summary>
public partial class FrifloEcsWorld : Node
{
    private static readonly StringName HostClass = "FrifloEcsHost";
    private static readonly StringName Attach = "attach_runtime";
    private static readonly StringName Attached = "is_runtime_attached";
    private Node? host;

    public EntityStore Store { get; private set; } = new();
    public event Action<double, long>? PhysicsTick;

    /// <summary>Replaces the store. Existing entity handles stay associated with the previous store.</summary>
    public EntityStore ResetStore() => Store = new EntityStore();

    public override void _EnterTree()
    {
        if (host != null)
            AttachRuntime(host);
    }

    public override void _Ready()
    {
        if (host != null)
            return;

        if (!ClassDB.CanInstantiate(HostClass))
            throw new InvalidOperationException("Install and import the native gde_friflo_ecs addon before adding FrifloEcsWorld.");

        using Variant value = ClassDB.Instantiate(HostClass);
        host = value.AsGodotObject() as Node
            ?? throw new InvalidOperationException("FrifloEcsHost must be a Node.");
        host.Name = HostClass;
        AddChild(host, false, InternalMode.Back);
        AttachRuntime(host);
    }

    private void AttachRuntime(Node nativeHost)
    {
        using Variant attached = nativeHost.Call(Attached);
        if (attached.AsBool())
            return;

        using Variant accepted = nativeHost.Call(Attach, Callable.From<double, long>(OnPhysicsTick));
        if (!accepted.AsBool())
            throw new InvalidOperationException("FrifloEcsHost rejected the managed physics callback.");
    }

    private void OnPhysicsTick(double delta, long tickIndex) => PhysicsTick?.Invoke(delta, tickIndex);
}
