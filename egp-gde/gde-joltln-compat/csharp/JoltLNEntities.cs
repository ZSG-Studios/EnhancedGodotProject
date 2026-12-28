// Entity classes that put Jolt bodies on LiteEntitySystem.
//
// LiteEntitySystem predicts and rolls back its own entities, but its documentation is explicit that
// full rigid-body prediction does not work out of the box: rewinding a physics engine needs control
// it usually does not expose. The Jolt snapshot API is that control, and these three classes are
// where the two meet:
//
//   JoltLNPhysicsTicker  steps the Jolt world once per logic tick and hands rollbacks to the driver
//   JoltLNBodyEntity     a body the host simulates and everyone else sees interpolated (a crate)
//   JoltLNPawn           a body a player controls; predicted on that player's client
//
// The game registers them in its own entity type map, for example:
//   new EntityTypesMap<GameEntities>()
//       .Register(GameEntities.Ticker,      e => new JoltLNPhysicsTicker(e))
//       .Register(GameEntities.Crate,       e => new JoltLNBodyEntity(e))
//       .Register(GameEntities.Player,      e => new MyPlayerPawn(e))      // a JoltLNPawn subclass
//       .Register(GameEntities.Controller,  e => new MyPlayerController(e))
using System;
using Godot;
using LiteEntitySystem;

#nullable enable

namespace Gde.JoltLN
{
    /// <summary>A 2D body's simulation state at one tick.</summary>
    public struct JoltLNBodyState2D
    {
        public uint NetId;
        public float PosX, PosY;
        /// <summary>
        /// Rotation in radians. States written by the host are not wrapped to a single turn: each one
        /// lies within half a turn of the one before it, so interpolating between two of them turns the
        /// short way round. Use <see cref="WrapAngle"/> for the rotation in the range -Pi..Pi.
        /// </summary>
        public float Rotation;
        public float VelX, VelY;
        /// <summary>Angular velocity in radians per second.</summary>
        public float AngVel;

        /// <summary>The same state in the shim's wire format (rotation around Z).</summary>
        public JoltLNBodyState ToWire() => new JoltLNBodyState
        {
            NetId = NetId, PosX = PosX, PosY = PosY, RotZ = Rotation, RotW = 1f, VelX = VelX, VelY = VelY, AngVelZ = AngVel,
        };

        /// <summary>Builds a 2D state from the wire format.</summary>
        public static JoltLNBodyState2D FromWire(in JoltLNBodyState wire) => new JoltLNBodyState2D
        {
            NetId = wire.NetId, PosX = wire.PosX, PosY = wire.PosY, Rotation = wire.RotZ, VelX = wire.VelX, VelY = wire.VelY, AngVel = wire.AngVelZ,
        };

        /// <summary>A rotation in radians, in the range -Pi..Pi.</summary>
        public static float WrapAngle(float angle) => Mathf.Wrap(angle, -Mathf.Pi, Mathf.Pi);

        /// <summary>The same rotation as <paramref name="angle"/>, moved by whole turns to lie within half a turn of <paramref name="reference"/>.</summary>
        public static float UnwrapAngle(float reference, float angle) => reference + Mathf.Wrap(angle - reference, -Mathf.Pi, Mathf.Pi);

        /// <summary>
        /// True when both states put the body in the same place, closely enough that simulating on from
        /// either gives the same result. Positions are compared with <paramref name="positionTolerance"/>
        /// (units) and angles with a fortieth of it; velocities with <paramref name="velocityTolerance"/>
        /// (units per second) and angular velocities with a twentieth of it.
        /// </summary>
        public bool Matches(in JoltLNBodyState2D other, float positionTolerance, float velocityTolerance)
        {
            float dx = PosX - other.PosX, dy = PosY - other.PosY;
            float dvx = VelX - other.VelX, dvy = VelY - other.VelY;
            return dx * dx + dy * dy <= positionTolerance * positionTolerance
                && Math.Abs(WrapAngle(Rotation - other.Rotation)) <= positionTolerance * 0.025f
                && dvx * dvx + dvy * dvy <= velocityTolerance * velocityTolerance
                && Math.Abs(AngVel - other.AngVel) <= velocityTolerance * 0.05f;
        }
    }

    /// <summary>
    /// A body simulated by the host and shown interpolated everywhere else.
    /// The game registers a Jolt body under the same <see cref="NetId"/> on every peer; the
    /// <see cref="JoltLNPhysicsDriver"/> moves data between the body and this entity.
    /// </summary>
    public class JoltLNBodyEntity : EntityLogic
    {
        /// <summary>Identifies the body this entity stands for. Chosen by the game, identical on every peer.</summary>
        public SyncVar<uint> NetId;

        /// <summary>X position of the body centre, in simulation units. Interpolated for rendering.</summary>
        [SyncVarFlags(SyncFlags.Interpolated)]
        public SyncVar<float> PosX;

        /// <summary>Y position of the body centre, in simulation units. Interpolated for rendering.</summary>
        [SyncVarFlags(SyncFlags.Interpolated)]
        public SyncVar<float> PosY;

