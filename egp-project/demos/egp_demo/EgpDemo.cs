#nullable enable
using Friflo.Engine.ECS;
using Gde.Friflo;
using Godot;
using System;

namespace Egp.Demo;

public partial class EgpDemo : Node3D
{
    private const float ContactRange = 3.15f;
    private const float DriveSpeed = 9f;
    private const int RelayCount = 3;
    private const int DiagnosticRelay = 1;
    private static readonly Vector3 Pad = new(0, 0, 22);
    private static readonly Vector3[] RelaySites = [new(-16, 0, 10), new(16, 0, -5), new(-12, 0, -22)];
    private static readonly string[] RelayNames = ["West Array", "Survey Lab", "North Mast"];

    private struct Expedition : IComponent
    {
        public Vector3 Rover;
        public int Recovered;
        public bool Calibrated;
        public bool Complete;
        public double Seconds;
    }

    private struct Relay : IComponent
    {
        public Vector3 Site;
        public bool Recovered;
    }

    private FrifloEcsWorld _world = null!;
    private Entity _expedition;
    private readonly Entity[] _relays = new Entity[RelayCount];
    private ref Expedition Run => ref _expedition.GetComponent<Expedition>();

    private CharacterBody3D _rover = null!;
    private Node3D _roverModel = null!;
    private Camera3D _camera = null!;
    private CanvasLayer _hud = null!;
    private CanvasLayer _diagnosticsLayer = null!;
    private DemoPhysicsPanel _diagnostics = null!;
    private DemoSignalSystems _signals = null!;
    private DemoRunStore _records = null!;
    private bool _diagnosticsOpen;
    private string _feedback = string.Empty;
    private string _signalStatus = string.Empty;
    private string _recordStatus = string.Empty;
    private double _signalTimer;
    private double _hudTimer;
    private Vector2 _mouseForward;

    public override void _Ready()
    {
        _world = new FrifloEcsWorld { Name = "RecoveryEcsWorld" };
        AddChild(_world);
        _signals = new DemoSignalSystems { Name = "SignalSystems" };
        _records = new DemoRunStore { Name = "RunRecords" };
        AddChild(_signals);
        AddChild(_records);
        BuildWorld();
        BuildHud();
        _diagnostics = new DemoPhysicsPanel { Name = "CalibrationRig" };
        _diagnosticsLayer.AddChild(_diagnostics);
        ResetRun();
        InitializeLink();
        _world.PhysicsTick += TickGameplay;
    }

    public override void _ExitTree()
    {
        if (_world is not null)
            _world.PhysicsTick -= TickGameplay;
        _link?.Dispose();
    }

    private void TickGameplay(double delta, long tick)
    {
        _link.Poll();
        _networkStatus = _link.Status;
        TickSwarm((float)delta, tick);
        Vector2 controls = ReadDrive();
        if (!_link.IsAuthority)
        {
            if (!_link.IsConnected || !_receivedState)
            {
                if (_receivedState)
                {
                    _receivedState = false;
                    CloseDiagnostics();
                }
                return;
            }
            if (_diagnosticsOpen)
                controls = Vector2.Zero;
            _link.SendInput(controls.X, controls.Y, false);
            return;
        }
        if (Run.Complete)
        {
            PublishRun();
            return;
        }

        if (!_link.IsDedicated || (_swarmEnabled ? _link.HasHumanDriver : _link.IsConnected))
            Run.Seconds += delta;
        Vector2 drive = _link.IsDedicated ? _remoteDrive : controls != Vector2.Zero ? controls : _remoteDrive;
        if (_diagnosticsOpen)
            drive = Vector2.Zero;
        Drive(drive, (float)delta);
        Run.Rover = _rover.GlobalPosition;
        if (_diagnosticsOpen && _diagnostics.Calibrated)
        {
            Run.Calibrated = true;
            CloseDiagnostics();
            SetFeedback("Rig calibrated. Press E to secure the Survey Lab core.", 1);
        }
        PublishRun();
    }

