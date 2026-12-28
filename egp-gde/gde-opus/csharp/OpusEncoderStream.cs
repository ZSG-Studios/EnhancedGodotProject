// C# wrapper for the gde_opus GDExtension (OpusEncoderStream).
using Godot;
using System;

namespace Gde
{
    /// <summary>Coding mode of an <see cref="OpusEncoderStream"/>.</summary>
    public enum OpusApplication
    {
        /// <summary>Best for voice; the usual choice for in-game chat.</summary>
        Voip = 2048,
        /// <summary>Balanced for music and mixed content.</summary>
        Audio = 2049,
        /// <summary>Lowest delay; disables speech-optimized modes.</summary>
        RestrictedLowDelay = 2051,
    }

    /// <summary>Maximum audio bandwidth. Values are the libopus constants, so they can be compared with raw library values.</summary>
    public enum OpusBandwidth
    {
        Auto = -1000,
        Narrowband = 1101,
        Mediumband = 1102,
        Wideband = 1103,
        Superwideband = 1104,
        Fullband = 1105,
    }

    /// <summary>Content hint for the encoder.</summary>
    public enum OpusSignal
    {
        Auto = -1000,
        Voice = 3001,
        Music = 3002,
    }

    /// <summary>Encodes PCM frames to Opus packets for low-latency voice.</summary>
    /// <remarks>
    /// Feed whole frames of <see cref="FrameSize"/> samples per channel (480 samples = 10 ms at 48 kHz) and send the
    /// returned packets to an <see cref="OpusDecoderStream"/> in order. Before <see cref="Setup"/>, the encoder
    /// reports zero for numeric settings, false for flags and Auto for bandwidth and signal. Apply settings after setup.
    /// </remarks>
    public sealed class OpusEncoderStream : GdeObject
    {
        private const string ClassName = "OpusEncoderStream";

        public OpusEncoderStream() : base(ClassName) { }

        /// <summary>Creates the encoder. Call this first.</summary>
        /// <exception cref="InvalidOperationException">The library rejected the parameters.</exception>
        public void Setup(int sampleRate, int channels, OpusApplication application, int frameSize) =>
            ThrowIfError(Call("setup", sampleRate, channels, (int)application, frameSize), "setup");

        /// <summary>Sample rate in Hz (8000, 12000, 16000, 24000 or 48000).</summary>
        public int SampleRate => Get<int>("sample_rate");

        /// <summary>Channel count, 1 or 2.</summary>
        public int Channels => Get<int>("channels");

        /// <summary>Samples per channel that <see cref="EncodeFloat"/> expects per call.</summary>
        public int FrameSize => Get<int>("frame_size");

        /// <summary>Target bitrate in bits per second. Use <c>-1000</c> (OPUS_AUTO) or <c>-1</c> (OPUS_BITRATE_MAX) for the library defaults.</summary>
        public int Bitrate { get => Get<int>("bitrate"); set => Set("bitrate", value); }

        /// <summary>Reads the active passband or sets a passband override for subsequent packets.</summary>
        public OpusBandwidth Bandwidth { get => (OpusBandwidth)Get<int>("bandwidth"); set => Set("bandwidth", (int)value); }

        /// <summary>Encoder complexity, 0 to 10.</summary>
        public int Complexity { get => Get<int>("complexity"); set => Set("complexity", value); }

        /// <summary>Enables variable bitrate.</summary>
        public bool Vbr { get => Get<bool>("vbr"); set => Set("vbr", value); }

        /// <summary>Enables in-band forward error correction for <see cref="OpusDecoderStream.DecodeFec"/>.</summary>
        public bool InbandFec { get => Get<bool>("inband_fec"); set => Set("inband_fec", value); }

        /// <summary>Expected packet loss in percent, 0 to 100.</summary>
        public int PacketLossPercent { get => Get<int>("packet_loss_percent"); set => Set("packet_loss_percent", value); }

        /// <summary>Content hint.</summary>
        public OpusSignal Signal { get => (OpusSignal)Get<int>("signal"); set => Set("signal", (int)value); }

        /// <summary>Encodes one frame of interleaved float samples (-1..1).</summary>
        /// <returns>The encoded packet, or an empty array on error.</returns>
        public byte[] EncodeFloat(float[] pcmInterleaved)
        {
            using Variant input = Variant.CreateFrom(pcmInterleaved);
            using Variant output = Call("encode_float", input);
            return output.AsByteArray();
        }
    }
}
