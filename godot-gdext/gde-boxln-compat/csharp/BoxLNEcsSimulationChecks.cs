using System;
using System.Collections.Generic;
using Friflo.Engine.ECS;
using Friflo.Engine.ECS.Systems;
using Godot;

#nullable enable

namespace Gde.BoxLN;

/// <summary>In-engine BoxLN checks driven by Friflo systems and native RIDs.</summary>
public static class BoxLNEcsSimulationChecks
{
    private const float Delta = 1f / 60f;
    private const uint CheckpointTick = 4;
    private const uint LastTick = 12;

    public static void Run2D(Action<string, bool> check) => Run(is3D: false, check);
    public static void Run3D(Action<string, bool> check) => Run(is3D: true, check);

    private static void Run(bool is3D, Action<string, bool> check)
    {
        ArgumentNullException.ThrowIfNull(check);
        string label = is3D ? "Box3D ECS" : "Box2D ECS";
        void Check(string name, bool passed) => check($"{label}: {name}", passed);

        Box2DRollbackApi? box2D = is3D ? null : Box2DRollbackApi.GetInstance();
        GodotObject? box3D = is3D && Engine.HasSingleton("Box3DPhysicsServer3D")
            ? Engine.GetSingleton("Box3DPhysicsServer3D") : null;
        bool available = is3D ? box3D?.HasMethod("space_snapshot") == true : box2D?.IsAvailable == true;
        Check("live rollback backend is available", available);
        if (!available)
        {
            return;
        }

        using var prediction = new Simulation(is3D, box2D, box3D);
        using var authority = new Simulation(is3D, box2D, box3D);
        Entity local = prediction.Spawn(new Vector3(2, 3, 0));
        Entity host = authority.Spawn(new Vector3(2, 3, 0));
        Binding original = local.GetComponent<Binding>();
        var inputHistory = new BoxLNInputBuffer<Vector3>(16);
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

        BoxLNBodyState3D predictedAtCheckpoint = prediction.State(local);
        Check("input and fixed stepping move the ECS pose on the expected axes",
            predictedAtCheckpoint.Position.X > initial.Position.X + 0.05f &&
            (is3D ? predictedAtCheckpoint.Position.Z > 0.02f : predictedAtCheckpoint.Position.Z == 0) &&
            Nearly(predictedAtCheckpoint, prediction.NativeState(local)));

        object? checkpoint = prediction.Physics.Capture();
        Check("physics checkpoint captures the ECS-driven space", checkpoint != null);
        if (checkpoint == null)
        {
            return;
        }

        try
        {
            var hostAtCheckpoint = authority.State(host);
            authority.Correct(host, hostAtCheckpoint with
            {
                Position = hostAtCheckpoint.Position + new Vector3(2, 0, is3D ? 0.5f : 0),
                Rotation = (new Quaternion(Vector3.Back, 0.2f) * hostAtCheckpoint.Rotation).Normalized(),
            });
            BoxLNBodyState3D authoritative = authority.State(host);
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
            BoxLNBodyState3D beforeRefusal = prediction.State(local);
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
        finally
        {
            (checkpoint as IDisposable)?.Dispose();
        }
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

    private static bool Nearly(in BoxLNBodyState3D a, in BoxLNBodyState3D b) => a.Matches(b, 0.02f, 0.05f);

    private struct Binding : IComponent
    {
        public Rid Body;
        public Rid Shape;
    }

    private struct Pose : IComponent { public BoxLNBodyState3D State; }
    private struct Input : IComponent { public Vector3 Velocity; }
    private struct Correction : IComponent { public BoxLNBodyState3D State; }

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

    private sealed class StepPhysics(BoxLNPhysicsSpace physics) : BaseSystem
    {
        protected override void OnUpdateGroup() => physics.Step(Tick.deltaTime);
    }

    private sealed class PullPose(BoxLNPhysicsSpace physics) : QuerySystem<Binding, Pose>
    {
        protected override void OnUpdate() => Query.ForEachEntity(
            (ref Binding binding, ref Pose pose, Entity _) => pose.State = physics.Read(binding.Body));
    }

    private sealed class ApplyCorrection(BoxLNPhysicsSpace physics) : QuerySystem<Binding, Correction>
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
        public BoxLNPhysicsSpace Physics { get; }
        public int BodyCount => _store.Query<Binding>().Count;

        public Simulation(bool is3D, Box2DRollbackApi? box2D, GodotObject? box3D)
        {
            _is3D = is3D;
            _space = is3D ? PhysicsServer3D.SpaceCreate() : PhysicsServer2D.SpaceCreate();
            if (is3D) PhysicsServer3D.SpaceSetActive(_space, false);
            else PhysicsServer2D.SpaceSetActive(_space, false);
            Physics = new BoxLNPhysicsSpace(_space, box2D, box3D);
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
            Correct(entity, new BoxLNBodyState3D(position, Quaternion.Identity, Vector3.Zero, Vector3.Back * 0.4f));
            return entity;
        }

        public void Tick(Entity entity, uint tick, Vector3 input)
        {
            entity.GetComponent<Input>().Velocity = input;
            _tick.Update(new UpdateTick(Delta, tick * Delta));
        }

        public void Correct(Entity entity, BoxLNBodyState3D state)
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

        public BoxLNBodyState3D State(Entity entity) => entity.GetComponent<Pose>().State;
        public BoxLNBodyState3D NativeState(Entity entity) => Physics.Read(entity.GetComponent<Binding>().Body);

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
