#nullable enable
using System;
using System.Linq;
using Godot;
using Gde.Generated;
using Gde.LimboAI;
using Codec = Gde.OpusCodec;

namespace EGP.Tests;

public static class GameplayLibraries
{
    public static string[] ScenarioIds => ["limboai", "opus", "glaze", "fastnoise2", "gpui"];

    public static bool IsOptional(string scenario) => scenario is "glaze" or "fastnoise2" or "gpui";

    public static bool IsAvailable(string scenario) => scenario switch
    {
        "limboai" => Engine.HasSingleton("LimboUtility") && ClassDB.ClassExists("LimboHSM"),
        "opus" => ClassDB.ClassExists("OpusEncoderStream") && ClassDB.ClassExists("OpusDecoderStream") &&
            ClassDB.ClassExists("OpusCodec"),
        "glaze" => ClassDB.ClassExists("GlazeJSON"),
        "fastnoise2" => ClassDB.ClassExists("FastNoise2Generator"),
        "gpui" => ClassDB.ClassExists("GpuiView"),
        _ => throw new ArgumentOutOfRangeException(nameof(scenario), scenario, "Unknown library scenario."),
    };

    public static string Run(Node host, string scenario, int seed, Action<string, bool> check) =>
        Run(host, scenario, seed, check, null);

    internal static string Run(Node host, string scenario, int seed, Action<string, bool> check,
        Action<float[]>? plot)
    {
        if (!IsAvailable(scenario))
        {
            if (!IsOptional(scenario)) check($"{scenario} required addon is available", false);
            return "unavailable";
        }
        return scenario switch
        {
            "limboai" => Limbo(host, seed, check, plot),
            "opus" => Opus(seed, check, plot),
            "glaze" => Glaze(seed, check),
            "fastnoise2" => Noise(seed, check, plot),
            "gpui" => Gpui(host, seed, check),
            _ => throw new ArgumentOutOfRangeException(nameof(scenario)),
        };
    }

    private static string Limbo(Node host, int seed, Action<string, bool> check, Action<float[]>? plot)
    {
        long behavior = RunBehaviorTree(host, check);
        using var board = new Blackboard().Native;
        var blackboard = new Blackboard(board);
        blackboard.SetVar("ticks", 0);
        var machine = new LimboHSM { UpdateMode = (long)LimboHSM.Enums.UpdateMode.MANUAL };
        var root = (Node)machine.Native;
        var idle = new LimboState();
        var active = new LimboState();
        root.AddChild((Node)idle.Native);
        root.AddChild((Node)active.Native);
        host.AddChild(root);
        try
        {
            int transitions = 0, advances = 0, resets = 0;
            bool allow = false;
            var handler = new LimboState(machine.Native);
            check("limboai transition callback connects",
                machine.ConnectActiveStateChanged((_, _) => transitions++) == Error.Ok);
            active.OnEntered(() => advances++);
            active.OnExited(() => resets++);
            active.OnUpdated(_ => blackboard.SetVar("ticks", blackboard.GetVar("ticks").AsInt32() + 1));
            machine.SetInitialState(idle);
            machine.AddTransition(idle, active, "advance", Callable.From(() => allow));
            machine.AddTransition(active, idle, "reset", default);
            machine.Initialize(host);
            machine.SetActive(true);
            check("limboai guard blocks a state change", !handler.Dispatch("advance") &&
                machine.GetActiveState()?.Native == idle.Native);
            allow = true;
            int rounds = 32 + (seed & 31);
            bool routed = true;
            var samples = new float[rounds * 2];
            for (int i = 0; i < rounds; i++)
            {
                routed &= handler.Dispatch("advance") && machine.GetActiveState()?.Native == active.Native;
                machine.Update(0.125);
                samples[2 * i] = 0.75f;
                routed &= handler.Dispatch("reset") && machine.GetActiveState()?.Native == idle.Native;
                machine.Update(0.125);
                samples[2 * i + 1] = -0.75f;
            }
            machine.SetActive(false);
            int ticks = blackboard.GetVar("ticks").AsInt32();
            check("limboai lifecycle routes every transition exactly once", routed &&
                advances == rounds && resets == rounds && transitions == 2 * rounds + 2);
            check("limboai updates the blackboard only while active", ticks == rounds);
            check("limboai runtime singleton resolves the success state",
                LimboBindings.GetUtility().GetStatusName((long)BT.Enums.Status.SUCCESS) == "SUCCESS");
            plot?.Invoke(samples);
            return $"limboai/{behavior}/{rounds}/{advances}/{resets}/{transitions}/{ticks}";
        }
        finally
        {
            root.Free();
        }
    }

