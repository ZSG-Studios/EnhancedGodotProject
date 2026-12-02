#nullable enable
using System;
using System.Threading.Tasks;
using Gde.Generated;
using Godot;

[Tool]
public partial class LimboEditorContractPlugin : EditorPlugin
{
    public override void _EnterTree()
    {
        if (Array.Exists(OS.GetCmdlineUserArgs(), arg => arg == "--egp-limbo-editor-contract"))
            Callable.From(Start).CallDeferred();
    }

    private async void Start()
    {
        var filesystem = EditorInterface.Singleton.GetResourceFilesystem();
        for (int frames = 0; frames < 120 && filesystem.IsScanning(); frames++)
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        await Task.Yield();
        Verify();
    }

    private void Verify()
    {
        int passed = 0;
        int failed = 0;
        void Check(string member, bool success)
        {
            if (success)
                passed++;
            else
                failed++;
            GD.Print($"[{(success ? "PASS" : "FAIL")}] {member}");
        }

        try
        {
            Check("real editor context and LimboAIEditorPlugin registration",
                Engine.IsEditorHint() && ClassDB.ClassExists("LimboAIEditorPlugin"));
            var tree = new BehaviorTree();
            var plan = new BlackboardPlan();
            var replacement = new BlackboardPlan();
            var task = new BTWaitTicks();
            using var treeNative = (Resource)tree.Native;
            using var planNative = (Resource)plan.Native;
            using var replacementNative = (Resource)replacement.Native;
            using var taskNative = (Resource)task.Native;
            int planChanges = 0, treeChanges = 0, branchChanges = 0, taskChanges = 0;
            GodotObject? lastBranch = null;
            tree.OnPlanChanged(() => planChanges++);
            tree.OnBranchChanged(branch => { branchChanges++; lastBranch = branch?.Native; });
            treeNative.Changed += () => treeChanges++;
            taskNative.Changed += () => taskChanges++;

            tree.BlackboardPlan = plan;
            plan.PrefetchNodepathVars = !plan.PrefetchNodepathVars;
            Check("plan.changed is forwarded to BehaviorTree.plan_changed and Resource.changed",
                planChanges == 2 && treeChanges == 2);
            tree.BlackboardPlan = replacement;
            plan.PrefetchNodepathVars = !plan.PrefetchNodepathVars;
            Check("replacing a plan disconnects the old resource", planChanges == 3 && treeChanges == 3);
            replacement.PrefetchNodepathVars = !replacement.PrefetchNodepathVars;
            Check("replacement plan emits on the active tree", planChanges == 4 && treeChanges == 4);

            tree.RootTask = task;
            var branchTask = new BTTask(taskNative);
            branchTask.SetCustomName("Contract task");
            Check("BTTask custom_name setter emits Resource.changed and round-trips",
                taskChanges == 1 && branchTask.GetCustomName() == "Contract task");
            taskNative.Set("_enabled", false);
            Check("disabling a branch emits BehaviorTree.branch_changed with that task",
                branchChanges == 1 && lastBranch == taskNative && !branchTask.IsEnabled());
            taskNative.Set("_enabled", true);
            Check("re-enabling a branch emits another branch_changed",
                branchChanges == 2 && lastBranch == taskNative && branchTask.IsEnabled());
        }
        catch (Exception error)
        {
            failed++;
            GD.PushError(error.ToString());
        }
        GD.Print($"EGP_LIMBO_EDITOR_RESULT passed={passed} failed={failed}");
        GetTree().Quit(failed == 0 && passed > 0 ? 0 : 1);
    }
}