        /// <summary>Rotation in radians. Interpolated for rendering. Turns the short way round between two states; see <see cref="JoltLNBodyState2D.Rotation"/>.</summary>
        [SyncVarFlags(SyncFlags.Interpolated)]
        public SyncVar<float> Angle;

        /// <summary>Linear velocity along X. Sent so a client can continue a body's motion briefly when states are late.</summary>
        public SyncVar<float> VelX;

        /// <summary>Linear velocity along Y.</summary>
        public SyncVar<float> VelY;

        /// <summary>Angular velocity in radians per second.</summary>
        public SyncVar<float> AngVel;

        /// <summary>Position smoothed for rendering. On the host it is the current position.</summary>
        public Vector2 InterpolatedPosition => new(PosX.InterpolatedValue, PosY.InterpolatedValue);

        /// <summary>Rotation smoothed for rendering. On the host it is the current rotation.</summary>
        public float InterpolatedAngle => Angle.InterpolatedValue;

        public JoltLNBodyEntity(EntityParams entityParams) : base(entityParams) { }

        internal virtual void WriteSimulationState(in JoltLNBodyState3D state) => WriteState(state.To2D());

        internal virtual JoltLNBodyState3D ReadPresentationState() => JoltLNBodyState3D.From2D(new JoltLNBodyState2D
        {
            PosX = InterpolatedPosition.X, PosY = InterpolatedPosition.Y, Rotation = InterpolatedAngle,
        });

        /// <summary>
        /// Host side: copies a simulated body's state into the synchronized fields.
        /// <see cref="NetId"/> is not among them: it names the body and is set once when the entity is created.
        /// </summary>
        public void WriteState(in JoltLNBodyState2D state)
        {
            PosX.Value = state.PosX;
            PosY.Value = state.PosY;
            Angle.Value = JoltLNBodyState2D.UnwrapAngle(Angle.Value, state.Rotation);
            VelX.Value = state.VelX;
            VelY.Value = state.VelY;
            AngVel.Value = state.AngVel;
        }

        /// <summary>The last state the host confirmed, without smoothing.</summary>
        public JoltLNBodyState2D ReadAuthoritativeState()
        {
            JoltLNBodyState2D state = default;
            state.NetId = NetId.Value;
            state.PosX = PosX.Value;
            state.PosY = PosY.Value;
            state.Rotation = Angle.Value;
            state.VelX = VelX.Value;
            state.VelY = VelY.Value;
            state.AngVel = AngVel.Value;
            return state;
        }
    }

    /// <summary>
    /// A body a player controls. The owning client predicts it with the real Jolt simulation and the
    /// <see cref="JoltLNPhysicsDriver"/> corrects it on rollback; other clients see it interpolated.
    /// The game subclasses this with its own state and registers the subclass in its entity type map.
    /// </summary>
    public abstract class JoltLNPawn : PawnLogic
    {
        /// <summary>Identifies the body this pawn stands for. Identical on every peer.</summary>
        public SyncVar<uint> NetId;

        /// <summary>X position of the body centre. Interpolated for remote viewers.</summary>
        [SyncVarFlags(SyncFlags.Interpolated)]
        public SyncVar<float> PosX;

        /// <summary>Y position of the body centre. Interpolated for remote viewers.</summary>
        [SyncVarFlags(SyncFlags.Interpolated)]
        public SyncVar<float> PosY;

        /// <summary>Rotation in radians. Interpolated for remote viewers; turns the short way round.</summary>
        [SyncVarFlags(SyncFlags.Interpolated)]
        public SyncVar<float> Angle;

        /// <summary>Linear velocity along X.</summary>
        public SyncVar<float> VelX;

        /// <summary>Linear velocity along Y.</summary>
        public SyncVar<float> VelY;

        /// <summary>Angular velocity in radians per second.</summary>
        public SyncVar<float> AngVel;

        /// <summary>Position smoothed for rendering. On the host it is the current position.</summary>
        public Vector2 InterpolatedPosition => new(PosX.InterpolatedValue, PosY.InterpolatedValue);

        /// <summary>Rotation smoothed for rendering.</summary>
        public float InterpolatedAngle => Angle.InterpolatedValue;

        /// <summary>The Jolt body this pawn drives, on this peer.</summary>
        public Rid Body { get; private set; }

        /// <summary>The driver stepping the world this pawn's body lives in, once attached.</summary>
        public JoltLNPhysicsDriver? Driver { get; private set; }

        /// <summary>The rollback API of the physics server, for game code that wants to snapshot or step something itself.</summary>
        protected JoltLNRollbackApi? Api => Driver?.Api;

        /// <summary>The body's mode as the game created it. A client switches the body to kinematic while the pawn belongs to another player.</summary>
        internal int SimulatedMode;

        /// <summary>True while the driver keeps this pawn's body kinematic and moves it from the host's state.</summary>
        internal bool IsFollower;

        /// <summary>True once the host gave this pawn its ticker.</summary>
        internal bool HasTicker;

        protected JoltLNPawn(EntityParams entityParams) : base(entityParams) { }

