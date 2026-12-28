#nullable enable
using System;
using Gde.Generated;
using Godot;

namespace Gde.LimboAI;

public static class LimboBindings
{
    /// <summary>Gets the utility singleton owned by the native LimboAI addon.</summary>
    public static LimboUtility GetUtility() => new(Engine.GetSingleton("LimboUtility")
        ?? throw new InvalidOperationException("The LimboAI addon is unavailable."));

    /// <summary>Connects the editor notification for a changed behavior tree branch.</summary>
    public static Error ConnectBranchChanged(this BehaviorTree tree, Action<BTTask?> callback)
    {
        ArgumentNullException.ThrowIfNull(callback);
        return tree.Native.Connect("branch_changed", Callable.From<GodotObject?>(branch =>
            callback(branch == null ? null : new BTTask(branch))));
    }

    /// <summary>Connects a transition callback. A state is null at activation or deactivation.</summary>
    public static Error ConnectActiveStateChanged(this LimboHSM machine, Action<LimboState?, LimboState?> callback)
    {
        ArgumentNullException.ThrowIfNull(callback);
        return machine.Native.Connect("active_state_changed", Callable.From<GodotObject?, GodotObject?>((active, previous) =>
            callback(active == null ? null : new LimboState(active), previous == null ? null : new LimboState(previous))));
    }
}

/// <summary>Typed access to the debug build's behavior tree visualization control.</summary>
public sealed class LimboBehaviorTreeView
{
    public static bool IsAvailable => ClassDB.ClassExists("BehaviorTreeView") && ClassDB.CanInstantiate("BehaviorTreeView");

    public Control Node { get; }

    public LimboBehaviorTreeView()
    {
        if (!IsAvailable || ClassDB.Instantiate("BehaviorTreeView").AsGodotObject() is not Control view)
            throw new InvalidOperationException("LimboAI's behavior tree view requires the debug addon.");
        Node = view;
    }

    public int UpdateIntervalMilliseconds
    {
        get => Node.Call("get_update_interval_msec").AsInt32();
        set => Node.Call("set_update_interval_msec", value);
    }

    public void UpdateTree(BehaviorTreeData data) => Node.Call("update_tree", data.Native);
    public void Clear() => Node.Call("clear");

    public Error ConnectTaskSelected(Action<string, string> callback) =>
        Node.Connect("task_selected", Callable.From(callback));
}
