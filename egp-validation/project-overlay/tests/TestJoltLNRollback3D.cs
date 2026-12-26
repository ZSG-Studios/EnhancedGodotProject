#nullable enable
using System;
using System.Collections.Generic;
using Gde.JoltLN;
using Godot;
using LiteEntitySystem;

public partial class TestJoltLNRollback3D : Node
{
    private const int TeleportFrame = 130;
    private const int ChurnStart = 170, ChurnTeleport = 180, ChurnEnd = 210;
    private const uint LocalPawnId = 11, RemotePawnId = 12;
    private const float Step = 1f / 60f;
    private const float Speed = 3f, SpinPerTick = 4f * Step, TeleportDistance = 2f;
    private readonly List<Rid> _bodies = new();
    private readonly List<Rid> _shapes = new();
    private readonly List<Rid> _spaces = new();
    private JoltLNSession? _server, _client;
    private JoltLNPhysicsDriver _serverDriver = null!, _clientDriver = null!;
    private TestPawn? _clientPawn;
    private TestFollower? _crateEntity;
    private Rid _hostPawnBody, _hostCrate, _clientCrate, _hostRemotePawn, _clientRemotePawn, _churnBody;
    private int _firstFallbackDuringChurn, _fallbackBeforeChurn;
    private int _frame, _checked, _failed, _correctedAt;
    private bool _cleanedUp;
    private float _firstVisualOffset, _settledVisualOffset = float.PositiveInfinity;
    private float _teleportZ, _largestSpinArcError;
    private ushort _firstSpinSample, _lastSpinSample;
    private int _spinSamples, _interiorSpinSamples, _rewindsBeforeTeleport;
    private ulong _teleportObservedAt;

    private enum EntityId : ushort { Ticker, Crate, Pawn, Controller }

    private struct MoveInput
    {
        public float X;
    }

    private sealed class TestPawn(EntityParams parameters) : JoltLNPawn3D(parameters)
    {
        public Action<ushort>? BeforeStep;

        protected internal override void ApplyCurrentInput()
        {
            BeforeStep?.Invoke(EntityManager.Tick);
            if (Controller is TestController controller)
            {
                Vector3 velocity = PhysicsServer3D.BodyGetDirectState(Body).LinearVelocity;
                velocity.X = controller.CurrentInput.X * Speed;
                PhysicsServer3D.BodySetState(Body, PhysicsServer3D.BodyState.LinearVelocity, velocity);
            }
        }
    }

    private sealed class TestController(EntityParams parameters) : HumanControllerLogic<MoveInput, TestPawn>(parameters)
    {
        protected override void VisualUpdate()
        {
            base.VisualUpdate();
            if (IsClient)
            {
                ModifyPendingInput() = new MoveInput { X = 1 };
            }
        }
    }

    private sealed class TestFollower(EntityParams parameters) : JoltLNBodyEntity3D(parameters)
    {
        public Func<JoltLNBodyState3D, JoltLNBodyState3D>? ReplayTarget;
        internal override JoltLNBodyState3D ReadPresentationState()
        {
            JoltLNBodyState3D state = base.ReadPresentationState();
            return ReplayTarget?.Invoke(state) ?? state;
        }
    }

    private static EntityTypesMap Types() => new EntityTypesMap<EntityId>()
        .Register(EntityId.Ticker, e => new JoltLNPhysicsTicker(e))
        .Register<JoltLNBodyEntity3D>(EntityId.Crate, e => new TestFollower(e))
        .Register(EntityId.Pawn, e => new TestPawn(e))
        .Register(EntityId.Controller, e => new TestController(e));

    public override void _Ready()
    {
        JoltLNRollbackApi? api = JoltLNRollbackApi.GetInstance(is3D: true);
        if (!Check("the Jolt 3D server exposes live snapshots", api != null))
        {
            Finish();
            return;
        }
        try
        {
            TestNativeSnapshots(api!);
            TestAreaAndMeshSnapshots(api!);
            StartLoopback();
        }
        catch (Exception exception)
        {
            GD.PushError(exception.ToString());
            Check("test setup completes", false);
            Finish();
        }
    }

