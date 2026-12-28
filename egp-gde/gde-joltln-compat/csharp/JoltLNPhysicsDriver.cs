using System;
using System.Collections.Generic;
using Godot;
using LiteEntitySystem;

#nullable enable

namespace Gde.JoltLN
{
    /// <summary>
    /// Node that binds a Jolt Physics 2D or 3D space to a <see cref="JoltLNSession"/>. Add one per session, hand it the
    /// space, then register bodies and attach pawns as they are created on this peer. Bodies may be
    /// registered before the session starts: the host simulates them, a client follows them.
    /// </summary>
    [GlobalClass]
    public partial class JoltLNPhysicsDriver : Node2D
    {
        /// <summary>
        /// Number of client history slots. The acknowledged tick and up to 64 pending ticks must
        /// coexist, so the ring uses the next power of two for wrap-safe masking.
        /// </summary>
        public const int SnapshotCapacity = 128;
        private const int SnapshotMask = SnapshotCapacity - 1;

        private static readonly Dictionary<EntityManager, JoltLNPhysicsDriver> Drivers = new();

        /// <summary>The driver bound to a session's entity manager. A process can hold several sessions at once, for example a host and a client in a test.</summary>
        internal static bool TryGet(EntityManager manager, out JoltLNPhysicsDriver driver) => Drivers.TryGetValue(manager, out driver!);

        private sealed class BodyEntry
        {
            public Rid Body;
            public uint NetId;
            public JoltLNBodyEntity? Entity;
            public int Mode;
            /// <summary>The host decides where this body is: it is kinematic and moved from its entity.</summary>
            public bool Follows;
        }

        /// <summary>What a client simulated for one pawn, kept per tick next to the world snapshots.</summary>
        private sealed class PredictedPawn
        {
            private readonly ushort[] _ticks = new ushort[SnapshotCapacity];
            private readonly JoltLNBodyState3D[] _states = new JoltLNBodyState3D[SnapshotCapacity];
            private readonly bool[] _valid = new bool[SnapshotCapacity];

            public Vector3 PresentationOffset;
            public Quaternion PresentationRotation = Quaternion.Identity;
            public JoltLNBodyState3D? BeforeCorrection;

            public void ApplyError(ushort? since, in JoltLNBodyState3D prediction, in JoltLNBodyState3D authority)
            {
                for (int i = 0; i < SnapshotCapacity; i++)
                {
                    int delta = since.HasValue ? Utils.SequenceDiff(_ticks[i], since.Value) : 0;
                    if (_valid[i] && delta >= 0 && delta <= ClientEntityManager.InputBufferSize)
                    {
                        _states[i] = _states[i].ApplyError(prediction, authority);
                    }
                }
            }

            public JoltLNBodyState3D Present(in JoltLNBodyState3D state) => state with
            {
                Position = state.Position + PresentationOffset,
                Rotation = (PresentationRotation * state.Rotation).Normalized(),
            };

            public void Record(ushort tick, in JoltLNBodyState3D state)
            {
                int slot = tick & SnapshotMask;
                _ticks[slot] = tick;
                _states[slot] = state;
                _valid[slot] = true;
            }

            public bool TryGet(ushort tick, out JoltLNBodyState3D state)
            {
                int slot = tick & SnapshotMask;
                if (_valid[slot] && _ticks[slot] == tick)
                {
                    state = _states[slot];
                    return true;
                }
                state = default;
                return false;
            }
        }

        private readonly Dictionary<uint, BodyEntry> _bodies = new();
        private readonly Dictionary<uint, JoltLNBodyEntity> _receivedBodies = new();
        private readonly List<JoltLNPawn> _pawns = new();
        private readonly Dictionary<JoltLNPawn, PredictedPawn> _predicted = new(ReferenceEqualityComparer.Instance);
        private readonly ushort[] _snapshotTicks = new ushort[SnapshotCapacity];
        private readonly byte[]?[] _snapshots = new byte[SnapshotCapacity][];
        private readonly ushort[] _followerTicks = new ushort[SnapshotCapacity];
        private readonly Dictionary<Rid, JoltLNBodyState3D>?[] _followerPoses = new Dictionary<Rid, JoltLNBodyState3D>?[SnapshotCapacity];

