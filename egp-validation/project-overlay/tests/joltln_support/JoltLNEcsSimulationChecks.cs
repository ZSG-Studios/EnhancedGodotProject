using System;
using System.Collections.Generic;
using System.Reflection;
using Friflo.Engine.ECS;
using Friflo.Engine.ECS.Systems;
using Godot;
using LiteEntitySystem;

#nullable enable

namespace Gde.JoltLN;

/// <summary>In-engine JoltLN checks driven by Friflo systems and native RIDs.</summary>
public static class JoltLNEcsSimulationChecks
{
    private const float Delta = 1f / 60f;
    private const uint CheckpointTick = 4;
    private const uint LastTick = 12;

    public static void Run2D(Action<string, bool> check) => Run(is3D: false, check);
    public static void Run3D(Action<string, bool> check) => Run(is3D: true, check);

    // Run after the live assertions. Keep delivery paused while exercising the real driver with a full pending window.
    internal static void CheckFullWindow(JoltLNPhysicsDriver driver, ClientEntityManager manager, JoltLNPawn pawn, Rid follower,
        Action<Func<JoltLNBodyState3D, JoltLNBodyState3D>?> setFollowerTarget, Action<string, bool> check)
    {
        const int pending = 64;
        const ushort acknowledged = ushort.MaxValue - 31;
        const BindingFlags instancePrivate = BindingFlags.Instance | BindingFlags.NonPublic;
        Type driverType = typeof(JoltLNPhysicsDriver);
        var tickField = typeof(EntityManager).GetField("_tick", instancePrivate)!;
        var mode = typeof(EntityManager).GetProperty(nameof(EntityManager.UpdateMode))!;
        var capture = driverType.GetMethod("Capture", instancePrivate)!;
        var step = driverType.GetMethod("StepTick", instancePrivate)!;
        var begin = driverType.GetMethod("BeginReplay", instancePrivate)!;
        var replayActive = driverType.GetField("_replayActive", instancePrivate)!;
        var physics = new JoltLNPhysicsSpace(driver.Space, driver.Api);
        ushort oldTick = manager.Tick;
        UpdateMode oldMode = manager.UpdateMode;
        try
        {
            JoltLNBodyState3D atAcknowledgement = physics.Read(pawn.Body);
            JoltLNBodyState3D followerStart = physics.Read(follower);
            var followerPositions = new Vector3[pending];
            Vector3 targetShift = driver.Is3D ? Vector3.Back * 0.05f : Vector3.Down * 0.5f;
            capture.Invoke(driver, [acknowledged]);
            long stepsBefore = driver.Steps;
            mode.SetValue(manager, UpdateMode.Normal);
            for (int offset = 1; offset <= pending; offset++)
            {
                tickField.SetValue(manager, unchecked((ushort)(acknowledged + offset)));
                Vector3 targetPosition = followerStart.Position + targetShift * offset;
                setFollowerTarget(state => state with { Position = targetPosition });
                step.Invoke(driver, [manager]);
                followerPositions[offset - 1] = physics.Read(follower).Position;
            }
            check("64 pending prediction ticks step across the ushort boundary",
                driver.Steps - stepsBefore == pending && manager.Tick < acknowledged);

            JoltLNBodyState3D corrected = atAcknowledgement with
            {
                Position = atAcknowledgement.Position + Vector3.Right * (driver.Is3D ? 2f : 40f),
            };
            pawn.WriteSimulationState(corrected);
            int rewindsBefore = driver.Rollbacks;
            int correctionsBefore = driver.Corrections;
            begin.Invoke(driver, [acknowledged, true]);
            bool rewound = driver.Rollbacks == rewindsBefore + 1;
            check("a divergent acknowledgement survives the full window and restores its local snapshot",
                rewound && driver.Corrections == correctionsBefore + 1 && Nearly(physics.Read(pawn.Body), corrected));
            if (!rewound) return;

            stepsBefore = driver.Steps;
            bool followersMatch = true;
            setFollowerTarget(state => state with { Position = followerStart.Position - targetShift * pending });
            // ReplayTick normally sets this when accepting a corrected network state. The fixture chose its own acknowledgement.
            replayActive.SetValue(driver, true);
            mode.SetValue(manager, UpdateMode.PredictionRollback);
            for (int offset = 1; offset <= pending; offset++)
            {
                tickField.SetValue(manager, unchecked((ushort)(acknowledged + offset)));
                driver.ReplayTick(manager);
                followersMatch &= physics.Read(follower).Position.DistanceTo(followerPositions[offset - 1]) < 0.02f;
            }
            check("all 64 recorded moving follower targets survive correction and replay",
                followersMatch && followerPositions[^1].DistanceTo(followerPositions[0]) > targetShift.Length() * 10f);
            check("the driver replays all 64 wrapped ticks from the corrected state",
                driver.Steps - stepsBefore == pending && physics.Read(pawn.Body).Position.X > corrected.Position.X);
        }
        finally
        {
            setFollowerTarget(null);
            replayActive.SetValue(driver, false);
            tickField.SetValue(manager, oldTick);
            mode.SetValue(manager, oldMode);
        }
    }

