using Godot;
using Gde;
using Gde.JoltLN;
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
        CheckJoltPhysics();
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

    private void CheckJoltPhysics()
    {
        var api2D = JoltLNRollbackApi.GetInstance();
        var api3D = JoltLNRollbackApi.GetInstance(is3D: true);
        Check("Jolt 2D rollback binding is available", api2D?.IsAvailable == true);
        Check("Jolt 3D rollback binding is available", api3D?.IsAvailable == true);
        if (api2D == null || api3D == null)
            return;

        var jolt2D = Engine.GetSingleton("JoltPhysicsServer2D");
        var jolt3D = Engine.GetSingleton("JoltPhysicsServer3D");
        Rid space2D = PhysicsServer2D.SpaceCreate();
        Rid body2D = PhysicsServer2D.BodyCreate();
        Rid space3D = PhysicsServer3D.SpaceCreate();
        Rid body3D = PhysicsServer3D.BodyCreate();
        using var shape2D = new RectangleShape2D { Size = new Vector2(2, 2) };
        using var shape3D = new SphereShape3D { Radius = 0.5f };
        try
        {
            PhysicsServer2D.BodyAddShape(body2D, shape2D.GetRid());
            PhysicsServer3D.BodyAddShape(body3D, shape3D.GetRid());
            PhysicsServer2D.BodySetSpace(body2D, space2D);
            PhysicsServer3D.BodySetSpace(body3D, space3D);
            jolt2D.Call("body_set_user_data", body2D, "2D probe");
            jolt3D.Call("body_set_user_data", body3D, "3D probe");
            Check("Jolt 2D body space and user data round-trip",
                PhysicsServer2D.BodyGetSpace(body2D) == space2D &&
                jolt2D.Call("body_get_user_data", body2D).AsString() == "2D probe");
            Check("Jolt 3D body space and user data round-trip",
                PhysicsServer3D.BodyGetSpace(body3D) == space3D &&
                jolt3D.Call("body_get_user_data", body3D).AsString() == "3D probe");

            byte[] image2D = api2D.SpaceSnapshot(space2D);
            byte[] image3D = api3D.SpaceSnapshot(space3D);
            Check("Jolt 2D snapshot marshals and restores",
                image2D.Length > 0 && api2D.SpaceRestore(space2D, image2D));
            Check("Jolt 3D snapshot marshals and restores",
                image3D.Length > 0 && api3D.SpaceRestore(space3D, image3D));
        }
        finally
        {
            PhysicsServer2D.FreeRid(body2D);
            PhysicsServer2D.FreeRid(space2D);
            PhysicsServer3D.FreeRid(body3D);
            PhysicsServer3D.FreeRid(space3D);
        }
    }
}