    public override void _Process(double delta)
    {
        UpdatePerformanceHud();
        if (!_link.IsAuthority && _receivedState)
            _rover.Position = _rover.Position.Lerp(Run.Rover, 1f - Mathf.Exp(-48f * (float)delta));
        TrackRover((float)delta);
        AimRoverWithMouse();
        _signals.RenderGuide(_rover.Position, delta);
        if (_swarmEnabled && _swarmDraw)
        {
            TickDroneVisuals(delta);
            TickSwarmVisuals(delta);
        }
        _signalTimer -= delta;
        if (_signalTimer <= 0)
        {
            _signalTimer = 0.2;
            _signalStatus = _signals.Tick(Run.Rover, ActiveSite(), Run.Recovered);
        }
        if ((_hudTimer -= delta) <= 0)
        {
            _hudTimer = 0.1;
            UpdateWorldMarkers();
            UpdateHud();
        }
    }

    private void AimRoverWithMouse()
    {
        _mouseForward = Vector2.Zero;
        if (_diagnosticsOpen || _frameTiming is null || !GetWindow().HasFocus())
            return;

        Viewport viewport = GetViewport();
        Vector2 cursor = viewport.GetMousePosition();
        if (!viewport.GetVisibleRect().HasPoint(cursor))
            return;

        Vector3 ray = _camera.ProjectRayNormal(cursor);
        if (ray.Y >= -0.001f)
            return;

        Vector3 origin = _camera.ProjectRayOrigin(cursor);
        float distance = (_rover.Position.Y - origin.Y) / ray.Y;
        Vector3 offset = origin + ray * distance - _rover.Position;
        Vector2 aim = new(offset.X, offset.Z);
        if (aim.LengthSquared() <= 0.04f)
            return;

        _mouseForward = aim.Normalized();
        _roverModel.Rotation = new Vector3(0, Mathf.Atan2(-aim.X, -aim.Y), 0);
    }

    public override void _UnhandledKeyInput(InputEvent @event)
    {
        if (@event is not InputEventKey { Pressed: true, Echo: false } input)
            return;

        switch (input.PhysicalKeycode)
        {
            case Key.E: UseControl(calibrationKey: false); break;
            case Key.C:
            case Key.Space: UseControl(calibrationKey: true); break;
            case Key.Escape when _diagnosticsOpen && _link.IsAuthority && !_link.IsDedicated: CloseDiagnostics(); break;
            case Key.R when _link.IsAuthority && !_link.IsDedicated: ResetRun(); break;
            case Key.M: _signals.Muted = !_signals.Muted; break;
            case Key.Tab: _feedback = _records.ToggleDiagnostics(); break;
            case Key.F3 when _swarmEnabled && !_link.IsDedicated: ToggleFieldOverview(); break;
        }
    }

    private void UseControl(bool calibrationKey)
    {
        if (_link.IsDedicated)
            return;
        if (!_link.IsAuthority)
        {
            if (!_link.IsConnected || !_receivedState)
                return;
            if (!calibrationKey || _diagnosticsOpen)
            {
                Vector2 drive = _diagnosticsOpen ? Vector2.Zero : ReadDrive();
                _link.SendInput(drive.X, drive.Y, true);
            }
            return;
        }
        if (_diagnosticsOpen)
            _diagnostics.Pulse();
        else if (!calibrationKey)
        {
            Interact();
        }
    }

    private Vector2 ReadDrive()
    {
        static int Held(Key key) => Input.IsPhysicalKeyPressed(key) ? 1 : 0;
        Vector2 controls = new Vector2(Math.Max(Held(Key.D), Held(Key.Right)) - Math.Max(Held(Key.A), Held(Key.Left)),
            Math.Max(Held(Key.S), Held(Key.Down)) - Math.Max(Held(Key.W), Held(Key.Up))).LimitLength();
        if (_mouseForward == Vector2.Zero)
            return controls;

        Vector2 right = new(-_mouseForward.Y, _mouseForward.X);
        return right * controls.X - _mouseForward * controls.Y;
    }

