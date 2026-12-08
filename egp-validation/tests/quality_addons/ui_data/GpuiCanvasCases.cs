using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Godot;

namespace EGP.Tests.QualityAddons;

// Physical Windows GPU fixture only. The external runner must provide NoFocus,
// exact-target process guard, socket-free admission and cleanup before calling.
public static class GpuiCanvasCases
{
    public static async Task Run(Node owner, Func<Task> nextFrame,
        Action<string, bool> check, string pixelEvidencePath)
    {
        if (!OperatingSystem.IsWindows() || DisplayServer.GetName() == "headless")
            throw new InvalidOperationException("GPUI canvas acceptance requires a guarded physical Windows GPU run.");
        if (!Path.IsPathFullyQualified(pixelEvidencePath))
            throw new ArgumentException("Use an absolute isolated pixel-evidence path.", nameof(pixelEvidencePath));

        const string title = "EGP GPUI canvas regression";
        nint parent = (nint)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle,
            owner.GetWindow().GetWindowId());
        if (parent == 0) throw new InvalidOperationException("Missing native host.");
        using Variant instance = ClassDB.Instantiate("GpuiView");
        var control = instance.AsGodotObject() as Control ?? throw new InvalidOperationException("GpuiView unavailable.");
        var layer = new CanvasLayer();
        control.Position = new Vector2(24, 24);
        control.Size = new Vector2(320, 180);
        owner.AddChild(layer);
        layer.AddChild(control);
        try
        {
            await nextFrame();
            using Variant opened = control.Call("open", title);
            if (opened.AsInt32() != (int)Error.Ok) throw new InvalidOperationException("GPUI child did not open.");
            await nextFrame();
            await nextFrame();
            nint child = FindWindowEx(parent, 0, null, title);
            if (child == 0 || !IsWindowVisible(child)) throw new InvalidOperationException("Visible GPUI child missing.");
            CheckRect(child, parent, new Rect2(24, 24, 320, 180), "identity canvas control", check);

            layer.Offset = new Vector2(80, 48);
            await nextFrame();
            await nextFrame();
            CheckRect(child, parent, new Rect2(104, 72, 320, 180), "translated CanvasLayer", check);

            layer.Scale = new Vector2(1.25f, 1.25f);
            await nextFrame();
            await nextFrame();
            CheckRect(child, parent, new Rect2(110, 78, 400, 225), "translated/scaled CanvasLayer", check);
            CaptureChildPixels(child, pixelEvidencePath, check);
        }
        finally
        {
            control.Call("close");
            layer.Free(); // Frees the Control after closing the native child.
        }
        check("GPUI canvas fixture removes native child", FindWindowEx(parent, 0, null, title) == 0);
    }

    private static void CheckRect(nint child, nint parent, Rect2 expected, string name, Action<string, bool> check)
    {
        if (!GetWindowRect(child, out Rect rect)) throw new InvalidOperationException("Cannot read child bounds.");
        var origin = new Point { X = rect.Left, Y = rect.Top };
        if (!ScreenToClient(parent, ref origin)) throw new InvalidOperationException("Cannot map child origin.");
        check("GPUI " + name + " bounds", Math.Abs(origin.X - expected.Position.X) <= 1 &&
            Math.Abs(origin.Y - expected.Position.Y) <= 1 &&
            Math.Abs(rect.Right - rect.Left - expected.Size.X) <= 1 &&
            Math.Abs(rect.Bottom - rect.Top - expected.Size.Y) <= 1);
    }

    private static void CaptureChildPixels(nint child, string output, Action<string, bool> check)
    {
        if (!GetClientRect(child, out Rect rect)) throw new InvalidOperationException("Cannot read child client.");
        nint dc = GetDC(child);
        if (dc == 0) throw new InvalidOperationException("Cannot acquire child DC.");
        var colors = new HashSet<uint>();
        int valid = 0;
        try
        {
            // This reads the actual visible child window DC, not Godot's viewport.
            using var stream = File.Create(output);
            using var writer = new BinaryWriter(stream);
            writer.Write(System.Text.Encoding.ASCII.GetBytes($"P6\n{rect.Right} {rect.Bottom}\n255\n"));
            for (int y = 0; y < rect.Bottom; y++)
            for (int x = 0; x < rect.Right; x++)
            {
                uint color = GetPixel(dc, x, y);
                if (color != uint.MaxValue) { valid++; colors.Add(color); }
                writer.Write((byte)color); writer.Write((byte)(color >> 8)); writer.Write((byte)(color >> 16));
            }
        }
        finally { ReleaseDC(child, dc); }
        check("GPUI actual child pixels are readable", valid == rect.Right * rect.Bottom);
        check("GPUI actual child pixels contain rendered detail", colors.Count > 8);
    }

    [StructLayout(LayoutKind.Sequential)] private struct Rect { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] private struct Point { public int X, Y; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern nint FindWindowEx(nint parent, nint after, string? cls, string? title);
    [DllImport("user32.dll")] private static extern bool IsWindowVisible(nint window);
    [DllImport("user32.dll")] private static extern bool GetWindowRect(nint window, out Rect rect);
    [DllImport("user32.dll")] private static extern bool GetClientRect(nint window, out Rect rect);
    [DllImport("user32.dll")] private static extern bool ScreenToClient(nint window, ref Point point);
    [DllImport("user32.dll")] private static extern nint GetDC(nint window);
    [DllImport("user32.dll")] private static extern int ReleaseDC(nint window, nint dc);
    [DllImport("gdi32.dll")] private static extern uint GetPixel(nint dc, int x, int y);
}
