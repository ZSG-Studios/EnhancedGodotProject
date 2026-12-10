// Wire format for the boxln shim. Everything is little-endian and written with plain .NET IO so the
// same bytes can be read on any peer and by a dedicated server without Godot.
using System;
using System.Buffers.Binary;
using System.IO;
using System.Runtime.InteropServices;

namespace Gde.BoxLN
{
    /// <summary>One rigid body's simulation state at one tick. Works for 2D (X, Y used) and 3D.</summary>
    public struct BoxLNBodyState
    {
        public uint NetId;
        public float PosX, PosY, PosZ;
        public float RotX, RotY, RotZ, RotW;
        public float VelX, VelY, VelZ;
        public float AngVelX, AngVelY, AngVelZ;

        public const int Size = 4 + 3 * 4 + 4 * 4 + 3 * 4 + 3 * 4;

        public void Write(BinaryWriter writer)
        {
            writer.Write(NetId);
            writer.Write(PosX); writer.Write(PosY); writer.Write(PosZ);
            writer.Write(RotX); writer.Write(RotY); writer.Write(RotZ); writer.Write(RotW);
            writer.Write(VelX); writer.Write(VelY); writer.Write(VelZ);
            writer.Write(AngVelX); writer.Write(AngVelY); writer.Write(AngVelZ);
        }

        public static BoxLNBodyState Read(BinaryReader reader)
        {
            BoxLNBodyState state;
            state.NetId = reader.ReadUInt32();
            state.PosX = reader.ReadSingle(); state.PosY = reader.ReadSingle(); state.PosZ = reader.ReadSingle();
            state.RotX = reader.ReadSingle(); state.RotY = reader.ReadSingle(); state.RotZ = reader.ReadSingle(); state.RotW = reader.ReadSingle();
            state.VelX = reader.ReadSingle(); state.VelY = reader.ReadSingle(); state.VelZ = reader.ReadSingle();
            state.AngVelX = reader.ReadSingle(); state.AngVelY = reader.ReadSingle(); state.AngVelZ = reader.ReadSingle();
            return state;
        }
    }

    /// <summary>The message kinds the shim puts on the wire.</summary>
    public enum BoxLNMessageType : byte
    {
        /// <summary>Client to server: inputs for a range of ticks.</summary>
        Inputs = 1,
        /// <summary>Server to client: authoritative body states at a tick.</summary>
        States = 2,
    }

    /// <summary>Header in front of every shim message.</summary>
    public static class BoxLNMessage
    {
        /// <summary>One type byte plus the four-byte tick.</summary>
        public const int HeaderSize = 5;

        /// <summary>Writes a message header and returns the stream positioned at its payload.</summary>
        public static BinaryWriter Begin(MemoryStream stream, BoxLNMessageType type, uint tick)
        {
            BinaryWriter writer = new BinaryWriter(stream, System.Text.Encoding.UTF8, leaveOpen: true);
            writer.Write((byte)type);
            writer.Write(tick);
            return writer;
        }

        /// <summary>Reads a message header from a payload.</summary>
        public static bool TryReadHeader(byte[] payload, int offset, int length, out BoxLNMessageType type, out uint tick, out int payloadOffset)
        {
            type = default;
            tick = 0;
            payloadOffset = 0;
            if (payload == null || offset < 0 || length < HeaderSize ||
                offset > payload.Length || length > payload.Length - offset)
            {
                return false;
            }
            byte raw = payload[offset];
            if (raw != (byte)BoxLNMessageType.Inputs && raw != (byte)BoxLNMessageType.States)
            {
                return false;
            }
            type = (BoxLNMessageType)raw;
            tick = BinaryPrimitives.ReadUInt32LittleEndian(payload.AsSpan(offset + 1, sizeof(uint)));
            payloadOffset = offset + HeaderSize;
            return true;
        }
    }

