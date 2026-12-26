#nullable enable
using Godot;
using Gde;
using Gde.JoltLN;
using LiteEntitySystem;
using System;
using System.Collections.Generic;

// End-to-end check of the joltln shim over LiteEntitySystem: a host and a client in one process, each
// with its own Jolt 2D space, talking over loopback UDP.
//   - a crate the host simulates and the client follows through its synced entity, as a kinematic body
//   - a spinning body, to see the client's interpolated rotation turn the short way round
//   - a player-controlled body the client predicts with the real simulation
//   - a change only the host makes to that body, which the client's prediction must be corrected to
// The crate and the spinner are registered before the host starts, the order a game would write it.
public partial class TestJoltLN : Node2D
{
    private const int RunFrames = 420;
    private const float PawnSpeed = 200f;
    private const int TeleportFrame = 150;
    private const float TeleportBy = 40f;
    private const int ChurnStart = 240;
    private const int ChurnTeleport = 250;
    private const int ChurnEnd = 275;
    private const float SpinSpeed = 5f; // radians per second: past a full turn every 1.26 s
    private static readonly Vector2 CrateStart = new(0, -400);
    private static readonly Vector2 PawnStart = new(200, -400);
    private static readonly Vector2 SpinnerAt = new(-300, -400);

    private enum TestEntities : ushort
    {
        Ticker,
        Crate,
        Pawn,
        Controller,
    }

    private struct MoveInput
    {
        public float MoveX;
    }

    /// <summary>Drives its body sideways from this tick's input.</summary>
    private sealed class TestPawn : JoltLNPawn
    {
        public TestPawn(EntityParams entityParams) : base(entityParams) { }

        protected internal override void ApplyCurrentInput()
        {
            if (Controller is TestController controller)
            {
                PhysicsDirectBodyState2D state = PhysicsServer2D.BodyGetDirectState(Body);
                PhysicsServer2D.BodySetState(Body, PhysicsServer2D.BodyState.LinearVelocity,
                    new Vector2(controller.CurrentInput.MoveX * PawnSpeed, state.LinearVelocity.Y));
            }
        }
    }

    /// <summary>The owning client pushes the same input every tick; the host replays what it receives.</summary>
    private sealed class TestController : HumanControllerLogic<MoveInput, TestPawn>
    {
        public TestController(EntityParams entityParams) : base(entityParams) { }

        protected override void VisualUpdate()
        {
            base.VisualUpdate();
            if (IsClient)
            {
                ModifyPendingInput() = new MoveInput { MoveX = 1f };
            }
        }
    }

    private sealed class TestFollower(EntityParams parameters) : JoltLNBodyEntity(parameters)
    {
        public Func<JoltLNBodyState3D, JoltLNBodyState3D>? ReplayTarget;
        internal override JoltLNBodyState3D ReadPresentationState()
        {
            JoltLNBodyState3D state = base.ReadPresentationState();
            return ReplayTarget?.Invoke(state) ?? state;
        }
    }

    private static EntityTypesMap BuildTypes() => new EntityTypesMap<TestEntities>()
        .Register(TestEntities.Ticker, e => new JoltLNPhysicsTicker(e))
        .Register<JoltLNBodyEntity>(TestEntities.Crate, e => new TestFollower(e))
        .Register(TestEntities.Pawn, e => new TestPawn(e))
        .Register(TestEntities.Controller, e => new TestController(e));

    private JoltLNSession _server = null!, _client = null!;
    private JoltLNPhysicsDriver _serverDriver = null!, _clientDriver = null!;
    private Rid _serverSpace, _clientSpace;
    private Rid _serverCrate, _clientCrate, _serverSpinner, _clientSpinner, _serverPawnBody, _clientPawnBody;
    private TestPawn _serverPawn = null!;
    private TestPawn? _clientPawn;
    private int _firstFallbackFrame, _fallbackBeforeChurn;
    private int _alignedSamples, _positiveInputLeadSamples;
    private float _maxAlignedError;
    private ulong _fallbackAtUsec;
    private Rid _churnBody;
    private float _fallbackVisualOffset, _settledVisualOffset = float.PositiveInfinity;
    private bool _churnBodySurvived;
    private TestFollower? _clientCrateEntity, _clientSpinnerEntity;
    private int _crateEntities, _tickerEntities;
    private int _frames, _fails;
    private bool _finished, _started, _cleanedUp;
    private bool _crateFellWithTheHost;
    private Vector2? _previousCratePresentation;
    private float _angleTravelled, _lastClientAngle, _maxClientAngle, _minGap = float.MaxValue, _maxGap = float.MinValue;
    private bool _haveLastClientAngle;
    private int _correctionsSeen, _correctedAt;
    private int _rewindsBeforeTeleport, _rewoundAt;
    private readonly List<Rid> _bodies = new();
    private readonly List<Rid> _shapes = new();

