#nullable enable
using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using Gde.Generated;
using Godot;

namespace Egp.Demo;

public partial class DemoSignalSystems : Node
{
    private const int RelayCount = 3;
    private const float ContactRadius = 3.15f;
    private const int TerrainSeed = 2718;
    private const int SampleRate = 48_000;
    private const int FrameSamples = 960;
    private const int CueFrames = 10;

    private enum GuideMode { Survey, Relay, Return, Docked }

    private readonly Dictionary<int, AudioStreamWav> _cues = new();
    private LimboHSM? _machine;
    private LimboState? _dispatcher;
    private GodotObject? _noise;
    private AudioStreamPlayer? _player;
    private MeshInstance3D? _guideMarker;
    private GuideMode _mode;
    private Vector3 _rover;
    private Vector3 _target;
    private Vector3 _guideGoal;
    private float _guideSpeed;
    private int _lastRecovered;
    private bool _guidePlaced;
    private bool _muted;
    private ulong? _lastCueActivity;

    public Vector3 GuidePosition { get; private set; }

    public bool Muted
    {
        get => _muted;
        set
        {
            _muted = value;
            if (_muted && _player is { Playing: true } player)
            {
                player.Stop();
                _lastCueActivity = Time.GetTicksMsec();
            }
        }
    }

    public override void _Ready()
    {
        _player = new AudioStreamPlayer { Name = "SignalCuePlayer", VolumeDb = -7f };
        AddChild(_player);
        if (GetParent() is Node3D)
        {
            _guideMarker = new MeshInstance3D
            {
                Name = "GuideBeacon",
                Mesh = new SphereMesh { Radius = 0.23f, Height = 0.46f },
                MaterialOverride = new StandardMaterial3D
                {
                    AlbedoColor = new Color("75e8c9"),
                    EmissionEnabled = true,
                    Emission = new Color("75e8c9"),
                },
                Visible = false,
            };
            AddChild(_guideMarker);
        }
        InitializeGuide();
        InitializeTerrain();
    }

    public override void _ExitTree()
    {
        if (_player is { } player)
        {
            player.Stop();
            player.Stream = null;
            if (_lastCueActivity is ulong recent && Time.GetTicksMsec() - recent < 250)
                WaitForCueMix();
        }
        _lastCueActivity = null;
    }

    public override void _Notification(int what)
    {
        if (what != NotificationPredelete)
            return;
        foreach (AudioStreamWav wave in _cues.Values)
            wave.Dispose();
        _noise?.Dispose();
    }

    public void RenderGuide(Vector3 visibleRover, double delta)
    {
        if (!_guidePlaced)
            return;

        Vector3 renderedGoal = _mode is GuideMode.Survey or GuideMode.Return
            ? GuideGoal(_mode, visibleRover)
            : _guideGoal;
        GuidePosition = GuidePosition.Lerp(renderedGoal, 1f - Mathf.Exp(-_guideSpeed * (float)delta));
        if (_guideMarker is { } marker)
        {
            marker.GlobalPosition = GuidePosition;
            marker.Visible = true;
        }
    }

    public string Tick(Vector3 rover, Vector3 target, int recovered)
    {
        _rover = rover;
        _target = target;
        if (!_guidePlaced || recovered < _lastRecovered)
        {
            GuidePosition = rover + new Vector3(-1.3f, 1.6f, 0.9f);
            _guidePlaced = true;
        }
        _lastRecovered = recovered;

        bool inReach = new Vector2(target.X - rover.X, target.Z - rover.Z).LengthSquared()
            <= ContactRadius * ContactRadius;
        GuideMode next = recovered >= RelayCount
            ? (inReach ? GuideMode.Docked : GuideMode.Return)
            : (inReach ? GuideMode.Relay : GuideMode.Survey);
        double delta = GetPhysicsProcessDeltaTime();
        if (_machine is { } machine && _dispatcher is { } dispatcher)
        {
            if (next != _mode)
                dispatcher.Dispatch(StateEvent(next));
            machine.Update(delta);
        }
        else
        {
            _mode = next;
            SetGuideGoal(next);
        }

        return _mode switch
        {
            GuideMode.Relay => "Guide: relay within reach",
            GuideMode.Return => "Guide: all cores secured. Return to base.",
            GuideMode.Docked => "Guide: landing pad reached",
            _ => "Guide: tracing the next relay signal",
        };
    }

    public void PlayCue(int cue)
    {
        if (_muted || _player is null)
            return;

        int index = Math.Clamp(cue, 0, 3);
        if (!_cues.TryGetValue(index, out var wave))
        {
            float[] pcm = Synthesize(index);
            float[] playback = TryOpusRoundTrip(pcm) ?? pcm;
            wave = CreateWave(playback);
            _cues.Add(index, wave);
        }

        _player.Stop();
        _player.Stream = wave;
        _player.Play();
        _lastCueActivity = Time.GetTicksMsec();
    }

    private static void WaitForCueMix()
    {
        // Stop queues removal for the mixer. The engine can exit before that callback runs.
        ulong stoppedAt = Time.GetTicksUsec();
        const ulong maximumWaitUsec = 80_000;
        do
        {
            double sinceMixUsec = AudioServer.GetTimeSinceLastMix() * 1_000_000.0;
            ulong now = Time.GetTicksUsec();
            if (now - stoppedAt >= maximumWaitUsec || now - sinceMixUsec > stoppedAt + 1_000)
                return;
            OS.DelayMsec(1);
        } while (true);
    }