    /// <summary>Encodes and decodes a server's body-state batch for one tick.</summary>
    public static class BoxLNStateBatch
    {
        /// <summary>Payload: tick, count, then that many <see cref="BoxLNBodyState"/> values.</summary>
        public static byte[] Encode(uint tick, ReadOnlySpan<BoxLNBodyState> states)
        {
            using MemoryStream stream = new MemoryStream(BoxLNMessage.HeaderSize + 4 + states.Length * BoxLNBodyState.Size);
            using BinaryWriter writer = BoxLNMessage.Begin(stream, BoxLNMessageType.States, tick);
            writer.Write(states.Length);
            foreach (BoxLNBodyState state in states)
            {
                state.Write(writer);
            }
            writer.Flush();
            return stream.ToArray();
        }

        /// <summary>Decodes a batch. Returns false for a truncated or wrongly typed payload.</summary>
        public static bool TryDecode(byte[] payload, int offset, int length, out uint tick, out BoxLNBodyState[] states)
        {
            tick = 0;
            states = Array.Empty<BoxLNBodyState>();
            if (!BoxLNMessage.TryReadHeader(payload, offset, length, out BoxLNMessageType type, out tick, out int payloadOffset) ||
                type != BoxLNMessageType.States)
            {
                return false;
            }
            using MemoryStream stream = new MemoryStream(payload, payloadOffset, length - (payloadOffset - offset), publiclyVisible: true, writable: false);
            using BinaryReader reader = new BinaryReader(stream, System.Text.Encoding.UTF8);
            if (stream.Length < 4)
            {
                return false;
            }
            int count = reader.ReadInt32();
            if (count < 0 || stream.Length < 4 + (long)count * BoxLNBodyState.Size)
            {
                return false;
            }
            states = new BoxLNBodyState[count];
            for (int i = 0; i < count; i++)
            {
                states[i] = BoxLNBodyState.Read(reader);
            }
            return true;
        }
    }

    /// <summary>Encodes a client's fixed-size input struct for a run of ticks.</summary>
    /// <typeparam name="TInput">A blittable struct: every peer must lay it out identically.</typeparam>
    public static class BoxLNInputPacket<TInput> where TInput : unmanaged
    {
        private static readonly int InputSize = System.Runtime.CompilerServices.Unsafe.SizeOf<TInput>();

        /// <summary>Payload: first tick, count, then one input per consecutive tick.</summary>
        public static byte[] Encode(uint firstTick, ReadOnlySpan<TInput> inputs)
        {
            if (inputs.Length == 0)
            {
                throw new ArgumentException("An input packet needs at least one tick.", nameof(inputs));
            }
            using MemoryStream stream = new MemoryStream(BoxLNMessage.HeaderSize + 8 + inputs.Length * InputSize);
            using BinaryWriter writer = BoxLNMessage.Begin(stream, BoxLNMessageType.Inputs, firstTick);
            writer.Write(inputs.Length);
            byte[] raw = new byte[inputs.Length * InputSize];
            MemoryMarshal.AsBytes(inputs).CopyTo(raw);
            writer.Write(raw);
            writer.Flush();
            return stream.ToArray();
        }

        /// <summary>Decodes an input packet.</summary>
        public static bool TryDecode(byte[] payload, int offset, int length, out uint firstTick, out TInput[] inputs)
        {
            firstTick = 0;
            inputs = Array.Empty<TInput>();
            if (!BoxLNMessage.TryReadHeader(payload, offset, length, out BoxLNMessageType type, out firstTick, out int payloadOffset) ||
                type != BoxLNMessageType.Inputs)
            {
                return false;
            }
            using MemoryStream stream = new MemoryStream(payload, payloadOffset, length - (payloadOffset - offset), publiclyVisible: true, writable: false);
            using BinaryReader reader = new BinaryReader(stream, System.Text.Encoding.UTF8);
            if (stream.Length < 4)
            {
                return false;
            }
            int count = reader.ReadInt32();
            if (count <= 0 || stream.Length < 4 + (long)count * InputSize)
            {
                return false;
            }
            byte[] raw = reader.ReadBytes(count * InputSize);
            inputs = new TInput[count];
            MemoryMarshal.Cast<byte, TInput>(raw).CopyTo(inputs);
            return true;
        }
    }
}