    public override void _Ready()
    {
        _server = new JoltLNSession(BuildTypes);
        _client = new JoltLNSession(BuildTypes);

        _serverSpace = PhysicsServer2D.SpaceCreate();
        _clientSpace = PhysicsServer2D.SpaceCreate();

        _serverDriver = new JoltLNPhysicsDriver { Name = "ServerDriver" };
        _clientDriver = new JoltLNPhysicsDriver { Name = "ClientDriver" };
        AddChild(_serverDriver);
        AddChild(_clientDriver);
        _serverDriver.Bind(_server, _serverSpace);
        _clientDriver.Bind(_client, _clientSpace);

        MakeGround(_serverSpace);
        MakeGround(_clientSpace);

        // A crate the host simulates. The client registers the same id; its body follows the synced entity.
        _serverCrate = MakeBody(_serverSpace, CrateStart);
        _serverDriver.RegisterBody(_serverCrate, 7);
        _clientCrate = MakeBody(_clientSpace, CrateStart);
        _clientDriver.RegisterBody(_clientCrate, 7);

        // Simulate the host spinner as a rigid body without gravity or damping. The client's kinematic
        // follower turns from the synced angle.
        _serverSpinner = MakeBody(_serverSpace, SpinnerAt);
        PhysicsServer2D.BodySetParam(_serverSpinner, PhysicsServer2D.BodyParameter.GravityScale, 0f);
        PhysicsServer2D.BodySetParam(_serverSpinner, PhysicsServer2D.BodyParameter.AngularDampMode, (float)PhysicsServer2D.BodyDampMode.Replace);
        PhysicsServer2D.BodySetParam(_serverSpinner, PhysicsServer2D.BodyParameter.AngularDamp, 0f);
        PhysicsServer2D.BodySetState(_serverSpinner, PhysicsServer2D.BodyState.AngularVelocity, SpinSpeed);
        _serverDriver.RegisterBody(_serverSpinner, 8);
        _clientSpinner = MakeBody(_clientSpace, SpinnerAt);
        PhysicsServer2D.BodySetMode(_clientSpinner, PhysicsServer2D.BodyMode.Kinematic);
        _clientDriver.RegisterBody(_clientSpinner, 8);

        // Before networking starts, a new kinematic target must leave the snapshot restorable.
        // This angle exposes a residual rotation from the native basis decomposition.
        byte[] beforeRotation = _clientDriver.Api.SpaceSnapshot(_clientSpace);
        PhysicsServer2D.BodySetState(_clientSpinner, PhysicsServer2D.BodyState.Transform, new Transform2D(0.2f, SpinnerAt));
        Check("changing only a kinematic rotation preserves local rollback topology",
            beforeRotation.Length > 0 && _clientDriver.Api.SpaceRestore(_clientSpace, beforeRotation));
        PhysicsServer2D.BodySetState(_clientSpinner, PhysicsServer2D.BodyState.Transform, new Transform2D(0f, SpinnerAt));

        _server.PlayerJoined += player =>
        {
            _serverPawnBody = MakeBall(_serverSpace, PawnStart);
            _serverPawn = _server.Server!.AddEntity<TestPawn>(e => e.NetId.Value = 11);
            _serverPawn.AttachBody(_serverDriver, _serverPawnBody);
            _server.Server.AddController<TestController>(player, _serverPawn);
        };

        _client.Connected += () =>
        {
            // Keep a few inputs in flight on loopback so a divergent acknowledgement exercises replay.
            _client.Client!.PreferredBufferTimeLowest = 0.075f;
            _client.Client.PreferredBufferTimeHighest = 0.125f;

            // The host sends the pawn; the owning client predicts it, so it needs a real body to simulate,
            // starting where the host says the pawn is.
            _client.Client!.GetEntities<TestPawn>().SubscribeToConstructed(pawn =>
            {
                _clientPawnBody = MakeBall(_clientSpace, new Vector2(pawn.PosX.Value, pawn.PosY.Value));
                pawn.AttachBody(_clientDriver, _clientPawnBody);
                _clientPawn = pawn;
            }, callOnExisting: true);
            _client.Client.GetEntities<JoltLNBodyEntity>().SubscribeToConstructed(entity =>
            {
                _crateEntities++;
                if (entity.NetId.Value == 7)
                {
                    _clientCrateEntity = (TestFollower)entity;
                }
                if (entity.NetId.Value == 8)
                {
                    _clientSpinnerEntity = (TestFollower)entity;
                }
            }, callOnExisting: true);
            _client.Client.GetEntities<JoltLNPhysicsTicker>().SubscribeToConstructed(_ => _tickerEntities++, callOnExisting: true);
        };

        Error host = _server.Host(0, loopbackOnly: true);
        int port = _server.BoundPort;
        Check("host starts on an ephemeral loopback port", host == Error.Ok && port > 0);
        if (host == Error.Ok && port > 0)
        {
            GD.Print($"[joltln] bound UDP port {port}");
            Error join = _client.Join("127.0.0.1", port);
            Check("client begins connecting to the bound host port", join == Error.Ok);
            _started = join == Error.Ok;
        }
        if (!_started) Complete();
    }