    private static long RunBehaviorTree(Node host, Action<string, bool> check)
    {
        var tree = new BehaviorTree();
        var selector = new BTSelector();
        var fail = new BTFail();
        var wait = new BTWaitTicks { NumTicks = 1 };
        using var treeNative = tree.Native;
        using var selectorNative = selector.Native;
        using var failNative = fail.Native;
        using var waitNative = wait.Native;
        var task = new BTTask(selectorNative);
        task.AddChild(fail);
        task.AddChild(wait);
        tree.SetRootTask(task);

        var player = new BTPlayer { AgentNode = new NodePath(".."), UpdateMode = (long)BTPlayer.Enums.UpdateMode.MANUAL };
        var root = (Node)player.Native;
        try
        {
            player.SetSceneRootHint(host);
            player.SetBehaviorTree(tree);
            int signals = 0;
            long status = -1;
            player.OnUpdated(value => { signals++; status = value; });
            host.AddChild(root);
            player.Update(0.125);
            check("limboai selector falls through to a running child",
                signals == 1 && status == (long)BT.Enums.Status.RUNNING);
            player.Update(0.125);
            check("limboai manual player tick emits terminal success",
                signals == 2 && status == (long)BT.Enums.Status.SUCCESS);
            return status;
        }
        finally
        {
            root.Free();
        }
    }

    private static string Opus(int seed, Action<string, bool> check, Action<float[]>? plot)
    {
        int frames = 8 + (seed & 7);
        int packets = 0, samples = 0;
        float[] preview = [];
        foreach (int rate in new[] { 8000, 12000, 16000, 24000, 48000 })
        foreach (int channels in new[] { 1, 2 })
        foreach (int duration in new[] { 10, 20 })
        {
            int frameSize = rate * duration / 1000;
            using var encoder = new Gde.OpusEncoderStream();
            using var decoder = new Gde.OpusDecoderStream();
            encoder.Setup(rate, channels, Gde.OpusApplication.Audio, frameSize);
            decoder.Setup(rate, channels);
            encoder.Bitrate = channels * 64000;
            encoder.Vbr = false;
            bool output = true, signal = false;
            var pcm = new float[frameSize * channels];
            for (int frame = 0; frame < frames; frame++)
            {
                for (int sample = 0; sample < frameSize; sample++)
                {
                    double time = (frame * frameSize + sample) / (double)rate;
                    pcm[sample * channels] = (float)(0.45 * Math.Sin(Math.Tau * 220 * time));
                    if (channels == 2)
                        pcm[sample * channels + 1] = (float)(0.3 * Math.Sin(Math.Tau * 510 * time));
                }
                byte[] packet = encoder.EncodeFloat(pcm);
                if (packet.Length == 0)
                {
                    output = false;
                    continue;
                }
                preview = decoder.DecodeFloat(packet);
                output &= Codec.PacketSamples(packet, rate) == frameSize &&
                    Codec.PacketChannels(packet) == channels && Codec.PacketBandwidth(packet) > 0 &&
                    decoder.LastPacketDuration == frameSize && preview.Length == pcm.Length &&
                    preview.All(float.IsFinite);
                signal |= preview.Any(value => Math.Abs(value) > 0.05f);
                packets++;
                samples += preview.Length;
            }
            float[] concealed = decoder.DecodeLost(frameSize);
            check($"opus {rate} Hz, {channels} ch, {duration} ms round trip and loss concealment",
                output && signal && concealed.Length == pcm.Length && concealed.All(float.IsFinite));
        }
        check("opus empty packet metadata is rejected", Codec.PacketSamples([], 48000) == 0 &&
            Codec.PacketChannels([]) < 0 && Codec.PacketBandwidth([]) < 0);
        int fecSamples = OpusForwardErrorCorrection(check);
        plot?.Invoke(preview);
        return $"opus/{frames}/{packets}/{samples}/{fecSamples}";
    }

    private static int OpusForwardErrorCorrection(Action<string, bool> check)
    {
        const int rate = 16000, size = 320;
        using var encoder = new Gde.OpusEncoderStream();
        using var recovery = new Gde.OpusDecoderStream();
        using var concealment = new Gde.OpusDecoderStream();
        encoder.Setup(rate, 1, Gde.OpusApplication.Voip, size);
        encoder.Bitrate = 22000;
        encoder.Bandwidth = Gde.OpusBandwidth.Wideband;
        encoder.Signal = Gde.OpusSignal.Voice;
        encoder.InbandFec = true;
        encoder.PacketLossPercent = 30;
        recovery.Setup(rate, 1);
        concealment.Setup(rate, 1);
        var pcm = new float[size];
        var packets = new byte[10][];
        for (int frame = 0; frame < packets.Length; frame++)
        {
            for (int i = 0; i < size; i++)
            {
                double t = (frame * size + i) / (double)rate;
                pcm[i] = (float)(0.4 * Math.Sin(Math.Tau * 220 * t) + 0.08 * Math.Sin(Math.Tau * 660 * t));
            }
            packets[frame] = encoder.EncodeFloat(pcm);
        }
        if (packets.Any(packet => packet.Length == 0))
        {
            check("opus voice settings produce a full loss-recovery stream", false);
            return 0;
        }
        for (int frame = 0; frame < 8; frame++)
        {
            recovery.DecodeFloat(packets[frame]);
            concealment.DecodeFloat(packets[frame]);
        }
        float[] fec = recovery.DecodeFec(packets[9], size);
        float[] plc = concealment.DecodeLost(size);
        check("opus in-band FEC differs from concealment and preserves the current packet",
            fec.Length == size && plc.Length == size && fec.All(float.IsFinite) &&
            fec.Zip(plc).Any(pair => Math.Abs(pair.First - pair.Second) > 0.01f) &&
            recovery.DecodeFloat(packets[9]).Length == size && recovery.LastPacketDuration == size);
        return fec.Length;
    }