    private void TestNativeSnapshots(JoltLNRollbackApi api)
    {
        Rid space = NewSpace();
        Rid other = NewSpace();
        Rid floor = MakeGround(space);
        Rid ball = NewBody(space, new Vector3(0, 3, 0), PhysicsServer3D.BodyMode.Rigid, Sphere());
        Rid joint = PhysicsServer3D.JointCreate();
        try
        {
            PhysicsServer3D.JointMakePin(joint, floor, Vector3.Up, ball, Vector3.Zero);
            StepSpace(api, space);
            Transform3D before = Pose(ball);
            byte[] first = api.SpaceSnapshot(space);
            if (!Check("Jolt captures a packed snapshot of the floor, sphere, and pin joint", first.Length > 0)) return;
            for (int i = 0; i < 30; i++)
            {
                StepSpace(api, space);
            }
            Transform3D target = Pose(ball);
            Check("the world moved after capture", before.Origin.DistanceTo(target.Origin) > 0.2f);
            Check("a snapshot is refused by a different space", !api.SpaceRestore(other, first));
            if (!Check("the original space restores the snapshot", api.SpaceRestore(space, first))) return;
            Check("Godot's direct body state sees the restored transform", Pose(ball).IsEqualApprox(before));
            for (int i = 0; i < 30; i++)
            {
                StepSpace(api, space);
            }
            Check("replaying the pinned body reaches the original final transform", Pose(ball).IsEqualApprox(target));

            using var query = PhysicsRayQueryParameters3D.Create(new Vector3(10, 4, 0), new Vector3(10, -4, 0));
            using var hit = PhysicsServer3D.SpaceGetDirectState(space).IntersectRay(query);
            Check("a ray returns the original Godot floor RID after restore", hit.TryGetValue("rid", out Variant rid) && rid.AsRid() == floor);

            Rid added = NewBody(space, new Vector3(15, 3, 0), PhysicsServer3D.BodyMode.Rigid, Sphere());
            Transform3D pose = Pose(added);
            Check("changed topology refuses the old snapshot", !api.SpaceRestore(space, first));
            Check("a refused snapshot leaves the added body unchanged", Pose(added).IsEqualApprox(pose));
        }
        finally
        {
            PhysicsServer3D.FreeRid(joint);
        }
    }

