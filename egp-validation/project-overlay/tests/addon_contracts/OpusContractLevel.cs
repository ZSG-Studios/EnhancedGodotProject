using System;
using System.Linq;
using System.Threading.Tasks;
using Gde;
using Gde.Tests;
using Godot;

public partial class OpusContractLevel : Node
{
    [Export] public bool VerifyExpectedErrors { get; set; }

    public override void _Ready()
    {
        if (VerifyExpectedErrors)
        {
            EgpTestHarness.Run(this, "opus-errors", context =>
            {
                CheckErrorsAndRecovery(context);
                return Task.CompletedTask;
            });
            return;
        }
        EgpTestHarness.RunReplicated(this, "opus-contracts", context =>
        {
            context.Require(ClassDB.ClassExists("OpusEncoderStream") && ClassDB.ClassExists("OpusDecoderStream") &&
                ClassDB.ClassExists("OpusCodec"), "Opus codec and stream classes are registered");
            CheckControls(context);
            CheckHeaders(context);
            CheckPacketHelperErrors(context);
            return Task.FromResult("opus|controls|nine-durations|toc");
        });
    }

    private static void CheckControls(EgpTestContext context)
    {
        using var encoder = new OpusEncoderStream();
        context.Check("all unconfigured encoder getters return their documented defaults",
            (encoder.Bitrate, encoder.Bandwidth, encoder.Complexity, encoder.Vbr, encoder.InbandFec,
             encoder.PacketLossPercent, encoder.Signal, encoder.SampleRate, encoder.Channels, encoder.FrameSize) ==
            (0, OpusBandwidth.Auto, 0, false, false, 0, OpusSignal.Auto, 0, 0, 0));
        encoder.Setup(48_000, 1, OpusApplication.Audio, 960);
        context.Check("encoder sample_rate, channels and frame_size", encoder.SampleRate == 48_000 &&
            encoder.Channels == 1 && encoder.FrameSize == 960);
        encoder.Bitrate = 32_000;
        context.Check("encoder bitrate setter and getter", encoder.Bitrate == 32_000);
        encoder.Complexity = 3;
        context.Check("encoder complexity setter and getter", encoder.Complexity == 3);
        encoder.Vbr = false;
        bool fixedRate = !encoder.Vbr;
        encoder.Vbr = true;
        context.Check("encoder vbr setter and getter", fixedRate && encoder.Vbr);
        encoder.InbandFec = true;
        bool enabled = encoder.InbandFec;
        encoder.InbandFec = false;
        context.Check("encoder inband_fec setter and getter", enabled && !encoder.InbandFec);
        encoder.PacketLossPercent = 27;
        context.Check("encoder packet_loss_percent setter and getter", encoder.PacketLossPercent == 27);
        encoder.Signal = OpusSignal.Music;
        context.Check("encoder signal setter and getter", encoder.Signal == OpusSignal.Music);
        encoder.Bandwidth = OpusBandwidth.Narrowband;
        byte[] packet = encoder.EncodeFloat(Signal(960, 1));
        context.Check("encoder bandwidth control changes active bandwidth and packet header",
            encoder.Bandwidth == OpusBandwidth.Narrowband &&
            OpusCodec.PacketBandwidth(packet) == (int)OpusBandwidth.Narrowband);
    }

    private static void CheckHeaders(EgpTestContext context)
    {
        const int rate = 48_000;
        using var encoder = new OpusEncoderStream();
        using var decoder = new OpusDecoderStream();
        int[] sizes = [120, 240, 480, 960, 1920, 2880, 3840, 4800, 5760];
        foreach (int size in sizes)
        {
            encoder.Setup(rate, 2, OpusApplication.Audio, size);
            encoder.Bitrate = 128_000;
            decoder.Setup(rate, 2);
            byte[] packet = encoder.EncodeFloat(Signal(size, 2));
            context.Require(packet.Length > 0, $"Opus encodes a {size * 1000.0 / rate:g} ms stereo packet");
            float[] decoded = decoder.DecodeFloat(packet);
            context.Check($"packet TOC and decoder metadata agree for {size} samples per channel",
                (packet[0] & 4) != 0 && OpusCodec.PacketChannels(packet) == 2 &&
                OpusCodec.PacketBandwidth(packet) is >= 1101 and <= 1105 &&
                OpusCodec.PacketSamples(packet, rate) == size && OpusCodec.PacketSamples(packet, 24_000) == size / 2 &&
                decoder.SampleRate == rate && decoder.Channels == 2 && decoder.LastPacketDuration == size &&
                decoded.Length == 2 * size && decoded.All(float.IsFinite));
        }
        encoder.Setup(rate, 1, OpusApplication.RestrictedLowDelay, 120);
        byte[] lowDelay = encoder.EncodeFloat(Signal(120, 1));
        context.Check("restricted low-delay mode produces a 2.5 ms mono packet",
            lowDelay.Length > 0 && (lowDelay[0] & 4) == 0 &&
            OpusCodec.PacketSamples(lowDelay, rate) == 120 && OpusCodec.PacketChannels(lowDelay) == 1);
    }