    public override void _ExitTree() => Cleanup();

    public override void _PhysicsProcess(double delta)
    {
        if (!_started || _finished)
        {
            return;
        }
        int frame = _frames + 1;
        if (frame == TeleportFrame)
        {
            _rewindsBeforeTeleport = _clientDriver.Rollbacks;
        }
        if (frame == ChurnTeleport)
        {
            _fallbackBeforeChurn = _clientDriver.FallbackCorrections;
        }
        if (frame >= ChurnStart && frame <= ChurnEnd)
        {
            if (_churnBody.IsValid)
            {
                PhysicsServer2D.FreeRid(_churnBody);
            }
            _churnBody = PhysicsServer2D.BodyCreate();
            PhysicsServer2D.BodySetSpace(_churnBody, _clientSpace);
        }
        if ((frame == TeleportFrame || frame == ChurnTeleport) && _serverPawnBody.IsValid)
        {
            // Something only the host knows about: its pawn is suddenly further along.
            PhysicsServer2D.BodySetState(_serverPawnBody, PhysicsServer2D.BodyState.Transform,
                new Transform2D(0, BodyPosition(_serverPawnBody) + new Vector2(TeleportBy, 0)));
        }
        _server.Update();
        _client.Update();
        _frames++;

        if (_clientPawn != null && _clientDriver.FallbackCorrections > _fallbackBeforeChurn && _frames > ChurnTeleport && _firstFallbackFrame == 0)
        {
            _firstFallbackFrame = _frames;
            _fallbackAtUsec = Time.GetTicksUsec();
            _fallbackVisualOffset = BodyPosition(_clientPawnBody).DistanceTo(_clientPawn.PresentationTransform.Origin);
            _churnBodySurvived = PhysicsServer2D.BodyGetSpace(_churnBody) == _clientSpace;
        }
        if (_fallbackAtUsec != 0 && Time.GetTicksUsec() - _fallbackAtUsec >= 250_000 && _clientPawn != null)
        {
            _settledVisualOffset = Mathf.Min(_settledVisualOffset, BodyPosition(_clientPawnBody).DistanceTo(_clientPawn.PresentationTransform.Origin));
        }

        if (_clientSpinnerEntity != null)
        {
            // Turned the short way round, the interpolated angle travels exactly as far as it gets: every
            // step is the same way. Lerping across the -Pi/Pi seam instead sweeps it back through a whole
            // turn at every crossing, so it travels much further than it gets. The synced angle keeps
            // growing past whole turns instead of staying inside one.
            float angle = _clientSpinnerEntity.InterpolatedAngle;
            if (_haveLastClientAngle)
            {
                _angleTravelled += Mathf.Abs(angle - _lastClientAngle);
            }
            _lastClientAngle = angle;
            _haveLastClientAngle = true;
            _maxClientAngle = Mathf.Max(_maxClientAngle, Mathf.Abs(_clientSpinnerEntity.Angle.Value));
        }

        if (!_crateFellWithTheHost && _clientCrateEntity != null)
        {
            Vector2 clientCrate = BodyPosition(_clientCrate);
            Vector2 presentation = _clientCrateEntity.InterpolatedPosition;
            // Jolt reaches a kinematic target on a physics step. The presentation target
            // sampled after Update can already be ahead of the last completed step.
            if (_previousCratePresentation is Vector2 previous &&
                PhysicsServer2D.BodyGetMode(_clientCrate) == PhysicsServer2D.BodyMode.Kinematic &&
                clientCrate.Y > CrateStart.Y + 20f && clientCrate.Y < -60f)
            {
                Vector2 closest = Geometry2D.GetClosestPointToSegment(clientCrate, previous, presentation);
                _crateFellWithTheHost = clientCrate.DistanceTo(closest) < 2f;
            }
            _previousCratePresentation = presentation;
        }
        if (_frames == 40)
            GD.Print($"[joltln] at frame 40: crate host {BodyPosition(_serverCrate)}, client {BodyPosition(_clientCrate)}; crate entities {_crateEntities}, tickers {_tickerEntities}");

        bool bothPawns = _serverPawnBody.IsValid && _clientPawnBody.IsValid;
        float gap = bothPawns ? BodyPosition(_clientPawnBody).X - BodyPosition(_serverPawnBody).X : 0f;
        if (_frames == TeleportFrame - 10)
        {
            GD.Print($"[joltln] pawn before the host's change: host {BodyPosition(_serverPawnBody)}, client {BodyPosition(_clientPawnBody)}, gap {gap:0.00}");
        }
        // The client runs a few ticks ahead of the host, so its pawn leads by that many ticks of travel.
        if (_frames > TeleportFrame + 20 && (_frames < ChurnStart || _frames > ChurnEnd + 15) && bothPawns)
        {
            _minGap = Mathf.Min(_minGap, gap);
            _maxGap = Mathf.Max(_maxGap, gap);
            if (TryGetPredictionError(out int inputLead, out float error))
            {
                _alignedSamples++;
                if (inputLead > 0)
                {
                    _positiveInputLeadSamples++;
                }
                _maxAlignedError = Mathf.Max(_maxAlignedError, error);
            }
        }
        if (_frames >= TeleportFrame && _frames < ChurnStart && _rewoundAt == 0 &&
            _clientDriver.Rollbacks > _rewindsBeforeTeleport)
        {
            _rewoundAt = _frames;
        }

        if (_clientDriver.Corrections != _correctionsSeen)
        {
            _correctionsSeen = _clientDriver.Corrections;
            if (_frames > TeleportFrame && _correctedAt == 0)
            {
                _correctedAt = _frames;
            }
            GD.Print($"[joltln] frame {_frames}, correction {_correctionsSeen}: host pawn {BodyPosition(_serverPawnBody)}, client pawn {BodyPosition(_clientPawnBody)}, gap {gap:0.00}");
        }

        if (_frames == 60)
        {
            Check("client is connected", _client.IsConnected);
            GD.Print($"[joltln] at 1s: client server-tick {_client.Client?.ServerTick}, steps host {_serverDriver.Steps}, client {_clientDriver.Steps}, crate entity on the client {Describe(_clientCrateEntity)}");
        }
        if (_frames >= RunFrames)
        {
            Finish();
        }
    }