    private void TestAreaAndMeshSnapshots(JoltLNRollbackApi api)
    {
        Rid space = NewSpace();
        Rid area = PhysicsServer3D.AreaCreate();
        Rid meshShape = PhysicsServer3D.ConcavePolygonShapeCreate();
        _shapes.Add(meshShape);
        using var meshData = new Godot.Collections.Dictionary
        {
            ["faces"] = new Vector3[] { new(-3, 0, -3), new(3, 0, -3), new(0, 0, 3) },
            ["backface_collision"] = false,
        };
        PhysicsServer3D.ShapeSetData(meshShape, meshData);
        Rid mesh = NewBody(space, Vector3.Zero, PhysicsServer3D.BodyMode.Static, meshShape);
        Rid visitor = NewBody(space, new Vector3(0, 2, 0), PhysicsServer3D.BodyMode.Rigid, Sphere());
        try
        {
            PhysicsServer3D.AreaAddShape(area, Sphere(1f));
            PhysicsServer3D.AreaSetTransform(area, new Transform3D(Basis.Identity, new Vector3(0, 2, 0)));
            int enters = 0, exits = 0;
            PhysicsServer3D.AreaSetMonitorCallback(area, Callable.From<int, Rid, ulong, int, int>((status, body, _, _, _) =>
            {
                if (body == visitor)
                {
                    if (status == (int)PhysicsServer3D.AreaBodyStatus.Added) enters++;
                    else exits++;
                }
            }));
            PhysicsServer3D.AreaSetSpace(area, space);
            StepSpace(api, space);
            Check("a Jolt 3D area sees the visitor", enters == 1 && exits == 0);
            using var ray = PhysicsRayQueryParameters3D.Create(new Vector3(0.5f, 4, -1), new Vector3(0.5f, -1, -1));
            using var before = PhysicsServer3D.SpaceGetDirectState(space).IntersectRay(ray);
            Check("the concave test fixture is queryable before capture", before.TryGetValue("rid", out Variant beforeRid) && beforeRid.AsRid() == mesh);
            Transform3D visitorAtCapture = Pose(visitor);
            var outside = new Transform3D(Basis.Identity, new Vector3(5, 2, 0));
            byte[] checkpoint = api.SpaceSnapshot(space);
            if (!Check("the area and concave mesh can be snapshotted", checkpoint.Length > 0)) return;
            PhysicsServer3D.BodySetState(visitor, PhysicsServer3D.BodyState.Transform, outside);
            StepSpace(api, space);
            Check("moving the visitor emits one exit", enters == 1 && exits == 1);
            bool restored = api.SpaceRestore(space, checkpoint);
            Check("the checkpoint restores the visitor without emitting callbacks",
                restored && Pose(visitor).IsEqualApprox(visitorAtCapture) && enters == 1 && exits == 1);
            if (!restored) return;
            StepSpace(api, space);
            Check("stepping the restored overlap emits no duplicate entrance", enters == 1 && exits == 1);
            PhysicsServer3D.BodySetState(visitor, PhysicsServer3D.BodyState.Transform, outside);
            StepSpace(api, space);
            Check("leaving the restored overlap emits one exit on the replayed timeline", enters == 1 && exits == 2);
            // Restoring the snapshot also preserves the original collider's query geometry.
            using var hit = PhysicsServer3D.SpaceGetDirectState(space).IntersectRay(ray);
            Check("a concave shape remains queryable after replay", hit.TryGetValue("rid", out Variant rid) && rid.AsRid() == mesh);
        }
        finally
        {
            PhysicsServer3D.FreeRid(area);
        }
    }

    private void StartLoopback()
    {
        Rid hostSpace = NewSpace(), clientSpace = NewSpace();
        MakeGround(hostSpace);
        MakeGround(clientSpace);
        _server = new JoltLNSession(Types);
        _client = new JoltLNSession(Types);
        _serverDriver = new JoltLNPhysicsDriver();
        _clientDriver = new JoltLNPhysicsDriver();
        AddChild(_serverDriver);
        AddChild(_clientDriver);
        _serverDriver.Bind3D(_server, hostSpace);
        _clientDriver.Bind3D(_client, clientSpace);

        _hostCrate = NewBody(hostSpace, new Vector3(-3, 3, 0), PhysicsServer3D.BodyMode.Kinematic, Sphere());
        _clientCrate = NewBody(clientSpace, new Vector3(-3, 3, 0), PhysicsServer3D.BodyMode.Rigid, Sphere());
        _serverDriver.RegisterBody(_hostCrate, 7);
        _clientDriver.RegisterBody(_clientCrate, 7);

        _server.PlayerJoined += player =>
        {
            _hostPawnBody = NewBody(hostSpace, new Vector3(0, 3, 0), PhysicsServer3D.BodyMode.Rigid, Sphere());
            var pawn = _server.Server!.AddEntity<TestPawn>(e => e.NetId.Value = LocalPawnId);
            pawn.AttachBody(_serverDriver, _hostPawnBody);
            _server.Server.AddController<TestController>(player, pawn);
        };
        _client.Connected += () =>
        {
            _client.Client!.GetEntities<TestPawn>().SubscribeToConstructed(pawn =>
            {
                Rid body = NewBody(clientSpace, pawn.ReadAuthoritativeState().Position, PhysicsServer3D.BodyMode.Rigid, Sphere());
                pawn.AttachBody(_clientDriver, body);
                if (pawn.NetId.Value == RemotePawnId)
                {
                    _clientRemotePawn = body;
                }
                else
                {
                    _clientPawn = pawn;
                }
            }, callOnExisting: true);
            _client.Client.GetEntities<JoltLNBodyEntity3D>().SubscribeToConstructed(body => _crateEntity = (TestFollower)body, callOnExisting: true);
        };
        Error host = _server.Host(0, loopbackOnly: true);
        int port = _server.BoundPort;
        if (!Check("the Jolt 3D host starts on an ephemeral loopback port", host == Error.Ok && port > 0))
        {
            Finish();
            return;
        }
        GD.Print($"[joltln3d] bound UDP port {port}");
        if (!Check("the Jolt 3D client starts on the bound host port", _client.Join("127.0.0.1", port) == Error.Ok))
        {
            Finish();
            return;
        }

        _hostRemotePawn = NewBody(hostSpace, new Vector3(-8, 3, 0), PhysicsServer3D.BodyMode.Rigid, Sphere());
        var remotePawn = _server.Server!.AddEntity<TestPawn>(e => e.NetId.Value = RemotePawnId);
        remotePawn.BeforeStep = tick => PhysicsServer3D.BodySetState(_hostCrate, PhysicsServer3D.BodyState.Transform,
            new Transform3D(new Basis(Vector3.Up, SpinPerTick * tick), new Vector3(-3, 3, 0)));
        remotePawn.AttachBody(_serverDriver, _hostRemotePawn);
    }