    private void Drive(Vector2 axes, float delta)
    {
        Vector2 input = axes.LimitLength();
        float terrain = _signals.SampleTerrain(Run.Rover.X, Run.Rover.Z);
        float traction = 1f - 0.16f * Mathf.Clamp(Mathf.Abs(terrain), 0f, 1f);
        Vector3 horizontal = new(_rover.Velocity.X, 0, _rover.Velocity.Z);
        Vector3 goal = new Vector3(input.X, 0, input.Y) * (DriveSpeed * traction);
        horizontal = horizontal.MoveToward(goal, (input == Vector2.Zero ? 30f : 22f) * delta);
        float vertical = _rover.IsOnFloor() ? -0.5f : _rover.Velocity.Y - 24f * delta;
        _rover.Velocity = new Vector3(horizontal.X, vertical, horizontal.Z);
        _rover.MoveAndSlide();
        if (input.LengthSquared() > 0.01f)
            _roverModel.Rotation = new Vector3(0, Mathf.LerpAngle(_roverModel.Rotation.Y, Mathf.Atan2(-input.X, -input.Y), 0.19f), 0);
    }

    private void Interact()
    {
        if (_diagnosticsOpen || Run.Complete)
            return;
        if (Distance(Run.Rover, ActiveSite()) > ContactRange)
        {
            _feedback = "Drive into the marked ring to interact.";
            return;
        }

        int index = Run.Recovered;
        if (index == RelayCount)
        {
            Run.Complete = true;
            _rover.Velocity = Vector3.Zero;
            _recordStatus = _records.Save(Run.Recovered, Run.Calibrated, Run.Seconds);
            SetFeedback("Recovery complete. The relay cores are aboard.", 3);
            return;
        }
        if (index == DiagnosticRelay && !Run.Calibrated)
        {
            _diagnostics.ResetCalibration();
            ShowDiagnostics();
            SetFeedback("Press C when the rig indicator turns green to unlock the core.", 0);
            return;
        }

        _relays[index].GetComponent<Relay>().Recovered = true;
        Run.Recovered++;
        SetFeedback($"{RelayNames[index]} core secured.", 2);
    }

    private void ShowDiagnostics()
    {
        _diagnosticsOpen = true;
        _diagnostics.Position = (GetViewport().GetVisibleRect().Size - new Vector2(316, 160)) * 0.5f;
        _diagnostics.ProcessMode = ProcessModeEnum.Inherit;
        _diagnosticsLayer.Show();
    }

    private void CloseDiagnostics()
    {
        _diagnosticsOpen = false;
        _diagnosticsLayer.Hide();
        _diagnostics.ProcessMode = ProcessModeEnum.Disabled;
    }

    private void ResetRun()
    {
        EntityStore store = _world.ResetStore();
        _expedition = store.CreateEntity(new Expedition { Rover = Pad });
        for (int i = 0; i < RelayCount; i++)
            _relays[i] = store.CreateEntity(new Relay { Site = RelaySites[i] });
        if (_swarmEnabled && _link.IsAuthority)
            ResetSwarmEntities(store);
        _remoteDrive = Vector2.Zero;
        _rover.Position = Pad + Vector3.Up * 0.04f;
        _rover.Velocity = Vector3.Zero;
        _rover.ResetPhysicsInterpolation();
        _roverModel.Rotation = Vector3.Zero;
        _diagnostics.ResetCalibration();
        CloseDiagnostics();
        _recordStatus = _records.ReadSummary();
        _feedback = "Follow the amber beacon to the West Array.";
        SnapCamera();
    }

    private void SetFeedback(string text, int cue)
    {
        _feedback = text;
        _signals.PlayCue(cue);
    }

    private Vector3 ActiveSite() => Run.Recovered < RelayCount ? _relays[Run.Recovered].GetComponent<Relay>().Site : Pad;

    private static float Distance(Vector3 from, Vector3 to) => new Vector2(from.X - to.X, from.Z - to.Z).Length();
}