    private static void Run(bool is3D, Action<string, bool> check)
    {
        ArgumentNullException.ThrowIfNull(check);
        string label = is3D ? "Jolt 3D ECS" : "Jolt 2D ECS";
        void Check(string name, bool passed) => check($"{label}: {name}", passed);

        JoltLNRollbackApi? api = JoltLNRollbackApi.GetInstance(is3D);
        Check("live Jolt rollback backend is available", api != null);
        if (api == null)
        {
            return;
        }

        using var prediction = new Simulation(api);
        using var authority = new Simulation(api);
        Entity local = prediction.Spawn(new Vector3(2, 3, 0));
        Entity host = authority.Spawn(new Vector3(2, 3, 0));
        Binding original = local.GetComponent<Binding>();
        var inputHistory = new JoltLNInputBuffer<Vector3>(16);
        var initial = prediction.State(local);
        Check("entity owns the body, shape and initial pose", prediction.Owns(local) &&
            Nearly(initial, prediction.NativeState(local)));

        for (uint tick = 1; tick <= CheckpointTick; tick++)
        {
            Vector3 input = InputAt(tick, is3D);
            inputHistory.Store(tick, input);
            prediction.Tick(local, tick, input);
            authority.Tick(host, tick, input);
        }

        JoltLNBodyState3D predictedAtCheckpoint = prediction.State(local);
        Check("input and fixed stepping move the ECS pose on the expected axes",
            predictedAtCheckpoint.Position.X > initial.Position.X + 0.05f &&
            (is3D ? predictedAtCheckpoint.Position.Z > 0.02f : predictedAtCheckpoint.Position.Z == 0) &&
            Nearly(predictedAtCheckpoint, prediction.NativeState(local)));

        byte[]? checkpoint = prediction.Physics.Capture();
        Check("physics checkpoint captures the ECS-driven space", checkpoint != null);
        if (checkpoint == null)
        {
            return;
        }

        var hostAtCheckpoint = authority.State(host);
        authority.Correct(host, hostAtCheckpoint with
        {
            Position = hostAtCheckpoint.Position + new Vector3(2, 0, is3D ? 0.5f : 0),
            Rotation = (new Quaternion(Vector3.Back, 0.2f) * hostAtCheckpoint.Rotation).Normalized(),
        });
        JoltLNBodyState3D authoritative = authority.State(host);
        for (uint tick = CheckpointTick + 1; tick <= LastTick; tick++)
        {
            Vector3 input = InputAt(tick, is3D);
            inputHistory.Store(tick, input);
            prediction.Tick(local, tick, input);
            authority.Tick(host, tick, input);
        }
        Check("independent authoritative and predicted worlds diverge",
            !Nearly(prediction.State(local), authority.State(host)));

        bool restored = prediction.Restore(checkpoint);
        Check("restore resynchronizes the checkpoint pose through Godot before the next step",
            restored && Nearly(prediction.State(local), predictedAtCheckpoint) &&
            Nearly(prediction.NativeState(local), predictedAtCheckpoint));
        Check("restore preserves the entity's original body and shape RIDs", restored && prediction.Owns(local) &&
            local.GetComponent<Binding>().Body == original.Body && local.GetComponent<Binding>().Shape == original.Shape);
        if (!restored)
        {
            return;
        }

        prediction.Correct(local, authoritative);
        Check("the authoritative correction reaches both the body and the ECS pose",
            Nearly(prediction.State(local), authoritative) && Nearly(prediction.NativeState(local), authoritative));
        bool replayed = true;
        for (uint tick = CheckpointTick + 1; tick <= LastTick; tick++)
        {
            if (!inputHistory.TryGet(tick, out Vector3 input))
            {
                replayed = false;
                break;
            }
            prediction.Tick(local, tick, input);
        }
        Check("replaying retained ECS input matches the independent authoritative world",
            replayed && Nearly(prediction.State(local), authority.State(host)) &&
            Nearly(prediction.State(local), prediction.NativeState(local)));

        Entity spawned = prediction.Spawn(new Vector3(40, 3, 0));
        JoltLNBodyState3D beforeRefusal = prediction.State(local);
        Check("changed topology refuses an old checkpoint and leaves both entities in place",
            !prediction.Restore(checkpoint) && prediction.Owns(spawned) &&
            Nearly(beforeRefusal, prediction.State(local)) && Nearly(beforeRefusal, prediction.NativeState(local)));

        var lateAuthority = authoritative with { Position = authoritative.Position + Vector3.Right };
        prediction.Correct(local, beforeRefusal.ApplyError(authoritative, lateAuthority));
        Check("live-world fallback applies the authority error without removing the spawned body",
            prediction.Owns(spawned) &&
            prediction.State(local).Position.IsEqualApprox(beforeRefusal.Position + Vector3.Right) &&
            Nearly(prediction.State(local), prediction.NativeState(local)));
        prediction.Despawn(spawned);
        Check("despawn removes the entity and leaves the remaining ECS body able to step",
            spawned.IsNull && prediction.BodyCount == 1 &&
            StepRemaining(prediction, local, is3D));
    }

