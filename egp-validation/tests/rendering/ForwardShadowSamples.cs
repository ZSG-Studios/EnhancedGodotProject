using System;
using System.Collections.Generic;

/// <summary>Pure in-memory sampler for the isolated Forward+ shadow probes.</summary>
public static class ForwardShadowSamples
{
    private const int Width = 384;
    private const int Height = 288;
    private const int Channels = 4;
    private const int ProbeWidth = 40;
    private const int ProbeHeight = 24;

    public enum ColorEncoding
    {
        Unspecified,
        TopLeftSrgbRgba8,
    }

    public readonly record struct ReceiverDepth(int X, int Y, double NormalizedDepth, bool IsReceiver);

    // The caller supplies measured depth and receiver membership from the same
    // capture session and frame, in each probe's top-left row-major order.
    public sealed record DepthReadback(
        long FrameIndex,
        int Width,
        int Height,
        IReadOnlyList<ReceiverDepth> Shadow,
        IReadOnlyList<ReceiverDepth> Lit);

    public readonly record struct Sample(int X, int Y, double Luminance, double NormalizedDepth, bool IsReceiver);

    public sealed record PhaseSamples(
        string Phase,
        bool ShadowEnabled,
        long FrameIndex,
        int Width,
        int Height,
        ColorEncoding Encoding,
        IReadOnlyList<Sample> Shadow,
        IReadOnlyList<Sample> Lit);

    public static PhaseSamples Collect(
        ForwardShadowPhases.Observation color,
        ColorEncoding encoding,
        DepthReadback depth)
    {
        ArgumentNullException.ThrowIfNull(color);
        ArgumentNullException.ThrowIfNull(depth);
        if (encoding != ColorEncoding.TopLeftSrgbRgba8)
            throw new ArgumentException("The fixture requires explicitly identified top-left sRGB RGBA8 data.", nameof(encoding));

        if (color.ViewportSize.X != Width || color.ViewportSize.Y != Height ||
            color.ReadbackSize.X != Width || color.ReadbackSize.Y != Height ||
            depth.Width != Width || depth.Height != Height)
            throw new ArgumentException("Color and depth must use the authored 384x288 viewport extent.");

        if (color.FrameIndex < 0 || color.FrameIndex != depth.FrameIndex)
            throw new ArgumentException("Color and receiver depth must refer to the same observed frame.", nameof(depth));

        if ((color.Phase, color.ShadowEnabled) is not (("off", false) or ("on", true) or ("restored", false)))
            throw new ArgumentException("Unexpected shadow phase or state.", nameof(color));

        if (color.Rgba8 is null || color.Rgba8.Length != Width * Height * Channels)
            throw new ArgumentException("Expected tightly packed 384x288 RGBA8 bytes.", nameof(color));

        return new PhaseSamples(
            color.Phase, color.ShadowEnabled, color.FrameIndex, Width, Height, encoding,
            CollectRegion(color.Rgba8, depth.Shadow, 208, 132, "shadow"),
            CollectRegion(color.Rgba8, depth.Lit, 208, 204, "lit"));
    }

    private static IReadOnlyList<Sample> CollectRegion(
        ReadOnlySpan<byte> rgba, IReadOnlyList<ReceiverDepth> depth, int left, int top, string label)
    {
        int count = ProbeWidth * ProbeHeight;
        if (depth is null || depth.Count != count)
            throw new ArgumentException($"Expected {count} measured receiver-depth samples for the {label} probe.");

        var samples = new Sample[count];
        for (int row = 0; row < ProbeHeight; row++)
        {
            for (int column = 0; column < ProbeWidth; column++)
            {
                int x = left + column;
                int y = top + row;
                int index = row * ProbeWidth + column;
                ReceiverDepth measured = depth[index];
                if (measured.X != x || measured.Y != y || !measured.IsReceiver)
                    throw new ArgumentException($"The {label} probe requires the authored receiver at ({x}, {y}).");
                if (!double.IsFinite(measured.NormalizedDepth) || measured.NormalizedDepth < 0 || measured.NormalizedDepth > 1)
                    throw new ArgumentException($"The {label} probe depth at ({x}, {y}) must be normalized to [0, 1].");

                int offset = (y * Width + x) * Channels;
                if (rgba[offset + 3] != byte.MaxValue)
                    throw new ArgumentException($"The {label} probe color at ({x}, {y}) must be opaque.");

                // Match the engine's luminance coefficients on linear RGB.
                double luminance = 0.2126 * SrgbToLinear(rgba[offset])
                    + 0.7152 * SrgbToLinear(rgba[offset + 1])
                    + 0.0722 * SrgbToLinear(rgba[offset + 2]);
                samples[index] = new Sample(x, y, luminance, measured.NormalizedDepth, measured.IsReceiver);
            }
        }

        return Array.AsReadOnly(samples);
    }

    private static double SrgbToLinear(byte channel)
    {
        double value = channel / 255.0;
        return value <= 0.04045
            ? value / 12.92
            : Math.Pow((value + 0.055) / 1.055, 2.4);
    }
}