        private ushort _lastSteppedTick;
        private bool _rewindPending;
        private bool _replayActive;
        private bool _skipReplay;
        private ushort _previousServerTick;
        private EntityManager? _manager;
        private bool _wasSpaceActive;
        private ulong _lastPresentationTime;
        private bool _hasStepped;

        /// <summary>The session this driver belongs to.</summary>
        public JoltLNSession Session { get; private set; } = null!;

        /// <summary>Rollback API of the live Jolt server for the bound dimension.</summary>
        public JoltLNRollbackApi Api { get; private set; } = null!;

        /// <summary>The physics space being driven.</summary>
        public Rid Space { get; private set; }

        /// <summary>Logic ticks per second of the driven world. Fixed by the host.</summary>
        public int TickRate { get; private set; }

        /// <summary>Logic ticks stepped so far, live and replayed.</summary>
        public long Steps { get; private set; }

        /// <summary>Rollbacks on this client that rewound the world and simulated the inputs since again.</summary>
        public int Rollbacks { get; private set; }

        /// <summary>Rollbacks that placed a pawn where the host has it, the client's prediction having been wrong.</summary>
        public int Corrections { get; private set; }

        /// <summary>Rollbacks where the host's state matched the prediction: nothing was rewound or stepped again.</summary>
        public int ConfirmedRollbacks { get; private set; }

        /// <summary>Rollbacks that could not rewind to the exact acknowledged tick.</summary>
        public int UnresolvedRollbacks { get; private set; }

        /// <summary>Corrections applied to the live world when its acknowledged snapshot was unavailable.</summary>
        public int FallbackCorrections { get; private set; }

        /// <summary>Time in seconds for the presentation error to shrink to 1% of its starting value. Zero shows corrections immediately.</summary>
        public float CorrectionSmoothingSeconds { get; set; } = 0.15f;

        /// <summary>
        /// Rewind and simulate the inputs again even when the host's state confirmed the prediction.
        /// Off by default: the replay would rebuild the world that is already there. Turn it on for
        /// game logic that reads physics in <c>Update()</c> and needs every replayed tick to see its own moment.
        /// </summary>
        public bool ReplayConfirmedTicks { get; set; }

        /// <summary>
        /// How far, in simulation units, the host's position of a pawn may be from what the client
        /// simulated for the same tick for the prediction to count as confirmed. Angles get a fortieth.
        /// </summary>
        public float PositionTolerance { get; set; } = 0.05f;

        /// <summary>Same for linear velocity, in units per second. Angular velocities get a twentieth.</summary>
        public float VelocityTolerance { get; set; } = 1f;

        /// <summary>
        /// Binds the driver to a session and a space and takes stepping away from the engine.
        /// </summary>
        /// <param name="session">The session. It may not have started yet.</param>
        /// <param name="space">The Jolt 2D space. Defaults to this node's world.</param>
        public void Bind(JoltLNSession session, Rid? space = null)
        {
            BindSpace(session, space ?? GetWorld2D().Space, is3D: false);
        }

        /// <summary>Binds an explicit Jolt 3D space. Register JoltLNBodyEntity3D and use JoltLNPawn3D.</summary>
        public void Bind3D(JoltLNSession session, Rid space)
        {
            BindSpace(session, space, is3D: true);
        }

        private void BindSpace(JoltLNSession session, Rid space, bool is3D)
        {
            ArgumentNullException.ThrowIfNull(session);
            if (!space.IsValid)
            {
                throw new ArgumentException("Supply a valid physics space.", nameof(space));
            }
            var api = JoltLNRollbackApi.GetInstance(is3D)
                ?? throw new InvalidOperationException("JoltLN requires Jolt Physics on the main thread for the bound dimension.");
            if (Session != null)
            {
                Unbind();
            }
            Session = session;
            Api = api;
            Space = space;
            TickRate = session.TickRate;
            Session.Hosted += OnHosted;
            Session.Connected += OnConnected;
            Session.Closed += OnClosed;
            Session.Disconnected += OnClosed;
            Session.Updated += OnUpdated;
            _wasSpaceActive = IsSpaceActive();
            SetSpaceActive(false);
            if (Session.IsHosting)
            {
                OnHosted();
            }
            else if (Session.IsConnected)
            {
                OnConnected();
            }
        }