    private static bool StepRemaining(Simulation simulation, Entity actor, bool is3D)
    {
        Vector3 before = simulation.State(actor).Position;
        simulation.Tick(actor, LastTick + 1, InputAt(LastTick + 1, is3D));
        return simulation.State(actor).Position.X > before.X &&
            Nearly(simulation.State(actor), simulation.NativeState(actor));
    }

    private static Vector3 InputAt(uint tick, bool is3D) =>
        new(tick % 3 == 0 ? 3 : 2, 0, is3D ? 1 : 0);

    private static bool Nearly(in JoltLNBodyState3D a, in JoltLNBodyState3D b) => a.Matches(b, 0.02f, 0.05f);

    private struct Binding : IComponent
    {
        public Rid Body;
        public Rid Shape;
    }

    private struct Pose : IComponent { public JoltLNBodyState3D State; }
    private struct Input : IComponent { public Vector3 Velocity; }
    private struct Correction : IComponent { public JoltLNBodyState3D State; }

    private sealed class ApplyInput(bool is3D) : QuerySystem<Binding, Input>
    {
        protected override void OnUpdate()
        {
            Query.ForEachEntity((ref Binding binding, ref Input input, Entity _) =>
            {
                if (is3D)
                {
                    PhysicsServer3D.BodySetState(binding.Body, PhysicsServer3D.BodyState.LinearVelocity, input.Velocity);
                }
                else
                {
                    PhysicsServer2D.BodySetState(binding.Body, PhysicsServer2D.BodyState.LinearVelocity,
                        new Vector2(input.Velocity.X, input.Velocity.Y));
                }
            });
        }
    }

    private sealed class StepPhysics(JoltLNPhysicsSpace physics) : BaseSystem
    {
        protected override void OnUpdateGroup() => physics.Step(Tick.deltaTime);
    }

    private sealed class PullPose(JoltLNPhysicsSpace physics) : QuerySystem<Binding, Pose>
    {
        protected override void OnUpdate() => Query.ForEachEntity(
            (ref Binding binding, ref Pose pose, Entity _) => pose.State = physics.Read(binding.Body));
    }

    private sealed class ApplyCorrection(JoltLNPhysicsSpace physics) : QuerySystem<Binding, Correction>
    {
        protected override void OnUpdate() => Query.ForEachEntity(
            (ref Binding binding, ref Correction correction, Entity _) => physics.Write(binding.Body, correction.State));
    }

    private sealed class Simulation : IDisposable
    {
        private readonly EntityStore _store = new();
        private readonly SystemRoot _tick;
        private readonly SystemRoot _sync;
        private readonly Rid _space;
        private readonly bool _is3D;
        public JoltLNPhysicsSpace Physics { get; }
        public int BodyCount => _store.Query<Binding>().Count;

