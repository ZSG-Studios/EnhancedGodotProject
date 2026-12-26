#nullable enable
using System.Collections.Generic;
using Godot;

namespace Egp.Demo;

public readonly record struct DemoCalibrationState(
    bool Open, bool Ready, bool InFlight, bool Missed, float GateY, float PuckX, float PuckY);

/// <summary>A local Jolt calibration puzzle for the rover's relay receiver.</summary>
public partial class DemoPhysicsPanel : Node2D
{
    private const string JoltServerName = "JoltPhysicsServer2D";
    private const float Width = 316;
    private const float Height = 160;
    private const float TrackY = 94;
    private const float GateX = 150;
    private const float GateHalfWidth = 7;
    private const float GateHalfHeight = 13;
    private const float GateTravel = 30;
    private const float GatePeriod = 3.2f;
    private const float PuckRadius = 8;
    private const float PulseSpeed = 340;
    private static readonly Vector2 Launch = new(46, TrackY);
    private static readonly Vector2 Receiver = new(268, TrackY);
    private static readonly Color Background = new("#101c24");
    private static readonly Color Line = new("#354d59");
    private static readonly Color Text = new("#d7e7eb");
    private static readonly Color Signal = new("#77e5c2");
    private static readonly Color Blocker = new("#eba760");
    private static readonly Color Shadow = new("#22323d");

    private readonly List<Rid> _spaceResources = new();
    private GodotObject? _jolt;
    private Rid _space;
    private Rid _puck;
    private Rid _gate;
    private bool _receiverEntered;
    private float _cycle;
    private float _pulseElapsed;
    private bool _inFlight;
    private bool _pulseQueued;
    private bool _missed;
    private bool _passive;
    private bool _mirrorReady;
    private Vector2 _puckPosition = Launch;
    private Vector2 _gatePosition = new(GateX, TrackY - GateTravel);

    public bool Calibrated { get; private set; }

    public override void _EnterTree()
    {
        if (_passive || !Engine.HasSingleton(JoltServerName))
            return;

        _jolt = Engine.GetSingleton(JoltServerName);
        _space = PhysicsServer2D.SpaceCreate();
        PhysicsServer2D.SpaceSetActive(_space, false);
        BuildTrack();

        bool queued = _pulseQueued;
        ResetCalibration();
        if (queued)
            Pulse();
    }

    /// <summary>Launches the puck if the previous attempt has finished.</summary>
    public void Pulse()
    {
        if (_passive || Calibrated || _inFlight)
            return;
        if (_jolt == null)
        {
            _pulseQueued = true;
            return;
        }

        PlacePuck();
        PhysicsServer2D.BodySetState(_puck, PhysicsServer2D.BodyState.LinearVelocity, Vector2.Right * PulseSpeed);
        _pulseElapsed = 0;
        _missed = false;
        _inFlight = true;
        QueueRedraw();
    }

    /// <summary>Clears calibration and returns the gate to its first opening.</summary>
    public void ResetCalibration()
    {
        if (_passive)
            return;
        Calibrated = false;
        _cycle = 0;
        _pulseElapsed = 0;
        _inFlight = false;
        _pulseQueued = false;
        _missed = false;
        _puckPosition = Launch;
        _gatePosition = new Vector2(GateX, GateY(0));
        if (_jolt != null)
        {
            PlacePuck();
            // The first transform after switching to kinematic places the gate immediately.
            PhysicsServer2D.BodySetMode(_gate, PhysicsServer2D.BodyMode.Static);
            PhysicsServer2D.BodySetMode(_gate, PhysicsServer2D.BodyMode.Kinematic);
            SetBodyPosition(_gate, _gatePosition);
        }
        QueueRedraw();
    }

    /// <summary>Captures panel state with the current visibility supplied by the demo.</summary>
    public DemoCalibrationState CaptureCalibration(bool open) =>
        new(open, ReadyForPulse, _inFlight, _missed, _gatePosition.Y, _puckPosition.X, _puckPosition.Y);

    /// <summary>Switches this panel to display server snapshots for the rest of its lifetime.</summary>
    public void ApplyCalibration(DemoCalibrationState state)
    {
        if (!_passive)
        {
            _passive = true;
            _pulseQueued = false;
            Calibrated = false;
            ReleaseWorld();
        }

        _mirrorReady = state.Ready;
        _inFlight = state.InFlight;
        _missed = state.Missed;
        _gatePosition = new Vector2(GateX, state.GateY);
        _puckPosition = new Vector2(state.PuckX, state.PuckY);
        QueueRedraw();
    }