    public override void _ExitTree() => Cleanup();

    public override void _PhysicsProcess(double delta)
    {
        if (_server == null || _client == null)
        {
            return;
        }
        _frame++;
        if (_frame >= ChurnStart && _frame <= ChurnEnd)
        {
            if (_churnBody.IsValid)
            {
                PhysicsServer3D.FreeRid(_churnBody);
            }
            _churnBody = PhysicsServer3D.BodyCreate();
            PhysicsServer3D.BodySetSpace(_churnBody, _clientDriver.Space);
        }
        if (_frame == ChurnTeleport && _hostPawnBody.IsValid)
        {
            _fallbackBeforeChurn = _clientDriver.FallbackCorrections;
            Transform3D pose = Pose(_hostPawnBody);
            pose.Origin += Vector3.Right;
            PhysicsServer3D.BodySetState(_hostPawnBody, PhysicsServer3D.BodyState.Transform, pose);
        }
        if (_frame == TeleportFrame && _hostPawnBody.IsValid)
        {
            _rewindsBeforeTeleport = _clientDriver.Rollbacks;
            Transform3D hostPose = Pose(_hostPawnBody);
            hostPose.Origin += new Vector3(0, 0, TeleportDistance);
            _teleportZ = hostPose.Origin.Z;
            PhysicsServer3D.BodySetState(_hostPawnBody, PhysicsServer3D.BodyState.Transform, hostPose);
        }
        _server.Update();
        _client.Update();
        if (_frame > ChurnTeleport && _frame <= ChurnEnd && _clientDriver.FallbackCorrections > _fallbackBeforeChurn && _firstFallbackDuringChurn == 0)
        {
            _firstFallbackDuringChurn = _frame;
        }
        if (_crateEntity != null && _client.Client is ClientEntityManager client)
        {
            SampleFollowerArc(client);
        }
        SampleCorrection();
        if (_frame < 260)
        {
            return;
        }
        Check("the 3D client created its predicted pawn and preregistered follower", _clientPawn != null && _crateEntity?.NetId.Value == 7);
        Check("a remote pawn is a kinematic follower and ends at the host pose",
            _clientRemotePawn.IsValid && PhysicsServer3D.BodyGetMode(_clientRemotePawn) == PhysicsServer3D.BodyMode.Kinematic &&
            Pose(_clientRemotePawn).Origin.DistanceTo(Pose(_hostRemotePawn).Origin) < 0.05f);
        Check("the 3D client applies fallback correction before body churn stops",
            _firstFallbackDuringChurn > ChurnTeleport && _firstFallbackDuringChurn <= ChurnEnd);
        Check("the host and client own distinct pawn and follower RIDs in their own spaces",
            _serverDriver.Space != _clientDriver.Space && _hostPawnBody.IsValid && _clientPawn != null &&
            _clientPawn.Body.IsValid && _hostPawnBody != _clientPawn.Body && _hostCrate != _clientCrate &&
            PhysicsServer3D.BodyGetSpace(_hostPawnBody) == _serverDriver.Space &&
            PhysicsServer3D.BodyGetSpace(_clientPawn.Body) == _clientDriver.Space &&
            PhysicsServer3D.BodyGetSpace(_hostCrate) == _serverDriver.Space &&
            PhysicsServer3D.BodyGetSpace(_clientCrate) == _clientDriver.Space);
        Check("a refused restore preserves the newly spawned 3D body",
            _clientDriver.UnresolvedRollbacks > 0 && _churnBody.IsValid &&
            PhysicsServer3D.BodyGetSpace(_churnBody) == _clientDriver.Space);
        Check("the 3D follower is kinematic", PhysicsServer3D.BodyGetMode(_clientCrate) == PhysicsServer3D.BodyMode.Kinematic);
        Check("the spinning follower interpolates without a quaternion sign jump",
            _spinSamples >= 60 && (_lastSpinSample - _firstSpinSample) * SpinPerTick >= Mathf.Tau
            && _interiorSpinSamples >= 3 && _largestSpinArcError < 0.015f);
        Check("the 3D owner corrects a host-only teleport", _correctedAt > TeleportFrame && _correctedAt < TeleportFrame + 30);
        Check("the 3D world designates an exact rewind and skips confirmed replays",
            _clientDriver.Rollbacks > 0 && _clientDriver.ConfirmedRollbacks > _clientDriver.Rollbacks);
        if (_clientPawn != null)
        {
            var network = _client.Client!;
            int pending = unchecked((short)(network.Tick - 1 - network.LastProcessedTick));
            JoltLNBodyState3D authority = _clientPawn.ReadAuthoritativeState();
            Vector3 current = Pose(_clientPawn.Body).Origin;
            Vector3 expected = authority.Position + pending * authority.LinearVelocity / network.Tickrate;
            GD.Print($"[joltln3d] pending inputs {pending}, tick-aligned error {current.DistanceTo(expected):F3}");
            Check("corrected physics still predicts ahead of the acknowledged tick",
                pending > 0 && pending < JoltLNPhysicsDriver.SnapshotCapacity && current.X > authority.Position.X
                && current.DistanceTo(expected) < 0.15f);
            Check("visual smoothing preserves the first rendered pose then converges",
                _firstVisualOffset > 0.5f && _settledVisualOffset < 0.01f);
            if (_crateEntity != null)
            {
                JoltLNEcsSimulationChecks.CheckFullWindow(_clientDriver, network, _clientPawn, _clientCrate,
                    target => _crateEntity.ReplayTarget = target, (label, passed) => Check(label, passed));
            }
        }
        GD.Print($"[joltln3d] first correction {_correctedAt}, visual offset {_firstVisualOffset:F3}, settled Z offset {_settledVisualOffset:F3}, {_spinSamples} spin samples ({_interiorSpinSamples} between their endpoints), max shortest-arc excess {_largestSpinArcError:F3}, exact replays {_clientDriver.Rollbacks}, confirmed {_clientDriver.ConfirmedRollbacks}, fallback {_clientDriver.FallbackCorrections}");
        Finish();
    }

