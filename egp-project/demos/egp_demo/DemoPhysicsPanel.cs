#nullable enable
using Gde;
using Godot;
using Dictionary = Godot.Collections.Dictionary;

namespace Egp.Demo;

public readonly record struct DemoCalibrationState(
    bool Open, bool Ready, bool InFlight, bool Missed, float GateY, float PuckX, float PuckY);

/// <summary>A local Box2D calibration puzzle for the rover's relay receiver.</summary>
public partial class DemoPhysicsPanel : Node2D
{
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

    private Box2DNative? _physics;
    private long _world;
    private long _puck;
    private long _puckShape;
    private long _gate;
    private long _gateShape;
    private long _receiverShape;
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
        if (_passive || !ClassDB.ClassExists("Box2DNative"))
            return;
        var physics = new Box2DNative();
        _physics = physics;
        _world = physics.WorldCreate();
        if (!physics.WorldIsValid(_world) || !BuildTrack(physics))
        {
            ReleaseWorld();
            return;
        }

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
        var physics = _physics;
        if (physics == null)
        {
            _pulseQueued = true;
            return;
        }

        PlacePuck(physics);
        physics.BodyApplyLinearImpulseToCenter(_puck, Vector2.Right * (PulseSpeed * physics.BodyGetMass(_puck)));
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
        if (_physics is { } physics)
        {
            PlacePuck(physics);
            physics.BodySetTransform(_gate, _gatePosition, 0);
            physics.BodySetLinearVelocity(_gate, Vector2.Zero);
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
        if (_physics is not { } physics || Calibrated)
            return;

        float step = (float)delta;
        _cycle = (_cycle + step) % GatePeriod;
        var nextGate = new Vector2(GateX, GateY(_cycle));
        physics.BodySetTargetTransform(_gate, new Transform2D(0, nextGate), step);
        physics.WorldStep(_world, step);
        _gatePosition = physics.BodyGetPosition(_gate);
        _puckPosition = physics.BodyGetPosition(_puck);
        if (_inFlight)
            ResolvePulse(physics, step);
        QueueRedraw();
    }

    private bool BuildTrack(Box2DNative physics)
    {
        physics.WorldSetGravity(_world, Vector2.Zero);
        long top = AddRail(physics, new Vector2(156, 64), new Vector2(135, 3));
        long bottom = AddRail(physics, new Vector2(156, 124), new Vector2(135, 3));
        long end = AddRail(physics, new Vector2(291, TrackY), new Vector2(3, 30));

        _gate = AddBody(physics, _gatePosition, Box2DNative.BodyType.Kinematic);
        var gateDef = physics.DefaultShapeDef();
        gateDef["enable_contact_events"] = true;
        _gateShape = physics.ShapeCreatePolygon(_gate, gateDef, physics.MakeBox(GateHalfWidth, GateHalfHeight));

        long receiverBody = AddBody(physics, Receiver, Box2DNative.BodyType.Static);
        var receiverDef = physics.DefaultShapeDef();
        receiverDef["is_sensor"] = true;
        receiverDef["enable_sensor_events"] = true;
        _receiverShape = physics.ShapeCreatePolygon(receiverBody, receiverDef, physics.MakeBox(13, 19));

        _puck = AddBody(physics, Launch, Box2DNative.BodyType.Dynamic);
        var puckDef = physics.DefaultShapeDef();
        puckDef["enable_contact_events"] = true;
        puckDef["enable_sensor_events"] = true;
        _puckShape = physics.ShapeCreateCircle(_puck, puckDef, new Dictionary { ["radius"] = PuckRadius });
        return physics.ShapeIsValid(top) && physics.ShapeIsValid(bottom) && physics.ShapeIsValid(end) &&
            physics.ShapeIsValid(_gateShape) && physics.ShapeIsValid(_receiverShape) && physics.ShapeIsValid(_puckShape);
    }

    private long AddRail(Box2DNative physics, Vector2 position, Vector2 halves)
    {
        long body = AddBody(physics, position, Box2DNative.BodyType.Static);
        return physics.ShapeCreatePolygon(body, physics.DefaultShapeDef(), physics.MakeBox(halves.X, halves.Y));
    }

    private long AddBody(Box2DNative physics, Vector2 position, Box2DNative.BodyType type)
    {
        var definition = physics.DefaultBodyDef();
        definition["position"] = position;
        definition["type"] = (int)type;
        return physics.BodyCreate(_world, definition);
    }

    private void PlacePuck(Box2DNative physics)
    {
        physics.BodySetTransform(_puck, Launch, 0);
        physics.BodySetLinearVelocity(_puck, Vector2.Zero);
        physics.BodySetAngularVelocity(_puck, 0);
        _puckPosition = Launch;
    }

    private void ResolvePulse(Box2DNative physics, float step)
    {
        foreach (var item in physics.WorldGetContactEvents(_world)["begin_events"].AsGodotArray())
        {
            var contact = item.AsGodotDictionary();
            long a = contact["shape_id_a"].AsInt64();
            long b = contact["shape_id_b"].AsInt64();
            if ((a == _gateShape && b == _puckShape) || (b == _gateShape && a == _puckShape))
            {
                Miss(physics);
                return;
            }
        }

        foreach (var item in physics.WorldGetSensorEvents(_world)["begin_events"].AsGodotArray())
        {
            var sensor = item.AsGodotDictionary();
            if (sensor["sensor_shape_id"].AsInt64() != _receiverShape || sensor["visitor_shape_id"].AsInt64() != _puckShape)
                continue;
            Calibrated = true;
            _inFlight = false;
            physics.BodySetLinearVelocity(_puck, Vector2.Zero);
            return;
        }

        _pulseElapsed += step;
        if (_pulseElapsed >= 1.3f)
            Miss(physics);
    }

    private void Miss(Box2DNative physics)
    {
        _inFlight = false;
        _missed = true;
        PlacePuck(physics);
    }

    private static float GateY(float time) => TrackY - GateTravel * Mathf.Cos(time * Mathf.Tau / GatePeriod);

    private bool ReadyForPulse => _passive ? _mirrorReady : _physics != null && !Calibrated && !_inFlight && ClearOnArrival();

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
        string status = !_passive && _physics == null ? "Box2D unavailable"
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
        if (_physics is not { } physics)
            return;
        if (physics.WorldIsValid(_world))
            physics.WorldDestroy(_world);
        physics.Dispose();
        _physics = null;
        _world = 0;
    }
}
