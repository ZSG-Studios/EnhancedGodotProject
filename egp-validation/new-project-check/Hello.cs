using Godot;
using Godot.Collections;

public partial class Hello : Node
{
    [Signal]
    public delegate void GreetedEventHandler(string who, int count);

    private int _received;
    private string _who = "";

    public override async void _Ready()
    {
        var scores = new Dictionary<string, int> { ["one"] = 1, ["two"] = 2 };
        scores["three"] = scores["one"] + scores["two"];
        var path = new NodePath("Child");
        Node child = GetNode(path);
        StringName group = "greeters";
        child.AddToGroup(group);
        Greeted += OnGreeted;
        EmitSignal(SignalName.Greeted, child.Name.ToString(), scores["three"]);
        await ToSignal(GetTree().CreateTimer(0.05), SceneTreeTimer.SignalName.Timeout);
        bool ok = _received == 3 && _who == "Child" && child.IsInGroup(group) && scores.Count == 3 && path.GetNameCount() == 1;
        GD.Print($"EGP_NEW_PROJECT_OK={ok} signal={_who}:{_received} dict={scores.Count} path={path} group={group} dotnet={System.Environment.Version}");
        GetTree().Quit(ok ? 0 : 1);
    }

    private void OnGreeted(string who, int count)
    {
        _who = who;
        _received = count;
    }
}