    private void SampleFollowerArc(ClientEntityManager client)
    {
        ushort start = client.RawServerTick;
        ushort end = client.RawTargetServerTick;
        if (start < 20 || end == start)
        {
            return;
        }

        // Use the actual snapshot pair the client is interpolating. A long update can
        // consume several states, so the prior rendered frame is not a valid endpoint.
        Quaternion from = new(Vector3.Up, SpinPerTick * start);
        Quaternion to = new(Vector3.Up, SpinPerTick * end);
        Quaternion actual = _crateEntity!.InterpolatedTransform.Basis.GetRotationQuaternion();
        float fromDistance = AngleBetween(from, actual);
        float toDistance = AngleBetween(actual, to);
        float arcExcess = fromDistance + toDistance - AngleBetween(from, to);
        _largestSpinArcError = Mathf.Max(_largestSpinArcError, arcExcess);
        if (fromDistance > 0.005f && toDistance > 0.005f)
        {
            _interiorSpinSamples++;
        }
        if (_spinSamples++ == 0)
        {
            _firstSpinSample = start;
        }
        _lastSpinSample = end;
    }

    private static float AngleBetween(Quaternion a, Quaternion b) =>
        2 * Mathf.Acos(Mathf.Clamp(Mathf.Abs(a.Dot(b)), 0, 1));