    public override void _UnhandledKeyInput(InputEvent input)
    {
        if (_passive || !IsVisibleInTree() || input is not InputEventKey { Pressed: true, Echo: false } key ||
            (key.PhysicalKeycode != Key.C && key.Keycode != Key.C))
            return;
        Pulse();
        GetViewport().SetInputAsHandled();
    }

    public override void _PhysicsProcess(double delta)
    {
        if (_jolt is not { } jolt || Calibrated)
            return;

        float step = (float)delta;
        _cycle = (_cycle + step) % GatePeriod;
        SetBodyPosition(_gate, new Vector2(GateX, GateY(_cycle)));
        _receiverEntered = false;
        if (!jolt.Call("space_step", _space, step).AsBool())
        {
            ReleaseWorld();
            _inFlight = false;
            QueueRedraw();
            return;
        }

        _gatePosition = BodyPosition(_gate);
        _puckPosition = BodyPosition(_puck);
        if (_inFlight)
            ResolvePulse(step);
        QueueRedraw();
    }

    private void BuildTrack()
    {
        PhysicsServer2D.AreaSetParam(_space, PhysicsServer2D.AreaParameter.Gravity, 0f);
        PhysicsServer2D.AreaSetParam(_space, PhysicsServer2D.AreaParameter.LinearDamp, 0f);
        PhysicsServer2D.AreaSetParam(_space, PhysicsServer2D.AreaParameter.AngularDamp, 0f);

        AddBody(new Vector2(156, 64), PhysicsServer2D.BodyMode.Static, Rectangle(135, 3));
        AddBody(new Vector2(156, 124), PhysicsServer2D.BodyMode.Static, Rectangle(135, 3));
        AddBody(new Vector2(291, TrackY), PhysicsServer2D.BodyMode.Static, Rectangle(3, 30));
        _gate = AddBody(_gatePosition, PhysicsServer2D.BodyMode.Kinematic, Rectangle(GateHalfWidth, GateHalfHeight));

        Rid receiverShape = Rectangle(13, 19);
        Rid receiver = PhysicsServer2D.AreaCreate();
        _spaceResources.Add(receiver);
        PhysicsServer2D.AreaAddShape(receiver, receiverShape);
        PhysicsServer2D.AreaSetTransform(receiver, new Transform2D(0, Receiver));
        PhysicsServer2D.AreaSetCollisionLayer(receiver, 0);
        PhysicsServer2D.AreaSetCollisionMask(receiver, 1);
        PhysicsServer2D.AreaSetSpace(receiver, _space);
        PhysicsServer2D.AreaSetMonitorCallback(receiver, Callable.From<int, Rid, ulong, int, int>(OnReceiverBody));

        Rid puckShape = PhysicsServer2D.CircleShapeCreate();
        _spaceResources.Add(puckShape);
        PhysicsServer2D.ShapeSetData(puckShape, PuckRadius);
        _puck = AddBody(Launch, PhysicsServer2D.BodyMode.Rigid, puckShape);
        PhysicsServer2D.BodySetMaxContactsReported(_puck, 8);
    }

    private Rid Rectangle(float halfWidth, float halfHeight)
    {
        Rid shape = PhysicsServer2D.RectangleShapeCreate();
        _spaceResources.Add(shape);
        PhysicsServer2D.ShapeSetData(shape, new Vector2(halfWidth, halfHeight));
        return shape;
    }

    private Rid AddBody(Vector2 position, PhysicsServer2D.BodyMode mode, Rid shape)
    {
        Rid body = PhysicsServer2D.BodyCreate();
        _spaceResources.Add(body);
        PhysicsServer2D.BodySetMode(body, mode);
        PhysicsServer2D.BodyAddShape(body, shape, Transform2D.Identity);
        SetBodyPosition(body, position);
        PhysicsServer2D.BodySetSpace(body, _space);
        return body;
    }