    public float SampleTerrain(float x, float z)
    {
        if (!float.IsFinite(x) || !float.IsFinite(z))
            return 0f;

        if (_noise is { } noise)
        {
            using Variant nativeSample = noise.Call("get_noise_2d", x, z, TerrainSeed);
            float sample = nativeSample.AsSingle();
            if (float.IsFinite(sample))
                return Mathf.Clamp(sample, -1f, 1f);
        }

        return 0.48f * Mathf.Sin(x * 0.24f) * Mathf.Cos(z * 0.21f)
            + 0.24f * Mathf.Sin(x * 0.13f + z * 0.13f);
    }

    private void InitializeGuide()
    {
        if (!ClassDB.ClassExists("LimboHSM") || !ClassDB.ClassExists("LimboState"))
            return;

        var machine = new LimboHSM { UpdateMode = (long)LimboHSM.Enums.UpdateMode.MANUAL };
        var machineNode = (Node)machine.Native;
        machineNode.Name = "GuideHsm";
        GuideMode[] modes = Enum.GetValues<GuideMode>();
        var states = new LimboState[modes.Length];
        foreach (GuideMode mode in modes)
        {
            var state = new LimboState();
            var node = (Node)state.Native;
            node.Name = mode.ToString();
            machineNode.AddChild(node);
            state.OnEntered(() => _mode = mode);
            state.OnUpdated(_ => SetGuideGoal(mode));
            states[(int)mode] = state;
        }

        foreach (GuideMode from in modes)
        foreach (GuideMode to in modes)
        {
            if (from != to)
                machine.AddTransition(states[(int)from], states[(int)to], StateEvent(to), default);
        }

        machine.SetInitialState(states[(int)GuideMode.Survey]);
        AddChild(machineNode);
        machine.Initialize(this);
        machine.SetActive(true);
        _machine = machine;
        _dispatcher = new LimboState(machineNode);
    }

    private static string StateEvent(GuideMode mode) => mode switch
    {
        GuideMode.Relay => "relay",
        GuideMode.Return => "return_to_base",
        GuideMode.Docked => "dock",
        _ => "survey",
    };

    private void SetGuideGoal(GuideMode mode)
    {
        _guideGoal = GuideGoal(mode, _rover);
        _guideSpeed = mode == GuideMode.Docked ? 4f : 14f;
    }

    private Vector3 GuideGoal(GuideMode mode, Vector3 rover) => mode switch
    {
        GuideMode.Relay => _target + new Vector3(0f, 1.9f, 0f),
        GuideMode.Return => rover.Lerp(_target, 0.20f) + Vector3.Up * 1.8f,
        GuideMode.Docked => _target + new Vector3(-1.3f, 1.2f, 0.9f),
        _ => rover.Lerp(_target, 0.12f) + Vector3.Up * 1.6f,
    };

    private void InitializeTerrain()
    {
        if (!ClassDB.ClassExists("FastNoise2Generator") ||
            ClassDB.Instantiate("FastNoise2Generator").AsGodotObject() is not GodotObject noise)
            return;

        const int simplex = 0;
        using Variant result = noise.Call("create_basic", simplex, TerrainSeed, 0.08);
        if ((Error)result.AsInt32() == Error.Ok)
            _noise = noise;
        else
            noise.Dispose();
    }

    private static float[] Synthesize(int cue)
    {
        var pcm = new float[CueFrames * FrameSamples];
        float[] notes = cue switch
        {
            0 => [523.25f, 659.25f, 783.99f],
            1 => [392f, 523.25f, 659.25f],
            2 => [493.88f, 587.33f, 880f],
            _ => [659.25f, 783.99f, 1046.5f],
        };

        for (int i = 0; i < pcm.Length; i++)
        {
            double time = i / (double)SampleRate;
            double progress = i * notes.Length / (double)pcm.Length;
            int note = (int)progress;
            double envelope = Math.Sin(Math.PI * (progress - note));
            double angle = Math.Tau * notes[note] * time;
            pcm[i] = (float)(0.24 * envelope * (Math.Sin(angle) + 0.22 * Math.Sin(2 * angle)));
        }
        return pcm;
    }

    private float[]? TryOpusRoundTrip(float[] pcm)
    {
        if (!ClassDB.ClassExists("OpusEncoderStream") || !ClassDB.ClassExists("OpusDecoderStream"))
            return null;

        using var encoder = new Gde.OpusEncoderStream();
        using var decoder = new Gde.OpusDecoderStream();
        try
        {
            encoder.Setup(SampleRate, 1, Gde.OpusApplication.Audio, FrameSamples);
            decoder.Setup(SampleRate, 1);
        }
        catch (InvalidOperationException)
        {
            return null;
        }

        encoder.Bitrate = 32_000;
        var output = new float[pcm.Length];
        var frame = new float[FrameSamples];
        for (int offset = 0; offset < pcm.Length; offset += FrameSamples)
        {
            Array.Copy(pcm, offset, frame, 0, FrameSamples);
            byte[] packet = encoder.EncodeFloat(frame);
            if (packet.Length == 0)
                return null;
            float[] decoded = decoder.DecodeFloat(packet);
            if (decoded.Length != FrameSamples)
                return null;
            foreach (float sample in decoded)
            {
                if (!float.IsFinite(sample))
                    return null;
            }
            decoded.CopyTo(output, offset);
        }

        return output;
    }

    private static AudioStreamWav CreateWave(float[] pcm)
    {
        var data = new byte[pcm.Length * sizeof(short)];
        for (int i = 0; i < pcm.Length; i++)
        {
            float sample = Mathf.Clamp(pcm[i], -1f, 1f);
            BinaryPrimitives.WriteInt16LittleEndian(data.AsSpan(i * sizeof(short), sizeof(short)),
                (short)(sample * short.MaxValue));
        }

        return new AudioStreamWav { Format = AudioStreamWav.FormatEnum.Format16Bits, MixRate = SampleRate, Data = data };
    }
}