    private void Finish()
    {
        _finished = true;
        Vector2 serverCrate = BodyPosition(_serverCrate);
        Vector2 clientCrate = BodyPosition(_clientCrate);
        GD.Print($"[joltln] crate: host {serverCrate}, client {clientCrate}");
        Check("host crate fell onto the ground", serverCrate.Y > -60f && serverCrate.Y < -20f);
        Check("the host announced the crate that was registered before it started, under its id", _clientCrateEntity != null);
        Check("the client's crate fell with the host's, not by its own simulation", _crateFellWithTheHost);
        Check("the client's crate is kinematic and rests where the host's does",
            PhysicsServer2D.BodyGetMode(_clientCrate) == PhysicsServer2D.BodyMode.Kinematic && clientCrate.DistanceTo(serverCrate) < 3f);

        GD.Print($"[joltln] spinner: the client's interpolated angle travelled {_angleTravelled:0.0} rad to get {_lastClientAngle:0.0} rad; furthest synced angle {_maxClientAngle:0.0} rad");
        Check("the client's spinner turns the short way round", _lastClientAngle > 4f * Mathf.Tau && _angleTravelled < 1.25f * _lastClientAngle);
        Check("the spinner's synced angle is not wrapped to a single turn", _maxClientAngle > 4f * Mathf.Tau);

        Check("host created the pawn", _serverPawn != null && _serverPawnBody.IsValid);
        Vector2 serverPawn = BodyPosition(_serverPawnBody);
        Vector2 clientPawn = BodyPosition(_clientPawnBody);
        GD.Print($"[joltln] pawn: host {serverPawn}, client {clientPawn}");
        Check("host pawn moved sideways under the client's input", serverPawn.X > PawnStart.X + PawnSpeed * 2f);
        // The ball's centre comes to rest one radius above the crate's.
        Check("host pawn is on the ground", Mathf.Abs(serverPawn.Y - (serverCrate.Y + 10f)) < 2f);
        Check("the host and client own distinct pawn and follower RIDs in their own spaces",
            _serverSpace != _clientSpace && _serverPawnBody.IsValid && _clientPawnBody.IsValid &&
            _serverPawnBody != _clientPawnBody && _serverCrate != _clientCrate &&
            PhysicsServer2D.BodyGetSpace(_serverPawnBody) == _serverSpace &&
            PhysicsServer2D.BodyGetSpace(_clientPawnBody) == _clientSpace &&
            PhysicsServer2D.BodyGetSpace(_serverCrate) == _serverSpace &&
            PhysicsServer2D.BodyGetSpace(_clientCrate) == _clientSpace);
        GD.Print($"[joltln] after the host moved its pawn alone at frame {TeleportFrame}: first correction at frame {_correctedAt}, first rewind at frame {_rewoundAt}; the client's lead then stayed between {_minGap:0.00} and {_maxGap:0.00} px");
        Check("the client prediction agrees with authority at its own tick",
            TryGetPredictionError(out int _, out float error) && error < 8f && Mathf.Abs(clientPawn.Y - serverPawn.Y) < 2f);
        GD.Print($"[joltln] {_alignedSamples} tick-aligned samples, {_positiveInputLeadSamples} with input lead, max X error {_maxAlignedError:F2} px");
        Check("after host-only moves, pending inputs account for the pawn's prediction lead",
            _alignedSamples >= 60 && _positiveInputLeadSamples >= 30 && _maxAlignedError < 8f);
        Check("the client corrected its prediction to the host's state", _correctedAt > TeleportFrame && _correctedAt < TeleportFrame + 60);

        GD.Print($"[joltln] steps: host {_serverDriver.Steps}, client {_clientDriver.Steps}; client rollbacks rewound {_clientDriver.Rollbacks}, confirmed {_clientDriver.ConfirmedRollbacks}, corrections {_clientDriver.Corrections}, unresolved {_clientDriver.UnresolvedRollbacks}");
        Check("both worlds stepped", _serverDriver.Steps > 100 && _clientDriver.Steps > 100);
        Check("the client restored and replayed the host teleport before topology churn",
            _rewoundAt >= TeleportFrame && _rewoundAt < TeleportFrame + 60);
        Check("a confirmed prediction is not simulated again", _clientDriver.ConfirmedRollbacks > _clientDriver.Rollbacks);
        Check("a host correction arrives while the client is still changing topology",
            _firstFallbackFrame > ChurnTeleport && _firstFallbackFrame <= ChurnEnd);
        Check("a refused restore leaves the newly spawned body in the live world",
            _clientDriver.UnresolvedRollbacks > 0 && _churnBodySurvived);
        Check("the correction moves the physics body while the visual starts close to its old pose", _fallbackVisualOffset > 20f);
        Check("the visual settles back onto the corrected physics pose", _settledVisualOffset < 0.1f);
        Check("nothing went non-finite", float.IsFinite(serverPawn.X) && float.IsFinite(clientPawn.Y));
        if (_clientPawn != null && _client.Client != null && _clientCrateEntity != null)
        {
            JoltLNEcsSimulationChecks.CheckFullWindow(_clientDriver, _client.Client, _clientPawn, _clientCrate,
                target => _clientCrateEntity.ReplayTarget = target, Check);
        }

        Complete();
    }