        /// <summary>
        /// Connects a Jolt body on this peer to the pawn. Call it on every peer that has the body:
        /// on the host, and on a client when the pawn is constructed there.
        /// </summary>
        public void AttachBody(JoltLNPhysicsDriver driver, Rid body)
        {
            Driver = driver;
            Body = body;
            SimulatedMode = driver.ReadMode(body);
            driver.RegisterPawn(this);
        }

        /// <summary>Stops driving the body. Call before freeing its RID.</summary>
        public void DetachBody() => Driver?.UnregisterPawn(this);

        internal void ClearBody()
        {
            Driver = null;
            Body = default;
            IsFollower = false;
        }

        /// <summary>
        /// Applies this tick's input to <see cref="Body"/>. Called by the driver right before it steps
        /// the world, once per logic tick, including every replayed tick of a rollback. Read the input
        /// from the controller at call time (for example <c>((MyController)Controller).CurrentInput</c>);
        /// do not store it in <c>Update()</c>, because replay order is not guaranteed to match.
        /// Must be a pure function of the input and the body: no effects, no wall-clock time, no randomness.
        /// </summary>
        protected internal abstract void ApplyCurrentInput();

        /// <summary>Host side: copies the simulated body's state into the synchronized fields, except <see cref="NetId"/>.</summary>
        internal void WriteState(in JoltLNBodyState2D state)
        {
            PosX.Value = state.PosX;
            PosY.Value = state.PosY;
            Angle.Value = JoltLNBodyState2D.UnwrapAngle(Angle.Value, state.Rotation);
            VelX.Value = state.VelX;
            VelY.Value = state.VelY;
            AngVel.Value = state.AngVel;
        }

        /// <summary>The last state the host confirmed, without smoothing.</summary>
        internal JoltLNBodyState2D ReadAuthoritativeState()
        {
            JoltLNBodyState2D state = default;
            state.NetId = NetId.Value;
            state.PosX = PosX.Value;
            state.PosY = PosY.Value;
            state.Rotation = Angle.Value;
            state.VelX = VelX.Value;
            state.VelY = VelY.Value;
            state.AngVel = AngVel.Value;
            return state;
        }

        /// <summary>World-space pose for a separate visual node. Physics is corrected immediately.</summary>
        public Transform2D PresentationTransform => ReadPresentationPose().Transform2D;

        internal JoltLNBodyState3D ReadPresentationPose() => Driver?.ReadPresentationPose(this)
            ?? throw new InvalidOperationException("Attach a body before reading its presentation pose.");

        internal virtual void WriteSimulationState(in JoltLNBodyState3D state) => WriteState(state.To2D());
        internal virtual JoltLNBodyState3D ReadSimulationState() => JoltLNBodyState3D.From2D(ReadAuthoritativeState());
        internal virtual JoltLNBodyState3D ReadFollowerState() => JoltLNBodyState3D.From2D(new JoltLNBodyState2D
        {
            PosX = InterpolatedPosition.X, PosY = InterpolatedPosition.Y, Rotation = InterpolatedAngle,
        });
    }

    /// <summary>
    /// Steps a Jolt world on LiteEntitySystem's logic ticks and hands rollbacks to the
    /// <see cref="JoltLNPhysicsDriver"/>. The driver creates them: one owned by the host for its world,
    /// and one for each pawn, owned by that pawn's player, because LiteEntitySystem only re-runs
    /// entities the local player owns during a rollback.
    /// </summary>
    [EntityFlags(EntityFlags.Updateable | EntityFlags.UpdateOnClient)]
    public class JoltLNPhysicsTicker : EntityLogic
    {
        // A local change marker keeps the ticker eligible for each incoming authority state.
        private SyncVar<ushort> _steppedTick;

        public JoltLNPhysicsTicker(EntityParams entityParams) : base(entityParams) { }

        protected override void Update()
        {
            base.Update();
            // Only a ticker owned by this peer steps its world: the host's own, and the local player's on a client.
            if (!IsLocalControlled || !JoltLNPhysicsDriver.TryGet(EntityManager, out JoltLNPhysicsDriver driver))
            {
                return;
            }
            if (EntityManager.IsClient)
            {
                // LiteEntitySystem clears its work set during rollback and can apply several
                // snapshots before the next live tick. Re-enroll even when replay is skipped.
                _steppedTick.Value = unchecked((ushort)(_steppedTick.Value + 1));
            }
            if (EntityManager.InRollBackState)
            {
                driver.ReplayTick(EntityManager);
                return;
            }
            driver.LogicTick(EntityManager);
        }

        /// <summary>
        /// LiteEntitySystem is about to replay the inputs the host has not acknowledged yet. The driver
        /// decides at the first replayed tick whether the world goes back first; nothing has been rewound yet.
        /// </summary>
        protected override void OnBeforeRollback()
        {
            base.OnBeforeRollback();
            if (IsLocalControlled && JoltLNPhysicsDriver.TryGet(EntityManager, out JoltLNPhysicsDriver driver))
            {
                driver.BeginRollback(ClientManager.RawServerTick);
            }
        }
    }
}
