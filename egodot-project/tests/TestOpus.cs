using System;
using System.Linq;
using Gde;
using Godot;
using Generated = Gde.Generated;

public partial class TestOpus : Node
{
    private int _checks;
    private int _passed;

    public override void _Ready()
    {
        try
        {
            Check("installed Opus classes are registered",
                ClassDB.CanInstantiate("OpusEncoderStream") && ClassDB.CanInstantiate("OpusDecoderStream") &&
                ClassDB.ClassExists("OpusCodec"));
            RoundTrip(1);
            RoundTrip(2);
            RecoverLostPacket();
            Check("packet helpers report empty packets",
                OpusCodec.PacketSamples([], 48000) == 0 && OpusCodec.PacketChannels([]) == -4 &&
                OpusCodec.PacketBandwidth([]) == -4);
            Check("both bindings expose libopus error text",
                OpusCodec.ErrorString(-4) == "corrupted stream" && Generated.OpusCodec.ErrorString(-4) == "corrupted stream");
        }
        catch (Exception error)
        {
            Check($"Opus smoke completed ({error.Message})", false);
        }
        GD.Print($"[opus] {_passed}/{_checks} passed");
        GetTree().Quit(_passed == _checks ? 0 : 1);
    }

    private void RoundTrip(int channels)
    {
        const int rate = 48000;
        const int size = 480;
        string name = channels == 1 ? "mono" : "stereo";
        using var encoder = new OpusEncoderStream();
        using var decoder = new OpusDecoderStream();
        var generatedEncoder = new Generated.OpusEncoderStream(encoder.Native);
        var generatedDecoder = new Generated.OpusDecoderStream(decoder.Native);
        encoder.Setup(rate, channels, OpusApplication.Audio, size);
        Check($"{name} setup matches the generated C# getters",
            encoder.SampleRate == rate && encoder.Channels == channels && encoder.FrameSize == size &&
            generatedEncoder.GetSampleRate() == rate && generatedEncoder.GetChannels() == channels &&
            generatedEncoder.GetFrameSize() == size &&
            generatedDecoder.Setup(rate, channels) == (long)Error.Ok &&
            decoder.SampleRate == rate && decoder.Channels == channels &&
            generatedDecoder.GetSampleRate() == rate && generatedDecoder.GetChannels() == channels);

        encoder.Bitrate = 88000;
        encoder.Bandwidth = OpusBandwidth.Wideband;
        encoder.Complexity = 6;
        encoder.Vbr = false;
        encoder.InbandFec = true;
        encoder.PacketLossPercent = 15;
        encoder.Signal = OpusSignal.Music;
        Check($"{name} encoder settings round trip through both bindings",
            encoder.Bitrate == 88000 && generatedEncoder.Bitrate == 88000 &&
            encoder.Complexity == 6 && generatedEncoder.Complexity == 6 &&
            !encoder.Vbr && !generatedEncoder.Vbr && encoder.InbandFec && generatedEncoder.InbandFec &&
            encoder.PacketLossPercent == 15 && generatedEncoder.PacketLossPercent == 15 &&
            encoder.Signal == OpusSignal.Music && generatedEncoder.Signal == (long)OpusSignal.Music);

        bool packetHeaders = true;
        bool signedAudio = false;
        bool validPcm = true;
        bool separatesStereo = channels == 1;
        for (int frame = 0; frame < 8; frame++)
        {
            float[] input = Tone(rate, size, channels, frame);
            byte[] packet = frame % 2 == 0 ? encoder.EncodeFloat(input) : generatedEncoder.EncodeFloat(input);
            packetHeaders &= packet.Length > 0 && OpusCodec.PacketSamples(packet, rate) == size &&
                OpusCodec.PacketChannels(packet) == channels && OpusCodec.PacketBandwidth(packet) == (int)OpusBandwidth.Wideband &&
                Generated.OpusCodec.PacketSamples(packet, rate) == size && Generated.OpusCodec.PacketChannels(packet) == channels &&
                Generated.OpusCodec.PacketBandwidth(packet) == (int)OpusBandwidth.Wideband;
            if (packet.Length == 0)
            {
                validPcm = false;
                continue;
            }
            float[] pcm = frame % 2 == 0 ? decoder.DecodeFloat(packet) : generatedDecoder.DecodeFloat(packet);
            validPcm &= IsAudioFrame(pcm, size * channels);
            signedAudio |= pcm.Any(s => s > 0.04f) && pcm.Any(s => s < -0.04f);
            if (channels == 2 && pcm.Length == size * channels)
            {
                separatesStereo |= Enumerable.Range(0, size).Any(i => Math.Abs(pcm[2 * i] - pcm[2 * i + 1]) > 0.08f);
            }
        }
        Check($"{name} encoded packets report the expected channels, duration, and passband",
            packetHeaders && encoder.Bandwidth == OpusBandwidth.Wideband &&
            generatedEncoder.Bandwidth == (long)OpusBandwidth.Wideband);
        Check($"{name} decoding returns finite, non-silent PCM with the expected channels",
            validPcm && signedAudio && separatesStereo);
        Check($"{name} last packet duration is samples per channel",
            decoder.LastPacketDuration == size && generatedDecoder.GetLastPacketDuration() == size);
    }

