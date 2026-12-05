#nullable enable
using System;
using System.Diagnostics;
using System.Text.Json;
using Friflo.Engine.ECS;
using Godot;

namespace Egp.Demo;

public partial class EgpDemo
{
    private const int SwarmDroneCount = 1 << 15;
    private const int DroneUpdatesPerTick = 4096;
    private const float PatrolRadius = 8f;
    private static readonly Vector2 InactiveSwarmPosition = new(float.NaN, float.NaN);

    private struct PatrolRover : IComponent
    {
        public Vector2 Station;
        public Vector2 Position;
        public Vector2 Velocity;
        public bool Connected;
    }

    private struct SurveyDrone : IComponent
    {
        public byte FlightPhase;
        public byte FlightRate;
    }

    private Entity[] _patrolRovers = [];
    private Entity[] _drones = [];
    private ushort[] _droneSnapshot = [];
    private readonly ushort[] _formationPhases = new ushort[DroneSquadsPerAxis * DroneSquadsPerAxis];
    private Vector2[] _patrolControls = [];
    private Vector2[] _patrolPositions = [];
    private long[] _patrolLastInput = [];
    private DemoSwarmPosition[] _swarmFrame = [];
    private bool _swarmEnabled;
    private bool _swarmReport;
    private bool _swarmDraw;
    private bool _swarmSeenClient;
    private int _droneCursor;
    private int _dronePoseSum;
    private uint _dronePoseHash;
    private uint _droneFlightHash;
    private int _swarmInputCount;
    private int _visiblePatrols;
    private int _fieldFrames;
    private long _swarmTick;
    private long _lastStatsTick;
    private long _lastSwarmTimestamp;
    private float? _physicsTicksPerSecond;
    private string SwarmStatus => $"{(_link.IsAuthority ? _link.BotCount : _visiblePatrols)}/{DemoLink.MaxBots} connected rovers\n" +
        (_link.IsAuthority || _fieldFrames > 0 ? $"{_drones.Length:N0} drones · {_world.Store.Count:N0} ECS" : "Receiving the drone fleet");

    private void InitializeSwarm()
    {
        _swarmEnabled = _link.IsSwarm;
        if (!_swarmEnabled)
            return;

        _swarmReport = Array.IndexOf(OS.GetCmdlineUserArgs(), "--demo-swarm-report") >= 0;
        _swarmDraw = DisplayServer.GetName() != "headless";
        int seats = DemoLink.MaxBots + 1;
        _patrolPositions = new Vector2[seats - 1];
        Array.Fill(_patrolPositions, InactiveSwarmPosition);
        _patrolRovers = new Entity[seats];
        if (DemoLink.SignalFieldCount != SwarmDroneCount)
            throw new InvalidOperationException("The drone fleet and its network field must have the same size.");
        _drones = new Entity[SwarmDroneCount];
        if (_link.IsAuthority)
        {
            _patrolControls = new Vector2[seats];
            _patrolLastInput = new long[seats];
            _swarmFrame = new DemoSwarmPosition[seats];
            _droneSnapshot = new ushort[SwarmDroneCount];
            _link.BotConnectionChanged += SetPatrolConnection;
            _link.BotInputReceived += ReceivePatrolInput;
        }
        else
        {
            _link.SwarmReceived += ApplySwarmFrame;
            _link.SignalFieldReceived += ApplyRemoteField;
        }
        ResetSwarmEntities(_world.Store);
    }

    private void ResetSwarmEntities(EntityStore store)
    {
        const int gridSize = 18;
        const int cellCount = gridSize * gridSize;
        float cellSize = 2f * (FieldEdge - 18f) / gridSize;
        int seat = 1;
        for (int index = 0; index < cellCount && seat < _patrolRovers.Length; index++)
        {
            int cell = index * 131 % cellCount;
            Vector2 station = new((cell % gridSize - 8.5f) * cellSize, (cell / gridSize - 8.5f) * cellSize);
            if (_patrolObstructions.Exists(footprint => footprint.Grow(PatrolRadius + 0.45f).HasPoint(station)))
                continue;

            bool connected = float.IsFinite(_patrolPositions[seat - 1].X);
            _patrolPositions[seat - 1] = connected ? station : InactiveSwarmPosition;
            _patrolRovers[seat] = store.CreateEntity(new PatrolRover { Station = station, Position = station, Connected = connected });
            seat++;
        }
        if (seat != _patrolRovers.Length)
            throw new InvalidOperationException("The field does not have enough unobstructed patrol cells.");

        _droneCursor = 0;
        _dronePoseSum = 0;
        _dronePoseHash = 0;
        _droneFlightHash = 0;
        for (int squad = 0; squad < _formationPhases.Length; squad++)
            _formationPhases[squad] = (ushort)((squad * 73) & (DroneOrbitSamples - 1));
        for (int i = 0; i < _drones.Length; i++)
        {
            byte phase = (byte)((i * 53 + i / DroneGridWidth * 7) & (DroneFlightSamples - 1));
            _drones[i] = store.CreateEntity(new SurveyDrone { FlightPhase = phase, FlightRate = (byte)(2 + i % 5) });
        }
    }

