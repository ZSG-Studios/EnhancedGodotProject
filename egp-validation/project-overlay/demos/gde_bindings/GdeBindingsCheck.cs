using Godot;
using Gde;
using System;
using System.Collections.Generic;

// Exercises the C# wrappers of the gde_* extensions and prints one PASS/FAIL line per check.
// Run headless:
//   egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe --headless --path egp-project res://demos/gde_bindings/gde_bindings_check.tscn
public partial class GdeBindingsCheck : Node
{
    private int _failures;
    private OpusBandwidth _bandwidthBeforeEncoding;

    private OpusBandwidth BandwidthBeforeEncoding { get => _bandwidthBeforeEncoding; set => _bandwidthBeforeEncoding = value; }

    public override void _Ready()
    {
        CheckGlaze();
        CheckFastNoise2();
        CheckOpus();
        CheckGpui();
        CheckBoxPhysics();
        GD.Print($"GdeBindingsCheck: {(_failures == 0 ? "PASSED" : "FAILED")} ({_failures} failure(s))");
        GetTree().Quit(_failures == 0 ? 0 : 1);
    }

    private void Check(string name, bool ok, string detail = "")
    {
        if (!ok)
        {
            _failures++;
        }
        GD.Print($"[{(ok ? "PASS" : "FAIL")}] {name} {detail}");
    }

    private void CheckGlaze()
    {
        var value = new Godot.Collections.Dictionary
        {
            ["name"] = "glaze",
            ["count"] = 42,
            ["ratio"] = 0.5,
            ["ok"] = true,
            ["tags"] = new Godot.Collections.Array<string> { "a", "b" },
        };
        string json = GlazeJSON.Stringify(value);
        Check("GlazeJSON.Stringify minified", json.Contains("\"count\":42") && json.Contains("\"name\":\"glaze\""), json);
        Check("GlazeJSON.Stringify prettified", GlazeJSON.Stringify(value, prettify: true).Contains("\n"));

        Godot.Collections.Dictionary back = GlazeJSON.Parse(json).AsGodotDictionary();
        Check("GlazeJSON.Parse round trip",
            back["count"].AsInt32() == 42 && back["ratio"].AsDouble() == 0.5 && back["ok"].AsBool()
            && back["tags"].AsGodotArray<string>().Count == 2);

        Check("GlazeJSON.Validate rejects bad JSON", !GlazeJSON.Validate("{\"a\":}"));

        bool threw = false;
        try
        {
            GlazeJSON.Parse("{\"a\":}");
        }
        catch (FormatException)
        {
            threw = true;
        }
        Check("GlazeJSON.Parse throws FormatException", threw);
    }

    private void CheckFastNoise2()
    {
        using var noise = new FastNoise2Generator();
        noise.CreateBasic(FastNoise2BasicType.Simplex, seed: 1337, frequency: 0.01f);
        float a = noise.GetNoise2d(1.5f, 2.5f, 1337);
        float b = noise.GetNoise2d(1.5f, 2.5f, 1337);
        float c = noise.GetNoise3d(1.5f, 2.5f, 3.5f, 1337);
        float d = noise.GetNoise4d(1.5f, 2.5f, 3.5f, 4.5f, 1337);

        float[] grid = noise.SampleGrid2d(64, 32, 0, 0, 0.05f, 0.05f, 1337);
        float[] volume = noise.SampleGrid3d(8, 8, 8, 0, 0, 0, 0.1f, 0.1f, 0.1f, 1337);
        float[] tile = noise.SampleTileable2d(16, 16, 1f / 16f, 1f / 16f, 1337);

        var positions = new[] { new Vector2(0, 0), new Vector2(1, 1) };
        float[] atPositions = noise.SamplePositions2d(positions, 1337);

        Check("FastNoise2Generator.GetNoise2d deterministic", a == b && a != 0f, $"value={a}");
        Check("FastNoise2Generator.GetNoise3d", c != 0f && MathF.Abs(c) <= 1f);
        Check("FastNoise2Generator.GetNoise4d", d != 0f && MathF.Abs(d) <= 1f);
        Check("FastNoise2Generator.SampleGrid2d size", grid.Length == 64 * 32);
        Check("FastNoise2Generator.SampleGrid3d size", volume.Length == 8 * 8 * 8);
        Check("FastNoise2Generator.SampleTileable2d size", tile.Length == 16 * 16);
        Check("FastNoise2Generator.SamplePositions2d size", atPositions.Length == 2);
        Check("FastNoise2Generator.OutputMin <= OutputMax", noise.OutputMin <= noise.OutputMax,
            $"min={noise.OutputMin} max={noise.OutputMax}");
        Check("FastNoise2Generator.SimdLevel", noise.SimdLevel.Length > 0, noise.SimdLevel);
    }

