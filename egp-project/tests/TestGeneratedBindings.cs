using Godot;
using Gde.Generated;
using System.Collections.Generic;

// In-engine check of the generated C# wrappers (egp-tools/gde-csgen): typed calls into different
// GDExtensions must reach the native classes and bring results back.
public partial class TestGeneratedBindings : Node
{
    private int _fails;

    public override void _Ready()
    {
        // GlazeJSON: method arguments with defaults, a string return, a Variant return, an enum-free class.
        var json = new GlazeJSON();
        using var jsonObject = json.Native;
        Check("GlazeJSON.Parse returns a Dictionary", json.Parse("{\"a\": 1, \"b\": \"x\"}").AsGodotDictionary() is Godot.Collections.Dictionary dict && (long)dict["a"] == 1L && (string)dict["b"] == "x");
        Check("GlazeJSON.Stringify round trips", json.Parse(json.Stringify(new Godot.Collections.Dictionary { ["n"] = 2L })).AsGodotDictionary()["n"].VariantType == Variant.Type.Int);
        Check("GlazeJSON.Validate accepts good JSON", json.Validate("[1,2]") == 0L);
        Check("GlazeJSON.Validate rejects bad JSON", json.Validate("{oops") != 0L);

        // BTPlayer: a Node-derived class with a property, an enum and a signal.
        var player = new BTPlayer();
        Check("BTPlayer is a Node", player.Native is Node node && node.GetName() != null);
        player.UpdateMode = (long)BTPlayer.Enums.UpdateMode.PHYSICS;
        Check("BTPlayer enum property round trips", player.UpdateMode == (long)BTPlayer.Enums.UpdateMode.PHYSICS);
        using var agentPath = new NodePath("/root/Test");
        player.AgentNode = agentPath;
        Check("BTPlayer NodePath property round trips", player.AgentNode.ToString() == "/root/Test");
        int updates = 0;
        player.OnUpdated(_ => updates++);
        Check("BTPlayer signal connection is accepted", updates == 0);
        player.Native.Free();

        var hsm = new LimboHSM();
        var idle = new LimboState();
        var moving = new LimboState();
        var hsmNode = (Node)hsm.Native;
        hsmNode.AddChild((Node)idle.Native);
        hsmNode.AddChild((Node)moving.Native);
        AddChild(hsmNode);
        hsm.SetUpdateMode((long)LimboHSM.Enums.UpdateMode.MANUAL);
        hsm.SetInitialState(idle);
        var transitions = new List<(GodotObject Current, GodotObject Previous)>();
        hsm.OnActiveStateChanged((current, previous) => transitions.Add((current?.Native, previous?.Native)));
        hsm.Initialize(this);
        hsm.SetActive(true);
        hsm.ChangeActiveState(moving);
        hsm.SetActive(false);
        Check("LimboHSM active_state_changed wraps native states and preserves nil states",
            transitions.Count == 3 &&
            transitions[0] == (idle.Native, null) &&
            transitions[1] == (moving.Native, idle.Native) &&
            transitions[2] == (null, moving.Native));
        hsmNode.Free();

        // FastNoise2Generator: a RefCounted class from a clang-built extension.
        var noise = new FastNoise2Generator();
        using var noiseObject = noise.Native;
        noise.CreateBasic((long)FastNoise2Generator.Enums.BasicType.SIMPLEX, 1234L, 0.01D);
        double a = noise.GetNoise2d(10.5D, 20.25D, 0L);
        double b = noise.GetNoise2d(10.5D, 20.25D, 0L);
        Check("FastNoise2 noise is deterministic", a == b);
        Check("FastNoise2 noise is in [-1, 1]", a >= -1.0 && a <= 1.0 && a != 0.0);
        float[] grid = noise.SampleGrid2d(4L, 4L, 0D, 0D, 0.1D, 0.1D, 0L);
        Check("FastNoise2 grid comes back filled", grid != null && grid.Length == 16);

        // Static methods go through ClassDB to the class itself, not to an object.
        string noError = OpusCodec.ErrorString(0L);
        Check("OpusCodec.ErrorString names a code", noError.Length > 0 && noError != OpusCodec.ErrorString(-1L));
        // A lone TOC byte is a valid silent packet: SILK, narrowband, 10 ms, mono.
        byte[] packet = { 0x00 };
        Check("OpusCodec.PacketChannels reads a packet", OpusCodec.PacketChannels(packet) == 1L);
        Check("OpusCodec.PacketSamples reads a packet", OpusCodec.PacketSamples(packet, 48000L) == 480L);
        Check("OpusCodec.PacketBandwidth reads a packet", OpusCodec.PacketBandwidth(packet) > 0L);

        GD.Print(_fails == 0 ? "[bindings] ALL PASSED" : "[bindings] " + _fails + " FAILED");
        GetTree().Quit(_fails);
    }

    private void Check(string name, bool ok)
    {
        if (!ok)
        {
            _fails++;
        }
        GD.Print((ok ? "PASS " : "FAIL ") + name);
    }
}