    private void SetPatrolConnection(int seat, bool connected)
    {
        ref PatrolRover rover = ref _patrolRovers[seat].GetComponent<PatrolRover>();
        rover.Connected = connected;
        rover.Position = rover.Station;
        rover.Velocity = Vector2.Zero;
        _patrolControls[seat] = Vector2.Zero;
        _patrolLastInput[seat] = 0;
        _patrolPositions[seat - 1] = connected ? rover.Position : InactiveSwarmPosition;
    }

    private void ReceivePatrolInput(int seat, float x, float z, bool _)
    {
        _patrolControls[seat] = new Vector2(x, z).LimitLength();
        _patrolLastInput[seat] = Math.Max(1, _swarmTick);
        _swarmInputCount++;
    }

    private void TickSwarm(float delta, long tick)
    {
        if (!_swarmEnabled)
            return;

        _swarmTick = tick;
        if (_link.IsAuthority)
        {
            AdvancePatrols(delta);
            AdvanceDrones();
            if (_swarmDraw)
                UpdateSwarmVisuals(_patrolPositions);
        }
        else if (!_link.IsConnected && _swarmSeenClient)
        {
            _swarmSeenClient = false;
            _fieldFrames = 0;
            _dronePoseSum = 0;
            _dronePoseHash = 0;
            _droneFlightHash = 0;
            _visiblePatrols = 0;
            Array.Fill(_patrolPositions, InactiveSwarmPosition);
            for (int i = 1; i < _patrolRovers.Length; i++)
                _patrolRovers[i].GetComponent<PatrolRover>().Connected = false;
            if (_swarmDraw)
            {
                UpdateSwarmVisuals(_patrolPositions);
                ClearDroneVisuals();
            }
        }

        long now = Stopwatch.GetTimestamp();
        double seconds = _lastSwarmTimestamp == 0 ? 0 : Stopwatch.GetElapsedTime(_lastSwarmTimestamp, now).TotalSeconds;
        if (_lastSwarmTimestamp != 0 && seconds < 1)
            return;

        _physicsTicksPerSecond = seconds > 0 ? (float)((tick - _lastStatsTick) / seconds) : null;
        _lastSwarmTimestamp = now;
        _lastStatsTick = tick;
        if (_link.IsAuthority)
        {
            CaptureDroneField();
            _link.PublishServerStats(_swarmDraw ? (float)Engine.GetFramesPerSecond() : null, _physicsTicksPerSecond, tick);
            if (_link.HasHumanDriver)
                _link.PublishSignalField(_droneSnapshot);
            if (_swarmDraw)
                UpdateDroneVisuals(_droneSnapshot);
        }
        if (_swarmReport)
            ReportSwarm();
    }

    private void AdvancePatrols(float delta)
    {
        _swarmFrame[0] = new DemoSwarmPosition(0, Run.Rover.X, Run.Rover.Z);
        int count = 1;
        Vector2 human = new(Run.Rover.X, Run.Rover.Z);
        for (int seat = 1; seat < _patrolRovers.Length; seat++)
        {
            ref PatrolRover rover = ref _patrolRovers[seat].GetComponent<PatrolRover>();
            if (!rover.Connected)
                continue;

            Vector2 goal = _swarmTick - _patrolLastInput[seat] < 180 ? _patrolControls[seat] * 3.2f : Vector2.Zero;
            rover.Velocity = rover.Velocity.MoveToward(goal, 10f * delta);
            Vector2 range = Vector2.One * PatrolRadius;
            Vector2 next = (rover.Position + rover.Velocity * delta).Clamp(rover.Station - range, rover.Station + range);
            if (next.DistanceSquaredTo(human) >= 2.25f || next.DistanceSquaredTo(human) >= rover.Position.DistanceSquaredTo(human))
                rover.Position = next;
            _patrolPositions[seat - 1] = rover.Position;
            _swarmFrame[count++] = new DemoSwarmPosition((byte)seat, rover.Position.X, rover.Position.Y);
        }
        _link.PublishSwarm(_swarmFrame.AsSpan(0, count));
    }

    private void AdvanceDrones()
    {
        for (int squad = 0; squad < _formationPhases.Length; squad++)
        {
            int stride = 2 + (((_swarmTick + squad * 17) & 7) < (squad % 6) ? 1 : 0);
            _formationPhases[squad] = (ushort)((_formationPhases[squad] + stride) & (DroneOrbitSamples - 1));
        }
        for (int i = 0; i < DroneUpdatesPerTick; i++)
        {
            int seat = _droneCursor;
            ref SurveyDrone drone = ref _drones[seat].GetComponent<SurveyDrone>();
            int stride = drone.FlightRate + (drone.FlightPhase >= DroneFlightSamples / 2 ? 1 : 0);
            drone.FlightPhase = (byte)((drone.FlightPhase + stride) & (DroneFlightSamples - 1));
            _droneCursor = (_droneCursor + 1) & (SwarmDroneCount - 1);
        }
    }