        public Simulation(JoltLNRollbackApi api)
        {
            bool is3D = api.Is3D;
            _is3D = is3D;
            _space = is3D ? PhysicsServer3D.SpaceCreate() : PhysicsServer2D.SpaceCreate();
            if (is3D) PhysicsServer3D.SpaceSetActive(_space, false);
            else PhysicsServer2D.SpaceSetActive(_space, false);
            Physics = new JoltLNPhysicsSpace(_space, api);
            _tick = new SystemRoot(_store);
            _tick.Add(new ApplyInput(is3D));
            _tick.Add(new StepPhysics(Physics));
            _tick.Add(new PullPose(Physics));
            _sync = new SystemRoot(_store);
            _sync.Add(new ApplyCorrection(Physics));
            _sync.Add(new PullPose(Physics));
        }

        public Entity Spawn(Vector3 position)
        {
            Rid body, shape;
            var entity = _store.CreateEntity(new Pose(), new Input());
            if (_is3D)
            {
                body = PhysicsServer3D.BodyCreate();
                shape = PhysicsServer3D.SphereShapeCreate();
                PhysicsServer3D.ShapeSetData(shape, 0.5f);
                PhysicsServer3D.BodySetMode(body, PhysicsServer3D.BodyMode.Rigid);
                PhysicsServer3D.BodySetParam(body, PhysicsServer3D.BodyParameter.GravityScale, 0f);
                PhysicsServer3D.BodyAddShape(body, shape);
                PhysicsServer3D.BodySetSpace(body, _space);
            }
            else
            {
                body = PhysicsServer2D.BodyCreate();
                shape = PhysicsServer2D.CircleShapeCreate();
                PhysicsServer2D.ShapeSetData(shape, 0.5f);
                PhysicsServer2D.BodySetMode(body, PhysicsServer2D.BodyMode.Rigid);
                PhysicsServer2D.BodySetParam(body, PhysicsServer2D.BodyParameter.GravityScale, 0f);
                PhysicsServer2D.BodyAddShape(body, shape);
                PhysicsServer2D.BodySetSpace(body, _space);
            }
            entity.AddComponent(new Binding { Body = body, Shape = shape });
            Correct(entity, new JoltLNBodyState3D(position, Quaternion.Identity, Vector3.Zero, Vector3.Back * 0.4f));
            return entity;
        }

        public void Tick(Entity entity, uint tick, Vector3 input)
        {
            entity.GetComponent<Input>().Velocity = input;
            _tick.Update(new UpdateTick(Delta, tick * Delta));
        }

        public void Correct(Entity entity, JoltLNBodyState3D state)
        {
            entity.AddComponent(new Correction { State = state });
            _sync.Update(new UpdateTick(0, 0));
            entity.RemoveComponent<Correction>();
        }

        public bool Restore(object image)
        {
            if (!Physics.Restore(image))
            {
                return false;
            }
            _sync.Update(new UpdateTick(0, 0));
            return true;
        }

        public JoltLNBodyState3D State(Entity entity) => entity.GetComponent<Pose>().State;
        public JoltLNBodyState3D NativeState(Entity entity) => Physics.Read(entity.GetComponent<Binding>().Body);

        public bool Owns(Entity entity)
        {
            if (entity.IsNull) return false;
            Binding binding = entity.GetComponent<Binding>();
            return binding.Body.IsValid && binding.Shape.IsValid &&
                (_is3D ? PhysicsServer3D.BodyGetSpace(binding.Body) : PhysicsServer2D.BodyGetSpace(binding.Body)) == _space;
        }

        public void Despawn(Entity entity)
        {
            Binding binding = entity.GetComponent<Binding>();
            if (_is3D)
            {
                PhysicsServer3D.BodySetSpace(binding.Body, default);
                PhysicsServer3D.FreeRid(binding.Body);
                PhysicsServer3D.FreeRid(binding.Shape);
            }
            else
            {
                PhysicsServer2D.BodySetSpace(binding.Body, default);
                PhysicsServer2D.FreeRid(binding.Body);
                PhysicsServer2D.FreeRid(binding.Shape);
            }
            entity.DeleteEntity();
        }

        public void Dispose()
        {
            var entities = new List<Entity>();
            foreach (Entity entity in _store.Query<Binding>().Entities) entities.Add(entity);
            foreach (Entity entity in entities) Despawn(entity);
            if (_is3D) PhysicsServer3D.FreeRid(_space);
            else PhysicsServer2D.FreeRid(_space);
        }
    }
}