    private void RecoverLostPacket()
    {
        const int rate = 16000;
        const int size = 320;
        using var encoder = new OpusEncoderStream();
        using var fec = new OpusDecoderStream();
        using var plc = new OpusDecoderStream();
        encoder.Setup(rate, 1, OpusApplication.Voip, size);
        encoder.Bitrate = 22000;
        encoder.Bandwidth = OpusBandwidth.Wideband;
        encoder.Signal = OpusSignal.Voice;
        encoder.InbandFec = true;
        encoder.PacketLossPercent = 30;
        fec.Setup(rate, 1);
        plc.Setup(rate, 1);
        var generatedFec = new Generated.OpusDecoderStream(fec.Native);
        var generatedPlc = new Generated.OpusDecoderStream(plc.Native);
        byte[][] packets = Enumerable.Range(0, 12)
            .Select(frame => encoder.EncodeFloat(Tone(rate, size, 1, frame))).ToArray();
        for (int frame = 0; frame < 8; frame++)
        {
            fec.DecodeFloat(packets[frame]);
            plc.DecodeFloat(packets[frame]);
        }
        float[] concealed = plc.DecodeLost(size);
        float[] recovered = fec.DecodeFec(packets[9], size);
        Check("packet-loss concealment returns a finite frame and updates duration",
            IsAudioFrame(concealed, size) && concealed.Any(s => Math.Abs(s) > 0.01f) && plc.LastPacketDuration == size);
        Check("in-band FEC recovers different audio from packet-loss concealment",
            IsAudioFrame(recovered, size) && recovered.Zip(concealed).Any(pair => Math.Abs(pair.First - pair.Second) > 0.01f) &&
            fec.LastPacketDuration == size);
        Check("the decoder can still consume the packet used for FEC",
            IsAudioFrame(fec.DecodeFloat(packets[9]), size) && IsAudioFrame(generatedFec.DecodeFloat(packets[10]), size));
        Check("generated decoder exposes both recovery calls",
            IsAudioFrame(generatedPlc.DecodeLost(size), size) && IsAudioFrame(generatedFec.DecodeFec(packets[11], size), size));
    }

    private static bool IsAudioFrame(float[] pcm, int samples) => pcm.Length == samples && pcm.All(float.IsFinite);

    private static float[] Tone(int rate, int size, int channels, int frame)
    {
        var input = new float[size * channels];
        for (int i = 0; i < size; i++)
        {
            double time = (frame * size + i) / (double)rate;
            input[i * channels] = (float)(0.4 * Math.Sin(Math.Tau * 220 * time) + 0.08 * Math.Sin(Math.Tau * 660 * time));
            if (channels == 2)
            {
                input[i * channels + 1] = (float)(0.3 * Math.Sin(Math.Tau * 510 * time));
            }
        }
        return input;
    }

    private void Check(string name, bool passed)
    {
        _checks++;
        if (passed) _passed++;
        GD.Print($"{(passed ? "PASS" : "FAIL")} {name}");
    }
}