    private void CaptureDroneField()
    {
        for (int id = 0; id < _drones.Length; id++)
        {
            byte phase = _drones[id].GetComponent<SurveyDrone>().FlightPhase;
            _droneSnapshot[id] = (ushort)((_formationPhases[DroneSquad(id)] << DroneFlightBits) | phase);
        }
        MeasureDroneField(_droneSnapshot);
    }

    private void MeasureDroneField(ReadOnlySpan<ushort> poses)
    {
        int sum = 0;
        uint hash = 2166136261;
        uint flightHash = hash;
        foreach (ushort pose in poses)
        {
            sum += pose;
            hash = unchecked((hash ^ pose) * 16777619);
            flightHash = unchecked((flightHash ^ (uint)(pose & (DroneFlightSamples - 1))) * 16777619);
        }
        _dronePoseSum = sum;
        _dronePoseHash = hash;
        _droneFlightHash = flightHash;
    }

    private void ApplySwarmFrame(ReadOnlyMemory<DemoSwarmPosition> positions)
    {
        _swarmSeenClient = true;
        _visiblePatrols = 0;
        Array.Fill(_patrolPositions, InactiveSwarmPosition);
        for (int seat = 1; seat < _patrolRovers.Length; seat++)
            _patrolRovers[seat].GetComponent<PatrolRover>().Connected = false;
        foreach (DemoSwarmPosition rover in positions.Span)
        {
            if (rover.Seat is < 1 or > DemoLink.MaxBots)
                continue;
            Vector2 position = new(rover.X, rover.Z);
            _patrolPositions[rover.Seat - 1] = position;
            ref PatrolRover replica = ref _patrolRovers[rover.Seat].GetComponent<PatrolRover>();
            replica.Position = position;
            replica.Connected = true;
            _visiblePatrols++;
        }
        if (_swarmDraw)
            UpdateSwarmVisuals(_patrolPositions);
    }

    private void ApplyRemoteField(ReadOnlyMemory<ushort> field)
    {
        if (field.Length != _drones.Length)
            return;

        _swarmSeenClient = true;
        ReadOnlySpan<ushort> poses = field.Span;
        for (int i = 0; i < poses.Length; i++)
            _drones[i].GetComponent<SurveyDrone>().FlightPhase = (byte)(poses[i] & (DroneFlightSamples - 1));
        MeasureDroneField(poses);
        _fieldFrames++;
        if (_swarmDraw)
            UpdateDroneVisuals(poses);
    }

    private void ReportSwarm()
    {
        string role = !_link.IsAuthority ? "client" : _link.IsDedicated ? "dedicated" : _link.BoundPort != 0 ? "listen" : "local";
        int bots = _link.IsAuthority ? _link.BotCount : _visiblePatrols;
        int occupied = bots + (_link.IsAuthority ? (_link.HasHumanDriver ? 1 : 0) : (_link.IsConnected ? 1 : 0));
        int botsWithInput = 0;
        foreach (long tick in _patrolLastInput)
            if (tick != 0)
                botsWithInput++;
        string vsync = _swarmDraw ? DisplayServer.WindowGetVsyncMode().ToString().ToLowerInvariant() : "headless";
        DemoNetworkStats network = _link.GetNetworkStats();
        DemoServerStats? remote = _link.RemoteServerStats;
        GD.Print("EGP_SWARM " + JsonSerializer.Serialize(new
        {
            role, udpPort = _link.BoundPort, bots, occupied, botsWithInput, inputPackets = _swarmInputCount,
            entities = _world.Store.Count, drones = _drones.Length, fieldMeters = FieldEdge * 2, fieldFrames = _fieldFrames, dronePoseSum = _dronePoseSum,
            dronePoseHash = _dronePoseHash, droneFlightHash = _droneFlightHash,
            humanX = Run.Rover.X, humanZ = Run.Rover.Z,
            fps = Engine.GetFramesPerSecond(), maxFps = Engine.MaxFps, vsync,
            averageFrameMs = Finite(_frameStats.AverageMs), onePercentLowMs = Finite(_frameStats.OnePercentMs),
            pointOnePercentLowMs = Finite(_frameStats.PointOnePercentMs),
            physicsTick = _swarmTick, physicsHz = _physicsTicksPerSecond, peers = network.PeerCount,
            roundTripMs = network.RoundTripMs, rxBytes = network.RxBytes, txBytes = network.TxBytes,
            lossSignals = network.ReliableLossSignals,
            serverPeers = remote?.Network.PeerCount, serverTick = remote?.PhysicsTick, serverPhysicsHz = remote?.PhysicsTicksPerSecond,
        }));
    }

    private static double? Finite(double value) => double.IsFinite(value) ? value : null;
}