    private void Complete()
    {
        Cleanup();
        GD.Print(_fails == 0 ? "[joltln] ALL PASSED" : $"[joltln] {_fails} FAILED");
        GetTree().Quit(_fails);
    }

    private void Cleanup()
    {
        if (_cleanedUp)
        {
            return;
        }
        _cleanedUp = true;
        _client?.Dispose();
        _server?.Dispose();
        if (_churnBody.IsValid) PhysicsServer2D.FreeRid(_churnBody);
        foreach (Rid body in _bodies)
        {
            PhysicsServer2D.FreeRid(body);
        }
        foreach (Rid shape in _shapes)
        {
            PhysicsServer2D.FreeRid(shape);
        }
        if (_serverSpace.IsValid) PhysicsServer2D.FreeRid(_serverSpace);
        if (_clientSpace.IsValid) PhysicsServer2D.FreeRid(_clientSpace);
    }

    private bool TryGetPredictionError(out int inputLead, out float error)
    {
        inputLead = 0;
        error = float.PositiveInfinity;
        if (_clientPawn == null || _client.Client is not ClientEntityManager client)
        {
            return false;
        }

        // Tick advances after the live step. Compare the current prediction to the position
        // transmitted for the acknowledged input tick, then account for each pending input.
        inputLead = unchecked((short)(client.Tick - 1 - client.LastProcessedTick));
        if (inputLead < 0 || inputLead >= JoltLNPhysicsDriver.SnapshotCapacity)
        {
            return false;
        }
        JoltLNBodyState2D authority = _clientPawn.ReadAuthoritativeState();
        float expected = authority.PosX + inputLead * authority.VelX / client.Tickrate;
        error = Mathf.Abs(BodyPosition(_clientPawnBody).X - expected);
        return true;
    }