        public override void _ExitTree() => Unbind();

        /// <summary>
        /// Releases the bound space, restores its automatic stepping if it was active, and clears
        /// body registrations. The caller owns the session's lifetime. Repeated calls are safe.
        /// </summary>
        public void Unbind()
        {
            if (Session == null)
            {
                return;
            }
            Session.Hosted -= OnHosted;
            Session.Connected -= OnConnected;
            Session.Closed -= OnClosed;
            Session.Disconnected -= OnClosed;
            Session.Updated -= OnUpdated;
            OnClosed();
            if (_wasSpaceActive)
            {
                SetSpaceActive(true);
            }
            _bodies.Clear();
            Session = null!;
            Api = null!;
        }

        private void OnClosed()
        {
            if (_manager is ClientEntityManager client)
            {
                if (Is3D)
                {
                    UnsubscribeFromBodyEntities(client.GetEntities<JoltLNBodyEntity3D>());
                }
                else
                {
                    UnsubscribeFromBodyEntities(client.GetEntities<JoltLNBodyEntity>());
                }
            }
            if (_manager != null && Drivers.TryGetValue(_manager, out JoltLNPhysicsDriver? bound) && bound == this)
            {
                Drivers.Remove(_manager);
            }
            _manager = null;
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (pawn.IsFollower && pawn.Body.IsValid)
                {
                    SetFollower(pawn, false);
                }
                pawn.ClearBody();
            }
            _pawns.Clear();
            _predicted.Clear();
            Array.Clear(_followerPoses);
            Array.Clear(_snapshots);
            _hasStepped = _rewindPending = _replayActive = _skipReplay = false;
            _lastPresentationTime = 0;
            ForgetEntities();
        }

        private void AttachManager()
        {
            EntityManager manager = Session.Manager!;
            if (Drivers.TryGetValue(manager, out JoltLNPhysicsDriver? bound) && bound != this)
            {
                throw new InvalidOperationException("Bind a single JoltLN physics driver per session.");
            }
            _manager = manager;
            Drivers[manager] = this;
        }

