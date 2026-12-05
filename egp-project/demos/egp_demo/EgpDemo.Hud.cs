#nullable enable
using Godot;
using System;
using System.Diagnostics;

namespace Egp.Demo;

public partial class EgpDemo
{
    private Label _objective = null!;
    private Label _detail = null!;
    private Label _prompt = null!;
    private Label _tracker = null!;
    private Label _utilities = null!;
    private Label _story = null!;
    private Label _keys = null!;
    private Label _performance = null!;
    private Label _connectionStats = null!;
    private DemoFrameTiming? _frameTiming;
    private long _lastFrameStamp;
    private long _lastStatsStamp;
    private (double AverageMs, double OnePercentMs, double PointOnePercentMs) _frameStats = (double.NaN, double.NaN, double.NaN);
    private readonly Label[] _checkpoints = new Label[RelayCount];

    private void BuildHud()
    {
        _hud = new CanvasLayer { Layer = 4, Name = "FieldDisplay" };
        AddChild(_hud);
        var screen = new Control { MouseFilter = Control.MouseFilterEnum.Ignore };
        _hud.AddChild(screen);
        screen.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);

        PanelContainer mission = Card(screen, Control.LayoutPreset.TopLeft, new Vector2(24, 24), new Vector2(312, 0));
        VBoxContainer left = Content(mission, 8);
        left.AddChild(Heading("SIGNAL RECOVERY", 27, Pale));
        _objective = Heading(string.Empty, 20, Amber);
        _detail = Heading(string.Empty, 14, Pale);
        left.AddChild(_objective);
        left.AddChild(_detail);
        for (int i = 0; i < RelayCount; i++)
        {
            _checkpoints[i] = Heading(RelayNames[i], 15, Pale);
            left.AddChild(_checkpoints[i]);
        }

        PanelContainer telemetry = Card(screen, Control.LayoutPreset.TopRight, new Vector2(-305, 24), new Vector2(280, 0));
        VBoxContainer right = Content(telemetry, 8);
        _tracker = Heading(string.Empty, 17, Mint);
        _utilities = Heading(string.Empty, 13, Pale);
        right.AddChild(_tracker);
        right.AddChild(_utilities);
        if (DisplayServer.GetName() != "headless")
        {
            _frameTiming = new DemoFrameTiming();
            _performance = Heading("Frame timing · collecting samples", 13, Mint);
            _connectionStats = Heading(string.Empty, 13, Pale);
            right.AddChild(_performance);
            right.AddChild(_connectionStats);
        }

        PanelContainer controls = Card(screen, Control.LayoutPreset.CenterBottom, new Vector2(-318, -124), new Vector2(636, 0));
        VBoxContainer lower = Content(controls, 5);
        _prompt = Heading(string.Empty, 17, Amber);
        _story = Heading(string.Empty, 14, Pale);
        _prompt.HorizontalAlignment = HorizontalAlignment.Center;
        _story.HorizontalAlignment = HorizontalAlignment.Center;
        lower.AddChild(_prompt);
        lower.AddChild(_story);
        _keys = Heading("MOUSE  Aim     WASD  Drive     E  Use     C  Pulse     R  Restart     M  Mute     TAB  Records", 12, new Color("b2c8c3"));
        _keys.HorizontalAlignment = HorizontalAlignment.Center;
        lower.AddChild(_keys);