    private static string Glaze(int seed, Action<string, bool> check)
    {
#if EGP_OPTIONAL_GLAZE
        var json = new GlazeJSON();
        using var native = json.Native;
        const string invalid = "{\"incomplete\":";
        using Variant rejected = json.Parse(invalid);
        check("glaze reports malformed JSON", rejected.VariantType == Variant.Type.Nil &&
            json.GetLastError().Length > 0 && json.Validate(invalid) != (long)Error.Ok);
        const int count = 512;
        var rows = new Godot.Collections.Array();
        for (int i = 0; i < count; i++)
        {
            rows.Add(new Godot.Collections.Dictionary
            {
                ["id"] = i, ["score"] = (seed & 255) - i,
                ["active"] = i % 2 == 0, ["marker"] = "雪\t\"",
                ["weights"] = new Godot.Collections.Array { i + 0.5, -i, default(Variant) },
            });
        }
        using Variant rowsValue = rows;
        string compact = json.Stringify(rowsValue);
        string pretty = json.Stringify(rowsValue, true);
        long checksum = 0;
        foreach (string encoded in new[] { compact, pretty })
        {
            using Variant parsed = json.Parse(encoded);
            var actual = parsed.AsGodotArray();
            bool values = actual.Count == count;
            long scoreSum = 0;
            for (int i = 0; i < actual.Count; i++)
            {
                var row = actual[i].AsGodotDictionary();
                var weights = row["weights"].AsGodotArray();
                scoreSum += row["score"].AsInt64();
                values &= row["id"].AsInt32() == i && row["score"].AsInt32() == (seed & 255) - i &&
                    row["active"].AsBool() == (i % 2 == 0) && row["marker"].AsString() == "雪\t\"" &&
                    weights.Count == 3 && weights[0].AsDouble() == i + 0.5 &&
                    weights[1].AsInt32() == -i && weights[2].VariantType == Variant.Type.Nil;
            }
            check($"glaze round trips {count} nested records ({encoded.Length} characters)",
                values && json.Validate(encoded) == (long)Error.Ok);
            checksum += scoreSum;
        }
        check("glaze pretty output preserves a separate readable representation",
            pretty.Contains('\n') && pretty.Length > compact.Length);
        return $"glaze/{count}/{checksum}";
#else
        throw new InvalidOperationException("Optional addon unavailable; fixture availability gate must skip before execution.");
#endif
    }