    private static void CheckErrorsAndRecovery(EgpTestContext context)
    {
        using var encoder = new OpusEncoderStream();
        using var decoder = new OpusDecoderStream();
        encoder.Bitrate = 64_000;
        context.Check("setting bitrate before setup leaves the encoder unconfigured", encoder.Bitrate == 0 && encoder.SampleRate == 0);
        encoder.Setup(48_000, 1, OpusApplication.Audio, 480);
        decoder.Setup(48_000, 1);
        byte[] packet = encoder.EncodeFloat(Signal(480, 1));
        context.Require(packet.Length > 0 && decoder.DecodeFloat(packet).Length == 480, "Opus error fixture starts with a valid frame");

        context.Check("encode_float rejects the wrong number of PCM samples", encoder.EncodeFloat(new float[479]).Length == 0);
        context.Check("decode_float rejects an empty packet and retains the previous duration",
            decoder.DecodeFloat([]).Length == 0 && decoder.LastPacketDuration == 480);
        byte[] missingFrameCount = [0x03];
        context.Check("decode_float rejects a truncated code-3 TOC packet and retains the previous duration",
            OpusCodec.PacketSamples(missingFrameCount, 48_000) == 0 &&
            decoder.DecodeFloat(missingFrameCount).Length == 0 && decoder.LastPacketDuration == 480);
        context.Check("decode_fec rejects nonpositive duration", decoder.DecodeFec(packet, 0).Length == 0);
        context.Check("decode_lost rejects nonpositive duration", decoder.DecodeLost(0).Length == 0);

        context.Check("encoder setup rejects unsupported frame size and clears stream configuration",
            RejectsSetup(() => encoder.Setup(48_000, 1, OpusApplication.Audio, 479)) &&
            encoder.SampleRate == 0 && encoder.Channels == 0 && encoder.FrameSize == 0);
        context.Check("decoder setup rejects unsupported channel count and clears stream configuration",
            RejectsSetup(() => decoder.Setup(48_000, 3)) && decoder.SampleRate == 0 && decoder.Channels == 0);
        encoder.Setup(24_000, 1, OpusApplication.Voip, 480);
        decoder.Setup(24_000, 1);
        context.Check("streams can reinitialize after failed setup",
            decoder.LastPacketDuration == 0 && decoder.DecodeFloat(encoder.EncodeFloat(Signal(480, 1))).Length == 480 &&
            decoder.LastPacketDuration == 480 && decoder.SampleRate == 24_000);
    }

    private static void CheckPacketHelperErrors(EgpTestContext context)
    {
        context.Check("packet_samples returns zero for empty packets and nonpositive rates",
            OpusCodec.PacketSamples([0], 0) == 0 && OpusCodec.PacketSamples([], 48_000) == 0);
        context.Check("packet_bandwidth and packet_channels return OPUS_INVALID_PACKET for empty data",
            OpusCodec.PacketBandwidth([]) == -4 && OpusCodec.PacketChannels([]) == -4);
        context.Check("error_string maps OPUS_INVALID_PACKET to the pinned opus_strerror text",
            OpusCodec.ErrorString(-4) == "corrupted stream");
    }

    private static bool RejectsSetup(Action setup)
    {
        try { setup(); }
        catch (InvalidOperationException error) { return error.Message.Contains("InvalidParameter", StringComparison.Ordinal); }
        return false;
    }

    private static float[] Signal(int samples, int channels)
    {
        var pcm = new float[samples * channels];
        for (int i = 0; i < pcm.Length; i++)
            pcm[i] = (float)(0.25 * Math.Sin(i * 0.07));
        return pcm;
    }
}