    private void SampleCorrection()
    {
        if (_clientPawn == null || _frame <= TeleportFrame)
        {
            return;
        }
        float z = Pose(_clientPawn.Body).Origin.Z;
        if (Mathf.Abs(z - _teleportZ) >= 0.05f)
        {
            return;
        }
        float offset = Mathf.Abs(_clientPawn.PresentationTransform3D.Origin.Z - z);
        if (_correctedAt == 0 && _clientDriver.Rollbacks > _rewindsBeforeTeleport)
        {
            _correctedAt = _frame;
            _teleportObservedAt = Time.GetTicksUsec();
            _firstVisualOffset = offset;
        }
        if (_teleportObservedAt != 0 && Time.GetTicksUsec() - _teleportObservedAt >= 250_000)
        {
            _settledVisualOffset = Mathf.Min(_settledVisualOffset, offset);
        }
    }

    private Rid NewSpace()
    {
        Rid space = PhysicsServer3D.SpaceCreate();
        _spaces.Add(space);
        return space;
    }

    private Rid MakeGround(Rid space)
    {
        Rid shape = PhysicsServer3D.BoxShapeCreate();
        PhysicsServer3D.ShapeSetData(shape, new Vector3(50, 0.5f, 10));
        _shapes.Add(shape);
        return NewBody(space, new Vector3(0, -0.5f, 0), PhysicsServer3D.BodyMode.Static, shape);
    }

    private Rid Sphere(float radius = 0.25f)
    {
        Rid shape = PhysicsServer3D.SphereShapeCreate();
        PhysicsServer3D.ShapeSetData(shape, radius);
        _shapes.Add(shape);
        return shape;
    }

    private Rid NewBody(Rid space, Vector3 position, PhysicsServer3D.BodyMode mode, Rid shape)
    {
        Rid body = PhysicsServer3D.BodyCreate();
        _bodies.Add(body);
        PhysicsServer3D.BodySetMode(body, mode);
        PhysicsServer3D.BodyAddShape(body, shape);
        PhysicsServer3D.BodySetSpace(body, space);
        PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.Transform, new Transform3D(Basis.Identity, position));
        return body;
    }

    private static void StepSpace(JoltLNRollbackApi api, Rid space)
    {
        if (!api.SpaceStep(space, Step)) throw new InvalidOperationException("Jolt refused the 3D fixture step.");
    }

    private static Transform3D Pose(Rid body) => PhysicsServer3D.BodyGetDirectState(body).Transform;

    private bool Check(string label, bool passed)
    {
        _checked++;
        if (!passed)
        {
            _failed++;
        }
        GD.Print((passed ? "PASS " : "FAIL ") + label);
        return passed;
    }

    private void Finish()
    {
        Cleanup();
        GD.Print($"[joltln3d] {_checked - _failed}/{_checked} passed");
        GetTree().Quit(_failed);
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
        _server = _client = null;
        if (_churnBody.IsValid)
        {
            PhysicsServer3D.FreeRid(_churnBody);
        }
        foreach (Rid body in _bodies)
        {
            PhysicsServer3D.FreeRid(body);
        }
        foreach (Rid shape in _shapes)
        {
            PhysicsServer3D.FreeRid(shape);
        }
        foreach (Rid space in _spaces)
        {
            PhysicsServer3D.FreeRid(space);
        }
    }
}
