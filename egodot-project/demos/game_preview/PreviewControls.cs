#nullable enable
using System;
using System.Buffers.Binary;
using Example;
using Godot;

public partial class PreviewControls : Node
{
    private const int SampleRate = 48000, FrameLength = 960, PacketCount = 10;
    private const int LimboSuccess = 3, OpusAudio = 2049;
    private static readonly string[] Formations = { "Rings", "Cube", "Ring", "Plane" };
    private MoveDrones _drones = null!;
    private Label _formation = null!;
    private AudioStreamPlayer _audio = null!;
    private int _nextFormation, _changes;
    private bool _autopilot = true;
    private bool _cueReady, _canPlayAudio;

    public override void _Ready()
    {
        _drones = GetNode<MoveDrones>("../MultiMeshInstance3D-Cube");
        var layer = new CanvasLayer();
        AddChild(layer);
        var panel = new PanelContainer
        {
            AnchorLeft = 1, AnchorRight = 1, OffsetLeft = -236, OffsetRight = -18,
            OffsetTop = 20, MouseFilter = Control.MouseFilterEnum.Pass,
        };
        layer.AddChild(panel);
        var controls = new VBoxContainer();
        panel.AddChild(controls);
        var autopilot = new Button { Text = "LimboAI autopilot", ToggleMode = true, ButtonPressed = true };
        autopilot.Toggled += enabled => _autopilot = enabled;
        controls.AddChild(autopilot);
        _formation = new Label { Text = "Formation · waiting" };
        controls.AddChild(_formation);

        _audio = new AudioStreamPlayer { VolumeDb = -17 };
        AddChild(_audio);
        var sound = new Button { Text = "Opus cues", ToggleMode = true, ButtonPressed = true };
        sound.Toggled += enabled => _audio.VolumeDb = enabled ? -17 : -80;
        controls.AddChild(sound);
        controls.AddChild(new Label { Text = "Esc to close" });

        try
        {
            using AudioStreamWav cue = BuildCue();
            _audio.Stream = cue;
            _cueReady = true;
            _canPlayAudio = AudioServer.GetDriverName() != "Dummy";
        }
        catch (Exception ex)
        {
            sound.Disabled = true;
            GD.PushError($"Preview Opus setup failed: {ex.Message}");
        }
        try
        {
            StartAutopilot();
        }
        catch (Exception ex)
        {
            autopilot.Disabled = true;
            GD.PushError($"Preview LimboAI setup failed: {ex.Message}");
        }

        Vector2I size = DisplayServer.WindowGetSize();
        GD.Print($"Preview window: {size.X}x{size.Y} {DisplayServer.WindowGetMode()}, VSync={DisplayServer.WindowGetVsyncMode()}, max_fps={Engine.MaxFps}");
        if (DisplayServer.GetScreenCount() > 0)
        {
            int screen = DisplayServer.WindowGetCurrentScreen();
            Vector2I physical = DisplayServer.ScreenGetSize(screen);
            GD.Print($"Preview monitor: {physical.X}x{physical.Y} at {DisplayServer.ScreenGetRefreshRate(screen):0.##} Hz");
        }
    }

    private void StartAutopilot()
    {
        using var tree = CreateExtension<RefCounted>("BehaviorTree");
        using var wait = CreateExtension<RefCounted>("BTWait");
        Node player = CreateExtension<Node>("BTPlayer");
        wait.Set("duration", 2.6);
        tree.Call("set_root_task", wait).Dispose();
        player.Call("set_scene_root_hint", GetParent()).Dispose();
        player.Set("behavior_tree", tree);
        using var agentPath = new NodePath("..");
        player.Set("agent_node", agentPath);
        player.Set("update_mode", 0);
        player.Connect("updated", Callable.From<int>(OnBehaviorUpdated));
        AddChild(player);
    }