    private void CheckOpus()
    {
        const int sampleRate = 48000;
        const int channels = 1;
        const int frameSize = 480; // 10 ms

        using var encoder = new OpusEncoderStream();
        encoder.Setup(sampleRate, channels, OpusApplication.Voip, frameSize);
        encoder.Bitrate = 24000;
        encoder.InbandFec = true;
        encoder.PacketLossPercent = 10;
        encoder.Signal = OpusSignal.Voice;
        encoder.Bandwidth = OpusBandwidth.Fullband;
        // libopus reports the bandwidth it actually applied, which narrows once encoding starts; check the setting now.
        BandwidthBeforeEncoding = encoder.Bandwidth;

        using var decoder = new OpusDecoderStream();
        decoder.Setup(sampleRate, channels);

        var frame = new float[frameSize * channels];
        int packets = 0;
        float peak = 0f;
        var probe = Array.Empty<byte>();
        for (int f = 0; f < 6; f++)
        {
            for (int i = 0; i < frameSize; i++)
            {
                frame[i] = MathF.Sin(2f * MathF.PI * 440f * (f * frameSize + i) / sampleRate);
            }
            probe = encoder.EncodeFloat(frame);
            if (probe.Length == 0)
            {
                continue;
            }
            packets++;
            float[] pcm = decoder.DecodeFloat(probe);
            foreach (float sample in pcm)
            {
                peak = MathF.Max(peak, MathF.Abs(sample));
            }
        }

        float[] lost = decoder.DecodeLost(frameSize);

        Check("OpusEncoderStream properties",
            encoder.SampleRate == sampleRate && encoder.Channels == channels && encoder.FrameSize == frameSize
            && encoder.Bitrate == 24000 && encoder.InbandFec && encoder.PacketLossPercent == 10
            && encoder.Signal == OpusSignal.Voice && BandwidthBeforeEncoding == OpusBandwidth.Fullband,
            $"rate={encoder.SampleRate} ch={encoder.Channels} frame={encoder.FrameSize} bitrate={encoder.Bitrate} fec={encoder.InbandFec} loss={encoder.PacketLossPercent} signal={encoder.Signal} bw={BandwidthBeforeEncoding}");
        Check("OpusEncoderStream.EncodeFloat produced packets", packets == 6);
        Check("OpusDecoderStream.DecodeFloat audible", peak > 0.01f, $"peak={peak:F3}");
        Check("OpusDecoderStream.DecodeLost (PLC)", lost.Length == frameSize, $"length={lost.Length}");
        Check("OpusDecoderStream.LastPacketDuration", decoder.LastPacketDuration == frameSize);
        Check("OpusCodec.PacketSamples", OpusCodec.PacketSamples(probe, sampleRate) == frameSize);
        Check("OpusCodec.PacketChannels", OpusCodec.PacketChannels(probe) == channels);
        Check("OpusCodec.ErrorString", OpusCodec.ErrorString(0) == "success", OpusCodec.ErrorString(0));
    }

    private void CheckGpui()
    {
        var view = new GpuiView();
        bool isControl = view.NativeNode is Control;
        Check("GpuiView node is a Control", isControl);
        // Opening needs a real window, which a headless run does not have.
        Check("GpuiView.IsOpen before open", !view.IsOpen);
        view.NativeNode.Free();
    }

    private void CheckBoxPhysics()
    {
        // Box3D native API: library info, a world with a body, id round trips, the dynamic tree
        using (var box3d = new Box3DNative())
        {
            Check("Box3DNative.GetVersion", box3d.GetVersion().ContainsKey("major"));
            long world = box3d.CreateWorld(box3d.DefaultWorldDef());
            Check("Box3DNative.CreateWorld", world != 0 && box3d.WorldIsValid(world));
            long body = box3d.CreateBody(world, box3d.DefaultBodyDef());
            Check("Box3DNative.CreateBody", body != 0 && box3d.BodyIsValid(body));
            box3d.BodySetName(body, "probe");
            Check("Box3DNative.BodySetName / BodyGetName", box3d.BodyGetName(body) == "probe");
            Check("Box3DNative.WorldIdFromRid on a dead RID", box3d.WorldIdFromRid(new Rid()) == 0);
            box3d.DestroyBody(body);
            Check("Box3DNative.DestroyBody", !box3d.BodyIsValid(body));
            box3d.DestroyWorld(world);
            Check("Box3DNative.DestroyWorld", !box3d.WorldIsValid(world));
        }

        using (var tree = new Box3DDynamicTree())
        {
            Check("Box3DDynamicTree.Create", tree.Create(16) && tree.IsValid);
            int proxy = tree.CreateProxy(new Aabb(new Vector3(-1, -1, -1), new Vector3(1, 1, 1)), 1, 100);
            Godot.Collections.Dictionary query = tree.Query(new Aabb(new Vector3(-2, -2, -2), new Vector3(2, 2, 2)), ~0L, false, 8);
            Check("Box3DDynamicTree.Query finds the proxy", query["hits"].AsGodotArray<Godot.Collections.Dictionary>().Count == 1);
            tree.Destroy();
        }

        using (var replay = new Box3DReplayPlayer())
        {
            Check("Box3DReplayPlayer rejects empty data", !replay.Create(Array.Empty<byte>()) && !replay.IsValid);
        }

        // Box2D native API: library info and a world with a body
        using (var box2d = new Box2DNative())
        {
            Check("Box2DNative.GetVersion", box2d.GetVersion().ContainsKey("major"));
            long world = box2d.WorldCreate(box2d.DefaultWorldDef());
            Check("Box2DNative.WorldCreate", world != 0 && box2d.WorldIsValid(world));
            long body = box2d.BodyCreate(world, box2d.DefaultBodyDef());
            Check("Box2DNative.BodyCreate", body != 0 && box2d.BodyIsValid(body));
            box2d.BodySetName(body, "probe");
            Check("Box2DNative.BodySetName / BodyGetName", box2d.BodyGetName(body) == "probe");
            box2d.BodyDestroy(body);
            box2d.WorldDestroy(world);
        }
    }
}
