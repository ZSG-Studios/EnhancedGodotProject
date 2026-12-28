// C# wrapper for the gde_opus GDExtension (OpusDecoderStream and OpusCodec).
using Godot;
using System;

namespace Gde
{
    /// <summary>Decodes Opus packets from an <see cref="OpusEncoderStream"/> back to PCM.</summary>
    /// <remarks>Packets must be decoded serially in order; call <see cref="DecodeLost"/> for each missing one.</remarks>
    public sealed class OpusDecoderStream : GdeObject
    {
        private const string ClassName = "OpusDecoderStream";

        public OpusDecoderStream() : base(ClassName) { }

        /// <summary>Creates the decoder. Call this first.</summary>
        /// <exception cref="InvalidOperationException">The library rejected the parameters.</exception>
        public void Setup(int sampleRate, int channels) => ThrowIfError(Call("setup", sampleRate, channels), "setup");

        /// <summary>Sample rate in Hz.</summary>
        public int SampleRate => Get<int>("sample_rate");

        /// <summary>Channel count.</summary>
        public int Channels => Get<int>("channels");

        /// <summary>Samples per channel of the last decoded packet; the duration to pass to <see cref="DecodeLost"/>.</summary>
        public int LastPacketDuration => Get<int>("last_packet_duration");

        /// <summary>Decodes a packet to interleaved float samples.</summary>
        public float[] DecodeFloat(byte[] packet)
        {
            using Variant input = Variant.CreateFrom(packet);
            using Variant output = Call("decode_float", input);
            return output.AsFloat32Array();
        }

        /// <summary>Decodes only the forward-error-correction data embedded in the next packet, for a frame that was lost.</summary>
        public float[] DecodeFec(byte[] packet, int frameSize)
        {
            using Variant input = Variant.CreateFrom(packet);
            using Variant output = Call("decode_fec", input, frameSize);
            return output.AsFloat32Array();
        }

        /// <summary>Conceals a lost packet (packet-loss concealment).</summary>
        public float[] DecodeLost(int frameSize)
        {
            using Variant output = Call("decode_lost", frameSize);
            return output.AsFloat32Array();
        }
    }

    /// <summary>Packet inspection helpers and error text from libopus.</summary>
    public static class OpusCodec
    {
        private const string ClassName = "OpusCodec";

        /// <summary>Samples per channel in the packet at the given sample rate, or 0 if it is invalid.</summary>
        public static int PacketSamples(byte[] packet, int sampleRate)
        {
            using Variant input = Variant.CreateFrom(packet);
            using Variant result = Call("packet_samples", input, sampleRate);
            return result.AsInt32();
        }

        /// <summary>Bandwidth from the packet header as an <see cref="OpusBandwidth"/> value, or -4 for an empty packet.</summary>
        public static int PacketBandwidth(byte[] packet)
        {
            using Variant input = Variant.CreateFrom(packet);
            using Variant result = Call("packet_bandwidth", input);
            return result.AsInt32();
        }

        /// <summary>Channel count from the packet header, or -4 for an empty packet.</summary>
        public static int PacketChannels(byte[] packet)
        {
            using Variant input = Variant.CreateFrom(packet);
            using Variant result = Call("packet_channels", input);
            return result.AsInt32();
        }

        /// <summary>Human readable text for a libopus return code.</summary>
        public static string ErrorString(int error)
        {
            using Variant result = Call("error_string", error);
            return result.AsString();
        }

        private static Variant Call(string method, params Variant[] args)
        {
            if (!ClassDB.ClassExists(ClassName))
            {
                throw new InvalidOperationException($"GDExtension class '{ClassName}' is not available. Is its extension enabled in the project?");
            }
            return ClassDB.Singleton.ClassCallStatic(ClassName, method, args);
        }
    }
}
