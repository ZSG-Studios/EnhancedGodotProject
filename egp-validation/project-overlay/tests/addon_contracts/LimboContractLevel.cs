#nullable enable
using System;
using System.Threading.Tasks;
using Gde.Generated;
using Gde.Tests;
using Godot;

public partial class LimboContractLevel : Node
{
    public override void _Ready() => EgpTestHarness.RunReplicated(this, "limbo-contracts", context =>
    {
        context.Require(ClassDB.ClassExists("BehaviorTree") && ClassDB.ClassExists("BlackboardPlan") &&
            ClassDB.ClassExists("BTInstance"), "LimboAI runtime resource classes are registered");
        var target = new Node2D { Name = "Target" };
        AddChild(target);
        try
        {
            CheckBlackboard(context, target);
            CheckPlansAndTree(context, target);
        }
        finally
        {
            target.Free();
        }
        return Task.FromResult("limbo|blackboard|plan|resource|instance");
    });

    private static void CheckBlackboard(EgpTestContext context, Node2D target)
    {
        var parent = new Blackboard();
        var child = new Blackboard();
        using var parentNative = parent.Native;
        using var childNative = child.Native;
        parent.SetVar("hp", 20);
        child.SetParent(parent);
        context.Check("Blackboard.get_parent, top and inherited get_var", child.GetParent()?.Native == parentNative &&
            child.Top()?.Native == parentNative && child.HasVar("hp") && child.GetVar("hp").AsInt32() == 20);
        child.SetVar("hp", 25);
        context.Check("Blackboard.set_var shadows the parent", child.GetVar("hp").AsInt32() == 25 &&
            parent.GetVar("hp").AsInt32() == 20);
        child.EraseVar("hp");
        context.Check("Blackboard.erase_var restores scope lookup", child.GetVar("hp").AsInt32() == 20 &&
            child.GetVar("unknown", 5, false).AsInt32() == 5);

        child.PopulateFromDict(new Godot.Collections.Dictionary { ["morale"] = 4, ["ready"] = true });
        var values = child.GetVarsAsDict();
        context.Check("Blackboard local list and dictionary export", child.ListVars().Count == 2 &&
            values.Count == 2 && values[new StringName("morale")].AsInt32() == 4);
        child.LinkVar("linked_hp", parent, "hp", true);
        child.SetVar("linked_hp", 32);
        context.Check("Blackboard.link_var writes to the target variable", parent.GetVar("hp").AsInt32() == 32);
        parent.SetVar("hp", 43);
        context.Check("Blackboard.link_var reads changes from the target variable", child.GetVar("linked_hp").AsInt32() == 43);

        child.BindVarToProperty("bound_position", target, "position", true);
        child.SetVar("bound_position", new Vector2(4, 8));
        context.Check("Blackboard.bind_var_to_property writes the Godot Node2D property", target.Position == new Vector2(4, 8));
        target.Position = new Vector2(2, 5);
        context.Check("Blackboard bound value reads the Godot Node2D property", child.GetVar("bound_position").AsVector2() == target.Position);
        child.UnbindVar("bound_position");
        child.SetVar("bound_position", new Vector2(7, 9));
        context.Check("Blackboard.unbind_var detaches future writes", target.Position == new Vector2(2, 5));
        child.Clear();
        context.Check("Blackboard.clear removes local values and retains its scope",
            child.ListVars().Count == 0 && child.GetVar("hp").AsInt32() == 43 && !child.HasVar("linked_hp"));
    }