    private void OnBehaviorUpdated(int status)
    {
        if (status != LimboSuccess || !_autopilot)
        {
            return;
        }
        int formation = _nextFormation % Formations.Length;
        _nextFormation++;
        switch (formation)
        {
            case 0: _drones.SetTargetRings(); break;
            case 1: _drones.SetTargetCube(); break;
            case 2: _drones.SetTargetRing(); break;
            case 3: _drones.SetTargetPlane(); break;
        }
        _formation.Text = $"Formation · {Formations[formation]}";
        if (_canPlayAudio)
        {
            _audio.Play();
        }
        if (++_changes <= 2)
        {
            GD.Print($"LimboAI completed a live behavior tick; formation={Formations[formation]}, Opus cue ready={_cueReady}, playing={_audio.Playing}");
        }
    }

    private static AudioStreamWav BuildCue()
    {
        using var encoder = CreateExtension<RefCounted>("OpusEncoderStream");
        using var decoder = CreateExtension<RefCounted>("OpusDecoderStream");
        using Variant encoderSetup = encoder.Call("setup", SampleRate, 1, OpusAudio, FrameLength);
        using Variant decoderSetup = decoder.Call("setup", SampleRate, 1);
        if (encoderSetup.AsInt32() != (int)Error.Ok || decoderSetup.AsInt32() != (int)Error.Ok)
        {
            throw new InvalidOperationException("The encoder or decoder could not be started.");
        }
        var input = new float[FrameLength];
        var output = new byte[PacketCount * FrameLength * 2];
        int packetBytes = 0;
        int samples = 0;
        float peak = 0;
        for (int frame = 0; frame < PacketCount; frame++)
        {
            for (int i = 0; i < input.Length; i++)
            {
                double time = (frame * FrameLength + i) / (double)SampleRate;
                double envelope = Math.Sin(Math.PI * time / 0.2);
                input[i] = (float)(0.3 * envelope * (Math.Sin(2 * Math.PI * 494 * time) + 0.28 * Math.Sin(2 * Math.PI * 740 * time)));
            }
            using Variant pcm = Variant.CreateFrom(input);
            using Variant encoded = encoder.Call("encode_float", pcm);
            byte[] packet = encoded.AsByteArray();
            if (packet.Length == 0)
            {
                throw new InvalidOperationException("The encoder returned an empty packet.");
            }
            packetBytes += packet.Length;
            using Variant packetData = Variant.CreateFrom(packet);
            using Variant audio = decoder.Call("decode_float", packetData);
            float[] decoded = audio.AsFloat32Array();
            if (decoded.Length != FrameLength)
            {
                throw new InvalidOperationException("The decoded frame has an unexpected size.");
            }
            foreach (float sample in decoded)
            {
                peak = Math.Max(peak, Math.Abs(sample));
                BinaryPrimitives.WriteInt16LittleEndian(output.AsSpan(samples * 2, 2),
                    (short)(Math.Clamp(sample, -1f, 1f) * short.MaxValue));
                samples++;
            }
        }
        if (!float.IsFinite(peak) || peak <= 0)
        {
            throw new InvalidOperationException("The decoded cue is silent or invalid.");
        }
        GD.Print($"Opus round trip: {PacketCount} packets, {packetBytes} encoded bytes, {samples} decoded samples, peak={peak:0.000}, audio driver={AudioServer.GetDriverName()}");
        return new AudioStreamWav { Format = AudioStreamWav.FormatEnum.Format16Bits, MixRate = SampleRate, Data = output };
    }

    private static T CreateExtension<T>(StringName className) where T : GodotObject
    {
        if (!ClassDB.ClassExists(className))
        {
            throw new InvalidOperationException($"{className} is unavailable.");
        }
        using Variant instance = ClassDB.Instantiate(className);
        return instance.AsGodotObject() as T
            ?? throw new InvalidOperationException($"{className} did not create a {typeof(T).Name}.");
    }

    public override void _ExitTree()
    {
        if (_audio != null)
        {
            _audio.Stop();
            _audio.Stream = null;
        }
    }

    public override void _UnhandledKeyInput(InputEvent @event)
    {
        if (@event is InputEventKey { Pressed: true, Keycode: Key.Escape })
        {
            GetTree().Quit();
        }
    }
}