        _diagnosticsLayer = new CanvasLayer { Layer = 5, Name = "DiagnosticDisplay" };
        AddChild(_diagnosticsLayer);
    }

    private void UpdateHud()
    {
        Vector3 offset = ActiveSite() - Run.Rover;
        float range = Distance(Run.Rover, ActiveSite());
        bool inRange = range <= ContactRange;
        _objective.Text = Run.Complete ? "Recovery complete" : Run.Recovered == RelayCount ? "Return to the landing pad" : RelayNames[Run.Recovered];
        _detail.Text = $"Relay cores {Run.Recovered} / {RelayCount}";
        for (int i = 0; i < RelayCount; i++)
        {
            bool recovered = _relays[i].GetComponent<Relay>().Recovered;
            _checkpoints[i].Text = $"{(recovered ? "✓" : i == Run.Recovered ? "›" : "·")}  {RelayNames[i]}";
            _checkpoints[i].Modulate = recovered ? Mint : i == Run.Recovered ? Amber : new Color("afc0bd");
        }
        string elapsed = _link.IsAuthority ? $"   {Run.Seconds:0}s" : string.Empty;
        _tracker.Text = Run.Complete ? "LANDING PAD SECURED" : $"{Compass(offset),2}   {range:0} m{elapsed}";
        _utilities.Text = string.IsNullOrEmpty(_signalStatus) ? _networkStatus : $"{_signalStatus}\n{_networkStatus}";
        if (_swarmEnabled)
            _utilities.Text += $"\n{SwarmStatus}\nF3   {(_fieldOverview ? "Rover view" : "Field view")}   ·   Wheel zoom";
        bool waiting = !_link.IsAuthority && (!_link.IsConnected || !_receivedState);
        _keys.Visible = !waiting;
        _prompt.Text = waiting ? (_link.IsConnected ? "Receiving mission state" : "Waiting for a host connection") :
            Run.Complete ? (_link.IsAuthority && !_link.IsDedicated ? "R  Begin another recovery" : "Recovery confirmed by host") :
            _diagnosticsOpen ? (_link.IsAuthority && !_link.IsDedicated ? "C  Pulse when green    ESC  Exit rig" : "C  Pulse when the hosted indicator turns green") :
            inRange ? Run.Recovered == RelayCount ? "E  Deliver the recovered cores" : Run.Recovered == DiagnosticRelay && !Run.Calibrated ? "E  Open the diagnosis rig" : "E  Recover relay core" : "Drive into the amber ring";
        _story.Text = Run.Complete && !string.IsNullOrEmpty(_recordStatus) ? _recordStatus : _feedback;
    }

    private void UpdatePerformanceHud()
    {
        if (_frameTiming is null)
            return;

        long now = Stopwatch.GetTimestamp();
        if (_lastFrameStamp != 0)
            _frameTiming.Add(Stopwatch.GetElapsedTime(_lastFrameStamp, now).TotalMilliseconds);
        _lastFrameStamp = now;
        if (_lastStatsStamp != 0 && Stopwatch.GetElapsedTime(_lastStatsStamp, now).TotalSeconds < 1)
            return;

        _lastStatsStamp = now;
        _frameStats = _frameTiming.Measure();
        var (average, onePercent, pointOnePercent) = _frameStats;
        string mode = Engine.MaxFps == 0 && DisplayServer.WindowGetVsyncMode() == DisplayServer.VSyncMode.Disabled
            ? "Uncapped" : "Frame limit active";
        _performance.Text = $"{mode}\n{FrameLine("Average", average)}\n{FrameLine("1% low", onePercent)}\n{FrameLine("0.1% low", pointOnePercent)}";
        _connectionStats.Text = DescribeConnections();
        _connectionStats.Visible = _connectionStats.Text.Length != 0;
    }

    private static string FrameLine(string label, double milliseconds) => double.IsFinite(milliseconds)
        ? $"{label}   {1000 / milliseconds:0} FPS  ·  {milliseconds:0.00} ms"
        : $"{label}   …";

    private string DescribeConnections()
    {
        if (!_swarmEnabled)
            return string.Empty;

        DemoNetworkStats stats = _link.GetNetworkStats();
        string local = $"Client  {NetRtt(stats.RoundTripMs)}  ·  {stats.PeerCount} peer(s)\n" +
            $"RX {NetBytes(stats.RxBytes)}  ·  TX {NetBytes(stats.TxBytes)}\n" +
            $"Reliable loss signals {stats.ReliableLossSignals?.ToString() ?? "—"}";
        if (_link.IsAuthority)
            return $"Server  {stats.PeerCount} peers  ·  {NetRtt(stats.RoundTripMs)} mean";
        if (_link.RemoteServerStats is not DemoServerStats server)
            return local + "\nWaiting for server telemetry";

        return local + $"\nServer  {server.Network.PeerCount} peers  ·  {NetRtt(server.Network.RoundTripMs)} mean\n" +
            $"Physics {server.PhysicsTicksPerSecond?.ToString("0.0") ?? "—"} Hz  ·  tick {server.PhysicsTick}\n" +
            $"Server RX {NetBytes(server.Network.RxBytes)}  ·  TX {NetBytes(server.Network.TxBytes)}";
    }

    private static string NetRtt(double? value) => value is double rtt ? $"{rtt:0} ms RTT" : "RTT —";
    private static string NetBytes(long? value) => value switch
    {
        >= 1048576 => $"{value.Value / 1048576.0:0.0} MiB",
        >= 1024 => $"{value.Value / 1024.0:0.0} KiB",
        >= 0 => $"{value.Value} B",
        _ => "—",
    };

    private static string Compass(Vector3 direction)
    {
        if (Mathf.Abs(direction.Z) >= Mathf.Abs(direction.X))
            return direction.Z < 0 ? "N" : "S";
        return direction.X < 0 ? "W" : "E";
    }

    private static PanelContainer Card(Control screen, Control.LayoutPreset preset, Vector2 offset, Vector2 minimum)
    {
        var card = new PanelContainer { MouseFilter = Control.MouseFilterEnum.Ignore, CustomMinimumSize = minimum };
        var plate = new StyleBoxFlat
        {
            BgColor = new Color(0.045f, 0.094f, 0.106f, 0.94f),
            BorderColor = new Color("406467"),
            BorderWidthTop = 1, BorderWidthRight = 1, BorderWidthBottom = 1, BorderWidthLeft = 1,
            CornerRadiusTopLeft = 8, CornerRadiusTopRight = 8, CornerRadiusBottomLeft = 8, CornerRadiusBottomRight = 8,
            ContentMarginLeft = 16, ContentMarginRight = 16, ContentMarginTop = 12, ContentMarginBottom = 12,
        };
        card.AddThemeStyleboxOverride("panel", plate);
        screen.AddChild(card);
        card.SetAnchorsAndOffsetsPreset(preset);
        card.OffsetLeft = offset.X;
        card.OffsetTop = offset.Y;
        card.OffsetRight = offset.X + minimum.X;
        card.OffsetBottom = offset.Y;
        return card;
    }

    private static VBoxContainer Content(PanelContainer card, int separation)
    {
        var content = new VBoxContainer { MouseFilter = Control.MouseFilterEnum.Ignore };
        content.AddThemeConstantOverride("separation", separation);
        card.AddChild(content);
        return content;
    }

    private static Label Heading(string text, int size, Color color)
    {
        var label = new Label { Text = text, MouseFilter = Control.MouseFilterEnum.Ignore };
        label.AddThemeFontSizeOverride("font_size", size);
        label.AddThemeColorOverride("font_color", color);
        return label;
    }
}