    private void CheckPlansAndTree(EgpTestContext context, Node2D target)
    {
        const string planPath = "res://tests/addon_contracts/limbo_plan.tres";
        using Resource planNative = ResourceLoader.Load<Resource>(planPath);
        context.Require(planNative?.GetClass() == "BlackboardPlan", "serialized BlackboardPlan loads from res://");
        var plan = new BlackboardPlan(planNative!);
        var derived = new BlackboardPlan();
        using var derivedNative = derived.Native;
        derived.SetBasePlan(plan);
        derived.SyncWithBasePlan();
        context.Check("BlackboardPlan base resource and prefetch settings round trip",
            derived.IsDerived() && derived.GetBasePlan()?.Native == planNative && derived.PrefetchNodepathVars);

        var live = derived.CreateBlackboard(this);
        context.Require(live != null, "BlackboardPlan creates a Blackboard");
        using var liveNative = live!.Native;
        var board = new Blackboard(liveNative);
        context.Check("BlackboardPlan populates defaults and resolves a NodePath",
            board.GetVar("hp").AsInt32() == 10 && board.GetVar("agent_target").AsGodotObject() == target);
        board.SetVar("hp", 99);
        derived.PopulateBlackboard(board, false, this);
        context.Check("BlackboardPlan populate without overwrite preserves local state", board.GetVar("hp").AsInt32() == 99);
        derived.PopulateBlackboard(board, true, this);
        context.Check("BlackboardPlan populate with overwrite restores planned state", board.GetVar("hp").AsInt32() == 10);

        var tree = new BehaviorTree();
        var wait = new BTWaitTicks { NumTicks = 1 };
        using var treeNative = (Resource)tree.Native;
        using var waitNative = wait.Native;
        int changed = 0, planChanges = 0, branchChanges = 0;
        treeNative.Changed += () => changed++;
        tree.OnPlanChanged(() => planChanges++);
        tree.OnBranchChanged(_ => branchChanges++);
        tree.Description = "Contract tree";
        tree.BlackboardPlan = derived;
        tree.RootTask = wait;
        tree.SetBlackboardPlan(derived);
        context.Check("BehaviorTree property setters emit changed and plan_changed exactly once per assignment",
            changed == 3 && planChanges == 1 && branchChanges == 0 &&
            tree.GetRootTask()?.Native == waitNative && tree.GetBlackboardPlan()?.Native == derivedNative);

        var cloneResult = tree.Clone();
        context.Require(cloneResult != null, "BehaviorTree.clone creates a resource");
        using var cloneNative = cloneResult!.Native;
        var clone = new BehaviorTree(cloneNative);
        context.Check("BehaviorTree.clone shares the plan but duplicates the root task",
            clone.Description == tree.Description && clone.GetBlackboardPlan()?.Native == derivedNative &&
            clone.GetRootTask()?.Native is GodotObject clonedTask && clonedTask != waitNative && clonedTask.GetClass() == "BTWaitTicks");
        var destination = new BehaviorTree();
        using var destinationNative = destination.Native;
        destination.CopyOther(tree);
        context.Check("BehaviorTree.copy_other copies description and shares the root task",
            destination.Description == tree.Description && destination.GetRootTask()?.Native == waitNative);

        var instanceResult = tree.Instantiate(target, board, this, this);
        context.Require(instanceResult != null, "BehaviorTree.instantiate creates a BTInstance");
        using var instanceNative = instanceResult!.Native;
        var instance = new BTInstance(instanceNative);
        context.Check("BTInstance exposes agent, owner, Blackboard and a cloned root task",
            instance.IsInstanceValid() && instance.GetAgent() == target && instance.GetOwnerNode() == this &&
            instance.GetBlackboard()?.Native == liveNative && instance.GetRootTask()?.Native != waitNative &&
            instance.GetSourceBtPath() == "");
        long observed = -1;
        int updateCount = 0;
        instance.OnUpdated(status => { observed = status; updateCount++; });
        long first = instance.Update(0.125);
        long second = instance.Update(0.125);
        context.Check("BTInstance.update signals and caches the terminal status",
            first == (long)BT.Enums.Status.RUNNING && second == (long)BT.Enums.Status.SUCCESS &&
            observed == second && updateCount == 2 && instance.GetLastStatus() == second);
    }
}