    private static void SetBodyPosition(Rid body, Vector2 position) =>
        PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, new Transform2D(0, position));

    private static Vector2 BodyPosition(Rid body) =>
        PhysicsServer2D.BodyGetState(body, PhysicsServer2D.BodyState.Transform).AsTransform2D().Origin;

    private void OnReceiverBody(int status, Rid body, ulong instanceId, int bodyShape, int areaShape)
    {
        // Jolt area callbacks report AREA_BODY_ADDED (0) when the puck enters.
        if (status == 0 && body == _puck)
            _receiverEntered = true;
    }

    private void PlacePuck()
    {
        SetBodyPosition(_puck, Launch);
        PhysicsServer2D.BodySetState(_puck, PhysicsServer2D.BodyState.LinearVelocity, Vector2.Zero);
        PhysicsServer2D.BodySetState(_puck, PhysicsServer2D.BodyState.AngularVelocity, 0f);
        _puckPosition = Launch;
    }

    private void ResolvePulse(float step)
    {
        if (PhysicsServer2D.BodyGetDirectState(_puck) is { } state)
        {
            for (int i = 0; i < state.GetContactCount(); i++)
            {
                if (state.GetContactCollider(i) == _gate)
                {
                    Miss();
                    return;
                }
            }
        }

        if (_receiverEntered)
        {
            Calibrated = true;
            _inFlight = false;
            PhysicsServer2D.BodySetState(_puck, PhysicsServer2D.BodyState.LinearVelocity, Vector2.Zero);
            return;
        }

        _pulseElapsed += step;
        if (_pulseElapsed >= 1.3f)
            Miss();
    }

    private void Miss()
    {
        _inFlight = false;
        _missed = true;
        PlacePuck();
    }

    private static float GateY(float time) => TrackY - GateTravel * Mathf.Cos(time * Mathf.Tau / GatePeriod);

    private bool ReadyForPulse => _passive ? _mirrorReady : _jolt != null && !Calibrated && !_inFlight && ClearOnArrival();

    private bool ClearOnArrival()
    {
        const float clearance = PuckRadius + GateHalfHeight + 2;
        float near = (GateX - GateHalfWidth - PuckRadius - Launch.X) / PulseSpeed;
        float far = (GateX + GateHalfWidth + PuckRadius - Launch.X) / PulseSpeed;
        float entry = GateY(_cycle + near) - TrackY;
        float exit = GateY(_cycle + far) - TrackY;
        return (entry > clearance && exit > clearance) || (entry < -clearance && exit < -clearance);
    }

    public override void _Draw()
    {
        var bounds = new Rect2(0, 0, Width, Height);
        DrawRect(bounds, Background);
        DrawRect(bounds, Line, false, 1);
        DrawRect(new Rect2(16, 55, 284, 77), Shadow);
        DrawLine(new Vector2(21, 64), new Vector2(291, 64), Line, 4);
        DrawLine(new Vector2(21, 124), new Vector2(291, 124), Line, 4);
        DrawLine(new Vector2(291, 64), new Vector2(291, 124), Line, 4);
        for (int x = 40; x < 250; x += 14)
            DrawLine(new Vector2(x, TrackY), new Vector2(x + 5, TrackY), Line, 1);

        bool ready = ReadyForPulse;
        Color lamp = Calibrated || ready ? Signal : _inFlight ? Text : Blocker;
        DrawCircle(new Vector2(290, 27), 4, lamp);
        DrawArc(Receiver, 19, 0, Mathf.Tau, 36, Calibrated ? Signal : Line, 3, true);
        DrawArc(Receiver, 13, 0, Mathf.Tau, 32, Calibrated ? Signal : Text, 1, true);
        DrawLine(new Vector2(GateX, TrackY - 43), new Vector2(GateX, TrackY + 43), Line, 2);
        var gateSize = new Vector2(GateHalfWidth * 2, GateHalfHeight * 2);
        DrawRect(new Rect2(_gatePosition - gateSize / 2, gateSize), Blocker);
        DrawLine(_gatePosition - new Vector2(4, 0), _gatePosition + new Vector2(4, 0), Background, 2);
        DrawCircle(_puckPosition, PuckRadius, Signal, true, -1, true);
        DrawCircle(_puckPosition, 3, Background, false, 1, true);

        Font font = ThemeDB.FallbackFont;
        DrawString(font, new Vector2(16, 31), "RELAY CALIBRATION", fontSize: 15, modulate: Text);
        string status = !_passive && _jolt == null ? "Jolt Physics unavailable"
            : Calibrated ? "Receiver calibrated"
            : _inFlight ? "Pulse in transit"
            : ready ? "C  Pulse now"
            : _missed ? "Pulse blocked. Wait for the green light."
            : "Wait for the green light";
        DrawString(font, new Vector2(16, 150), status, fontSize: 13, modulate: lamp);
    }

    public override void _ExitTree() => ReleaseWorld();

    private void ReleaseWorld()
    {
        if (_jolt == null)
            return;

        // Free each body or area before its shape, then free the private space.
        for (int i = _spaceResources.Count - 1; i >= 0; i--)
            PhysicsServer2D.FreeRid(_spaceResources[i]);
        _spaceResources.Clear();
        PhysicsServer2D.FreeRid(_space);
        _space = default;
        _jolt = null;
    }
}