    private static string Noise(int seed, Action<string, bool> check, Action<float[]>? plot)
    {
#if EGP_OPTIONAL_FASTNOISE2
        var noise = new FastNoise2Generator();
        using var native = noise.Native;
        const int width = 97, height = 65, depth = 11;
        int samples = 0;
        check("fastnoise2 unconfigured generator returns no grid", noise.SampleGrid2d(2, 2, 0, 0, 1, 1, seed).Length == 0);
        foreach (var type in Enum.GetValues<FastNoise2Generator.Enums.BasicType>())
        {
            check($"fastnoise2 creates {type}", noise.CreateBasic((long)type, seed, 0.035) == (long)Error.Ok);
            float[] grid = noise.SampleGrid2d(width, height, 4, 7, 1, 1, seed);
            double min = noise.GetOutputMin(), max = noise.GetOutputMax();
            float[] again = noise.SampleGrid2d(width, height, 4, 7, 1, 1, seed);
            float[] alternate = noise.SampleGrid2d(width, height, 4, 7, 1, 1, seed ^ 1337);
            check($"fastnoise2 {type} grid is finite, repeatable, and seed dependent", grid.Length == width * height &&
                grid.All(float.IsFinite) && grid.SequenceEqual(again) && !grid.SequenceEqual(alternate) &&
                Math.Abs(grid.Min() - min) < 1e-5 && Math.Abs(grid.Max() - max) < 1e-5 && max > min);
            Vector2[] points2 = [new(4, 7), new(5, 7), new(4, 8)];
            Vector3[] points3 = [new(4, 7, 3), new(5, 7, 3), new(4, 8, 3)];
            float[] positions2 = noise.SamplePositions2d(points2, seed);
            float[] positions3 = noise.SamplePositions3d(points3, seed);
            float[] grid3 = noise.SampleGrid3d(19, 13, depth, 4, 7, 3, 1, 1, 1, seed);
            float[] tile = noise.SampleTileable2d(31, 23, 1, 1, seed);
            check($"fastnoise2 {type} covers point, position, 3D grid, and tileable APIs",
                positions2.Length == 3 && positions3.Length == 3 && grid3.Length == 19 * 13 * depth &&
                grid3.All(float.IsFinite) && tile.Length == 31 * 23 && tile.All(float.IsFinite) &&
                positions2.Zip(points2).All(p => Math.Abs(p.First - noise.GetNoise2d(p.Second.X, p.Second.Y, seed)) < 1e-5) &&
                positions3.Zip(points3).All(p => Math.Abs(p.First - noise.GetNoise3d(p.Second.X, p.Second.Y, p.Second.Z, seed)) < 1e-5) &&
                double.IsFinite(noise.GetNoise4d(4, 7, 3, 11, seed)));
            samples += grid.Length + grid3.Length + tile.Length + positions2.Length + positions3.Length;
            if (type == FastNoise2Generator.Enums.BasicType.SIMPLEX) plot?.Invoke(grid[..width]);
        }
        // The Mountain Terrain node tree is the same vendor fixture used by native CTest.
        const string mountain = "E@BBZEG@BD8JFgIECArXIzwECiQIw/UoPwkuAAE@BJDQAH@BC@AIEAJBw@ABZEED0KV78YZmZmPwQDmpkZPwsAAIA/HAMAAHBCBA==";
        bool loaded = noise.LoadNodeTree(mountain) == (long)Error.Ok;
        float[] terrain = loaded ? noise.SampleGrid2d(16, 16, 0, 0, 4, 4, seed) : [];
        check("fastnoise2 encoded node tree remains executable", terrain.Length == 256 &&
            terrain.All(float.IsFinite) && terrain.Min() < terrain.Max());
        long invalidTree = noise.LoadNodeTree("");
        long invalidType = noise.CreateBasic(-1, seed, 0.035);
        long invalidFrequency = noise.CreateBasic((long)FastNoise2Generator.Enums.BasicType.SIMPLEX, seed, 0);
        check("fastnoise2 invalid tree, node type and frequency preserve the previous tree",
            loaded && invalidTree == (long)Error.InvalidParameter && invalidType == (long)Error.InvalidParameter &&
            invalidFrequency == (long)Error.InvalidParameter &&
            terrain.SequenceEqual(noise.SampleGrid2d(16, 16, 0, 0, 4, 4, seed)));
        check("fastnoise2 rejects zero, negative and out-of-range grid dimensions",
            noise.SampleGrid2d(0, 16, 0, 0, 1, 1, seed).Length == 0 &&
            noise.SampleGrid3d(2, -1, 2, 0, 0, 0, 1, 1, 1, seed).Length == 0 &&
            noise.SampleTileable2d(65_536, 65_536, 1, 1, seed).Length == 0);
        samples += terrain.Length;
        check("fastnoise2 reports a runtime SIMD level", !string.IsNullOrWhiteSpace(noise.GetSimdLevel()));
        return $"fastnoise2/{samples}";
#else
        throw new InvalidOperationException("Optional addon unavailable; fixture availability gate must skip before execution.");
#endif
    }

    private static string Gpui(Node host, int seed, Action<string, bool> check)
    {
#if EGP_OPTIONAL_GPUI
        int cycles = 16 + (seed & 15), closed = 0, ready = 0;
        bool headless = DisplayServer.GetName().Equals("headless", StringComparison.OrdinalIgnoreCase);
        bool rejected = true;
        for (int i = 0; i < cycles; i++)
        {
            var view = new GpuiView();
            var control = (Control)view.Native;
            host.AddChild(control);
            try
            {
                view.OnGpuiReady(() => ready++);
                if (headless && i == 0)
                    rejected = view.Open() == (long)Error.Unavailable;
                view.Notify();
                view.Close();
                view.Close();
                if (!view.IsOpen()) closed++;
            }
            finally
            {
                control.Free();
            }
        }
        check("gpui unopened hosts support notify, idempotent close, and disposal",
            closed == cycles && ready == 0);
        if (headless) check("gpui rejects native window creation on a headless role", rejected);
        return FormattableString.Invariant($"gpui/{closed}/{ready}");
#else
        throw new InvalidOperationException("Optional addon unavailable; fixture availability gate must skip before execution.");
#endif
    }
}