        private void OnHosted()
        {
            AttachManager();
            // The host's world steps from its first tick, players or no players.
            Session.Server!.AddEntity<JoltLNPhysicsTicker>();
            ForgetEntities();
            foreach (BodyEntry entry in _bodies.Values)
            {
                Simulate(entry);
            }
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (pawn.EntityManager == Session.Manager && !pawn.IsDestroyed)
                {
                    GiveTicker(pawn);
                }
            }
        }

        private void OnConnected()
        {
            AttachManager();
            ForgetEntities();
            foreach (BodyEntry entry in _bodies.Values)
            {
                Follow(entry);
            }
            if (Is3D)
            {
                SubscribeToBodyEntities(Session.Client!.GetEntities<JoltLNBodyEntity3D>());
            }
            else
            {
                SubscribeToBodyEntities(Session.Client!.GetEntities<JoltLNBodyEntity>());
            }
        }

        private void SubscribeToBodyEntities<T>(EntityFilter<T> filter) where T : JoltLNBodyEntity
        {
            filter.SubscribeToConstructed(ResolveEntity, callOnExisting: true);
            filter.OnDestroyed += ForgetEntity;
        }

        private void UnsubscribeFromBodyEntities<T>(EntityFilter<T> filter) where T : JoltLNBodyEntity
        {
            filter.UnsubscribeToConstructed(ResolveEntity);
            filter.OnDestroyed -= ForgetEntity;
        }

        /// <summary>Entities of a previous session, if there was one, are gone with it.</summary>
        private void ForgetEntities()
        {
            _receivedBodies.Clear();
            foreach (BodyEntry entry in _bodies.Values)
            {
                if (entry.Follows && entry.Body.IsValid)
                {
                    SetMode(entry.Body, entry.Mode);
                }
                entry.Follows = false;
                entry.Entity = null;
            }
        }

        /// <summary>
        /// Registers a body the host simulates. On the host this announces it to the players; on a
        /// client the body is matched to the entity the host sends and follows it.
        /// </summary>
        /// <param name="body">The local physics body, on this peer.</param>
        /// <param name="netId">Identifies the body on every peer. Chosen by the game.</param>
        public void RegisterBody(Rid body, uint netId)
        {
            ValidateBody(body);
            UnregisterBody(netId);
            var entry = new BodyEntry { Body = body, NetId = netId, Mode = ReadMode(body) };
            _bodies[netId] = entry;
            // Before the session starts this peer is neither: Host() and Connected() sort the bodies out.
            if (Session.IsHosting)
            {
                Simulate(entry);
            }
            else if (Session.IsConnected)
            {
                Follow(entry);
                if (_receivedBodies.TryGetValue(netId, out JoltLNBodyEntity? entity) && !entity.IsDestroyed)
                {
                    entry.Entity = entity;
                }
            }
        }

        /// <summary>Forgets a body and, on the host, removes its entity.</summary>
        public void UnregisterBody(uint netId)
        {
            if (_bodies.Remove(netId, out BodyEntry? entry))
            {
                if (Session.IsHosting)
                {
                    entry.Entity?.Destroy();
                }
                if (entry.Follows && entry.Body.IsValid && entry.Mode != StaticMode)
                {
                    SetMode(entry.Body, entry.Mode);
                }
            }
        }

        internal void RegisterPawn(JoltLNPawn pawn)
        {
            if (!ContainsPawn(pawn))
            {
                _pawns.Add(pawn);
            }
            if (Session.IsHosting)
            {
                GiveTicker(pawn);
            }
        }

        internal void UnregisterPawn(JoltLNPawn pawn)
        {
            _pawns.RemoveAll(known => ReferenceEquals(known, pawn));
            _predicted.Remove(pawn);
            if (pawn.Body.IsValid)
            {
                SetFollower(pawn, false);
            }
            pawn.ClearBody();
        }

        /// <summary>
        /// Gives a pawn its ticker on the host, once. The ticker is a child of the pawn, so the
        /// player's client owns it and replays it during rollbacks.
        /// </summary>
        private void GiveTicker(JoltLNPawn pawn)
        {
            if (pawn.HasTicker)
            {
                return;
            }
            pawn.HasTicker = true;
            Session.Server!.AddEntity(pawn, (Action<JoltLNPhysicsTicker>)(ticker => { }));
        }

        private bool ContainsPawn(JoltLNPawn pawn)
        {
            foreach (JoltLNPawn known in _pawns)
            {
                if (ReferenceEquals(known, pawn))
                {
                    return true;
                }
            }
            return false;
        }

        /// <summary>Host side: the body's entity stands ready to be sent to the players.</summary>
        private void Simulate(BodyEntry entry)
        {
            entry.Entity = Is3D
                ? Session.Server!.AddEntity<JoltLNBodyEntity3D>(e => e.NetId.Value = entry.NetId)
                : Session.Server!.AddEntity<JoltLNBodyEntity>(e => e.NetId.Value = entry.NetId);
        }

        /// <summary>
        /// Client side: the host decides where this body is. Kinematic keeps gravity and contacts from
        /// moving it while the local pawns still collide with it. A static body already stays put.
        /// </summary>
        private void Follow(BodyEntry entry)
        {
            entry.Follows = true;
            if (entry.Mode == StaticMode || !entry.Body.IsValid)
            {
                return;
            }
            if (ReadMode(entry.Body) != KinematicMode)
            {
                SetMode(entry.Body, KinematicMode);
            }
        }

        private void ResolveEntity(JoltLNBodyEntity entity)
        {
            _receivedBodies[entity.NetId.Value] = entity;
            if (_bodies.TryGetValue(entity.NetId.Value, out BodyEntry? entry))
            {
                entry.Entity = entity;
            }
        }

        private void ForgetEntity(JoltLNBodyEntity entity)
        {
            uint id = entity.NetId.Value;
            if (_receivedBodies.TryGetValue(id, out JoltLNBodyEntity? known) && ReferenceEquals(known, entity))
            {
                _receivedBodies.Remove(id);
            }
            if (_bodies.TryGetValue(id, out BodyEntry? entry) && ReferenceEquals(entry.Entity, entity))
            {
                entry.Entity = null;
            }
        }

        internal void LogicTick(EntityManager manager)
        {
            if (HasStepped(manager.Tick))
            {
                return;
            }
            if (manager is ClientEntityManager client)
            {
                FinishPendingRollback(client);
                FinishPresentationCorrections();
            }
            _replayActive = false;
            TickRate = manager.Tickrate;
            StepTick(manager);
        }

        internal void BeginRollback(ushort previousServerTick)
        {
            _previousServerTick = previousServerTick;
            _rewindPending = true;
            _replayActive = false;
        }

        internal void ReplayTick(EntityManager manager)
        {
            // LiteEntitySystem first replays acknowledged inputs against the previous server state
            // for its sync callbacks. Only the second pass has both the new state and pending inputs.
            if (_rewindPending)
            {
                var client = (ClientEntityManager)manager;
                if (client.RawServerTick == _previousServerTick)
                {
                    return;
                }
                _rewindPending = false;
                _replayActive = true;
                BeginReplay(client.LastProcessedTick, replay: true);
            }
            if (_replayActive && !_skipReplay && !HasStepped(manager.Tick))
            {
                StepTick(manager);
            }
        }

        private bool HasStepped(ushort tick) => _hasStepped && _lastSteppedTick == tick;

        private void FinishPendingRollback(ClientEntityManager client)
        {
            if (_rewindPending && client.RawServerTick != _previousServerTick)
            {
                _rewindPending = false;
                BeginReplay(client.LastProcessedTick, replay: false);
            }
        }

        private void BeginReplay(ushort tick, bool replay)
        {
            _skipReplay = true;
            RefreshPawns(_manager!);
            if (IsConfirmed(tick))
            {
                if (!ReplayConfirmedTicks || !replay)
                {
                    ConfirmedRollbacks++;
                    return;
                }
            }
            if (replay && HasSnapshot(tick))
            {
                foreach (JoltLNPawn pawn in _pawns)
                {
                    if (pawn.IsLocalControlled)
                    {
                        RememberPresentation(GetPrediction(pawn), ReadBody(pawn.Body));
                    }
                }
            }
            if (replay && HasSnapshot(tick) && Physics.Restore(_snapshots[tick & SnapshotMask]!))
            {
                _lastSteppedTick = tick;
                _skipReplay = false;
                Rollbacks++;
                if (ReanchorPawns(tick))
                {
                    Corrections++;
                }
                Capture(tick);
                return;
            }

            if (!HasStepped(tick))
            {
                UnresolvedRollbacks++;
            }
            if (CorrectLiveWorld(tick))
            {
                Corrections++;
                if (!HasStepped(tick))
                {
                    FallbackCorrections++;
                }
            }
        }

        private bool IsConfirmed(ushort tick)
        {
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (pawn.IsLocalControlled &&
                    (!_predicted.TryGetValue(pawn, out PredictedPawn? ring) ||
                    !ring.TryGet(tick, out JoltLNBodyState3D mine) ||
                    !mine.Matches(pawn.ReadSimulationState(), PositionTolerance, VelocityTolerance)))
                {
                    return false;
                }
            }
            return true;
        }

        private bool ReanchorPawns(ushort tick)
        {
            bool moved = false;
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (!pawn.IsLocalControlled)
                {
                    continue;
                }
                PredictedPawn ring = GetPrediction(pawn);
                JoltLNBodyState3D authority = pawn.ReadSimulationState();
                if (ring.TryGet(tick, out JoltLNBodyState3D mine) && mine.Matches(authority, PositionTolerance, VelocityTolerance))
                {
                    continue;
                }
                WriteBody(pawn.Body, authority);
                moved = true;
            }
            return moved;
        }

        private bool CorrectLiveWorld(ushort tick)
        {
            bool moved = false;
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (!pawn.IsLocalControlled)
                {
                    continue;
                }
                PredictedPawn ring = GetPrediction(pawn);
                JoltLNBodyState3D authority = pawn.ReadSimulationState();
                JoltLNBodyState3D current = ReadBody(pawn.Body);
                JoltLNBodyState3D corrected = authority;
                if (ring.TryGet(tick, out JoltLNBodyState3D mine))
                {
                    if (mine.Matches(authority, PositionTolerance, VelocityTolerance))
                    {
                        continue;
                    }
                    corrected = current.ApplyError(mine, authority);
                    ring.ApplyError(tick, mine, authority);
                }
                else
                {
                    if (current.Matches(authority, PositionTolerance, VelocityTolerance))
                    {
                        continue;
                    }
                    ring.ApplyError(null, current, authority);
                }
                RememberPresentation(ring, current);
                WriteBody(pawn.Body, corrected);
                moved = true;
            }
            if (moved)
            {
                // Pre-correction images must never be paired with the rebased per-pawn history.
                Array.Clear(_snapshots);
                if (_hasStepped)
                {
                    Capture(_lastSteppedTick);
                }
            }
            return moved;
        }

        private void StepTick(EntityManager manager)
        {
            RefreshPawns(manager);
            // The host fixes the step length; until a client has heard from the host it is zero and the world waits.
            float step = manager.DeltaTimeF;
            if (step <= 0f)
            {
                return;
            }
            bool host = manager.IsServer;
            if (!host)
            {
                UpdateTickFollowers(manager.Tick, manager.InRollBackState);
            }
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (host || pawn.IsLocalControlled)
                {
                    pawn.ApplyCurrentInput();
                }
            }
            Physics.Step(step);
            _hasStepped = true;
            _lastSteppedTick = manager.Tick;
            Steps++;
            if (host)
            {
                foreach (BodyEntry entry in _bodies.Values)
                {
                    if (entry.Entity != null && entry.Body.IsValid)
                    {
                        entry.Entity.WriteSimulationState(ReadBody(entry.Body));
                    }
                }
                foreach (JoltLNPawn pawn in _pawns)
                {
                    pawn.WriteSimulationState(ReadBody(pawn.Body));
                }
            }
            else
            {
                Capture(manager.Tick);
            }
        }

        /// <summary>Drops pawns that are gone and keeps each body in the mode its role on this peer calls for.</summary>
        private void RefreshPawns(EntityManager manager)
        {
            bool host = manager.IsServer;
            for (int i = _pawns.Count - 1; i >= 0; i--)
            {
                JoltLNPawn pawn = _pawns[i];
                if (pawn.IsDestroyed || !pawn.Body.IsValid || pawn.EntityManager != manager)
                {
                    _pawns.RemoveAt(i);
                    _predicted.Remove(pawn);
                    continue;
                }
                // The host simulates every pawn. A client simulates the pawns its own player controls;
                // the others are followers, like bodies.
                bool simulated = host || pawn.IsLocalControlled;
                if (!simulated)
                {
                    _predicted.Remove(pawn);
                }
                SetFollower(pawn, !simulated);
            }
        }

        private void SetFollower(JoltLNPawn pawn, bool follower)
        {
            if (pawn.IsFollower == follower)
            {
                return;
            }
            pawn.IsFollower = follower;
            SetMode(pawn.Body, follower ? KinematicMode : pawn.SimulatedMode);
        }

        private void UpdateTickFollowers(ushort tick, bool replay)
        {
            int slot = tick & SnapshotMask;
            Dictionary<Rid, JoltLNBodyState3D>? poses = _followerPoses[slot];
            if (replay)
            {
                if (poses == null || _followerTicks[slot] != tick)
                {
                    return;
                }
            }
            else
            {
                poses = _followerPoses[slot] ??= new Dictionary<Rid, JoltLNBodyState3D>();
                poses.Clear();
                _followerTicks[slot] = tick;
            }

            foreach (BodyEntry entry in _bodies.Values)
            {
                if (entry.Follows)
                {
                    JoltLNBodyState3D? target = !replay && entry.Entity is { IsDestroyed: false }
                        ? entry.Entity.ReadPresentationState() : null;
                    UpdateFollowerPose(entry.Body, poses, replay, target);
                }
            }
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (pawn.IsFollower)
                {
                    UpdateFollowerPose(pawn.Body, poses, replay, replay ? null : pawn.ReadFollowerState());
                }
            }
        }

        private void UpdateFollowerPose(Rid body, Dictionary<Rid, JoltLNBodyState3D> poses, bool replay, JoltLNBodyState3D? target)
        {
            if (replay)
            {
                if (poses.TryGetValue(body, out JoltLNBodyState3D pose))
                {
                    SetTransform(body, pose);
                }
            }
            else
            {
                // Jolt stores a kinematic target separately from the pose reached by the last step.
                // Record what this step receives so replay submits the same target.
                JoltLNBodyState3D submitted = target ?? ReadBody(body);
                poses[body] = submitted;
                SetTransform(body, submitted);
            }
        }

        private PredictedPawn GetPrediction(JoltLNPawn pawn)
        {
            if (!_predicted.TryGetValue(pawn, out PredictedPawn? ring))
            {
                ring = new PredictedPawn();
                _predicted[pawn] = ring;
            }
            return ring;
        }

        private void Capture(ushort tick)
        {
            int slot = tick & SnapshotMask;
            _snapshotTicks[slot] = tick;
            _snapshots[slot] = Physics.Capture();
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (pawn.IsLocalControlled)
                {
                    GetPrediction(pawn).Record(tick, ReadBody(pawn.Body));
                }
            }
        }

        private bool HasSnapshot(ushort tick) => _snapshots[tick & SnapshotMask] != null &&
            _snapshotTicks[tick & SnapshotMask] == tick;

        private void RememberPresentation(PredictedPawn ring, in JoltLNBodyState3D current)
        {
            if (CorrectionSmoothingSeconds > 0f)
            {
                ring.BeforeCorrection ??= ring.Present(current);
            }
        }

        internal JoltLNBodyState3D ReadPresentationPose(JoltLNPawn pawn)
        {
            JoltLNBodyState3D current = ReadBody(pawn.Body);
            return _predicted.TryGetValue(pawn, out PredictedPawn? ring) ? ring.Present(current) : current;
        }

        private void FinishPresentationCorrections()
        {
            foreach (var (pawn, ring) in _predicted)
            {
                if (ring.BeforeCorrection is JoltLNBodyState3D before)
                {
                    JoltLNBodyState3D current = ReadBody(pawn.Body);
                    ring.PresentationOffset = before.Position - current.Position;
                    ring.PresentationRotation = (before.Rotation * current.Rotation.Inverse()).Normalized();
                    ring.BeforeCorrection = null;
                }
            }
        }

        private void OnUpdated()
        {
            if (_manager is not ClientEntityManager client)
            {
                return;
            }
            RefreshPawns(client);
            ulong now = Time.GetTicksUsec();
            float delta = _lastPresentationTime == 0 ? 0f : (now - _lastPresentationTime) / 1_000_000f;
            _lastPresentationTime = now;
            float remaining = CorrectionSmoothingSeconds > 0f
                ? Mathf.Exp(-4.60517f * delta / CorrectionSmoothingSeconds)
                : 0f;
            foreach (PredictedPawn ring in _predicted.Values)
            {
                ring.PresentationOffset *= remaining;
                ring.PresentationRotation = Quaternion.Identity.Slerp(ring.PresentationRotation, remaining).Normalized();
            }
            FinishPendingRollback(client);
            FinishPresentationCorrections();
            foreach (BodyEntry entry in _bodies.Values)
            {
                if (entry.Follows && entry.Entity is { IsDestroyed: false } && entry.Body.IsValid)
                {
                    SetTransform(entry.Body, entry.Entity.ReadPresentationState());
                }
            }
            foreach (JoltLNPawn pawn in _pawns)
            {
                if (pawn.IsFollower)
                {
                    SetTransform(pawn.Body, pawn.ReadFollowerState());
                }
            }
        }
    }
}