    private static Vector2 BodyPosition(Rid body) => PhysicsServer2D.BodyGetDirectState(body).Transform.Origin;

    private static string Describe(JoltLNBodyEntity? entity) =>
        entity == null ? "none" : $"net id {entity.NetId.Value}, pos {entity.PosX.Value:0.##},{entity.PosY.Value:0.##}";

    private void MakeGround(Rid space)
    {
        Rid ground = PhysicsServer2D.BodyCreate();
        PhysicsServer2D.BodySetMode(ground, PhysicsServer2D.BodyMode.Static);
        Rid shape = PhysicsServer2D.RectangleShapeCreate();
        PhysicsServer2D.ShapeSetData(shape, new Vector2(6000, 20));
        PhysicsServer2D.BodyAddShape(ground, shape);
        PhysicsServer2D.BodySetSpace(ground, space);
        _bodies.Add(ground);
        _shapes.Add(shape);
    }

    // The player's body is a ball: a box pushed along the floor tips over and bounces, a ball keeps a
    // steady height, which is what the gap between host and client is measured against.
    private Rid MakeBody(Rid space, Vector2 at, bool ball = false)
    {
        Rid body = PhysicsServer2D.BodyCreate();
        PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
        Rid shape = ball ? PhysicsServer2D.CircleShapeCreate() : PhysicsServer2D.RectangleShapeCreate();
        if (ball)
        {
            PhysicsServer2D.ShapeSetData(shape, 10f);
        }
        else
        {
            PhysicsServer2D.ShapeSetData(shape, new Vector2(20, 20));
        }
        PhysicsServer2D.BodyAddShape(body, shape);
        PhysicsServer2D.BodySetSpace(body, space);
        PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, new Transform2D(0, at));
        _bodies.Add(body);
        _shapes.Add(shape);
        return body;
    }

    private Rid MakeBall(Rid space, Vector2 at) => MakeBody(space, at, ball: true);

    private void Check(string name, bool ok)
    {
        if (!ok)
        {
            _fails++;
        }
        GD.Print((ok ? "PASS " : "FAIL ") + name);
    }
}
