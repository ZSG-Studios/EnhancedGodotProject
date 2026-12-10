#nullable enable

using Godot;
using Godot.Collections;

namespace Gde
{
    public partial class Box2DNative
    {
        // --- World API ---

        /// <summary>Creates a standalone Box2D world and returns its packed <c>b2WorldId</c>.</summary>
        public long WorldCreate(Dictionary? def = null) =>
            Call("world_create", def ?? new Dictionary()).AsInt64();

        /// <summary>Destroys a Box2D world.</summary>
        public void WorldDestroy(long worldId) => Call("world_destroy", worldId);

        /// <summary>Returns true if the packed <c>b2WorldId</c> is valid.</summary>
        public bool WorldIsValid(long worldId) => Call("world_is_valid", worldId).AsBool();

        /// <summary>Advances the world simulation by <paramref name="timeStep"/> seconds.</summary>
        public void WorldStep(long worldId, float timeStep, int subStepCount = 4) =>
            Call("world_step", worldId, timeStep, subStepCount);

        /// <summary>Collects debug draw primitives for the world into an array of command dictionaries.</summary>
        public Array WorldDraw(long worldId, Dictionary? options = null) =>
            Call("world_draw", worldId, options ?? new Dictionary()).AsGodotArray();

        /// <summary>Returns the bounding box of all shapes in the world.</summary>
        public Rect2 WorldGetBounds(long worldId) => Call("world_get_bounds", worldId).AsRect2();

        /// <summary>Returns body move events recorded during the last step.</summary>
        public Array WorldGetBodyEvents(long worldId) => Call("world_get_body_events", worldId).AsGodotArray();

        /// <summary>Returns sensor begin/end touch events from the last step.</summary>
        public Dictionary WorldGetSensorEvents(long worldId) => Call("world_get_sensor_events", worldId).AsGodotDictionary();

        /// <summary>Returns contact begin/end/hit events from the last step.</summary>
        public Dictionary WorldGetContactEvents(long worldId) => Call("world_get_contact_events", worldId).AsGodotDictionary();

        /// <summary>Returns joint threshold events from the last step.</summary>
        public Array WorldGetJointEvents(long worldId) => Call("world_get_joint_events", worldId).AsGodotArray();

        /// <summary>Queries shapes overlapping an AABB relative to <paramref name="origin"/>.</summary>
        public Dictionary WorldOverlapAabb(long worldId, Vector2 origin, Rect2 aabb, Dictionary? filter = null, int maxResults = 64) =>
            Call("world_overlap_aabb", worldId, origin, aabb, filter ?? new Dictionary(), maxResults).AsGodotDictionary();

        /// <summary>Queries shapes overlapping a generic shape proxy relative to <paramref name="origin"/>.</summary>
        public Dictionary WorldOverlapShape(long worldId, Vector2 origin, Dictionary proxy, Dictionary? filter = null, int maxResults = 64) =>
            Call("world_overlap_shape", worldId, origin, proxy, filter ?? new Dictionary(), maxResults).AsGodotDictionary();

        /// <summary>Casts a ray through the world and collects hits.</summary>
        public Dictionary WorldCastRay(long worldId, Vector2 origin, Vector2 translation, Dictionary? filter = null, int maxResults = 64) =>
            Call("world_cast_ray", worldId, origin, translation, filter ?? new Dictionary(), maxResults).AsGodotDictionary();

        /// <summary>Casts a ray through the world and returns the closest hit.</summary>
        public Dictionary WorldCastRayClosest(long worldId, Vector2 origin, Vector2 translation, Dictionary? filter = null) =>
            Call("world_cast_ray_closest", worldId, origin, translation, filter ?? new Dictionary()).AsGodotDictionary();

        /// <summary>Casts a shape proxy through the world and collects hits.</summary>
        public Dictionary WorldCastShape(long worldId, Vector2 origin, Dictionary proxy, Vector2 translation, Dictionary? filter = null, int maxResults = 64) =>
            Call("world_cast_shape", worldId, origin, proxy, translation, filter ?? new Dictionary(), maxResults).AsGodotDictionary();

        /// <summary>Casts a capsule mover through the world and returns the safe fraction in [0, 1].</summary>
        public float WorldCastMover(long worldId, Vector2 origin, Dictionary mover, Vector2 translation, Dictionary? filter = null) =>
            Call("world_cast_mover", worldId, origin, mover, translation, filter ?? new Dictionary()).AsSingle();

        /// <summary>Collides a capsule mover against the world and returns collision planes.</summary>
        public Array WorldCollideMover(long worldId, Vector2 origin, Dictionary mover, Dictionary? filter = null, int maxPlanes = 32) =>
            Call("world_collide_mover", worldId, origin, mover, filter ?? new Dictionary(), maxPlanes).AsGodotArray();

        /// <summary>Enables or disables body sleeping globally in the world.</summary>
        public void WorldEnableSleeping(long worldId, bool flag) => Call("world_enable_sleeping", worldId, flag);

        /// <summary>Returns whether body sleeping is enabled.</summary>
        public bool WorldIsSleepingEnabled(long worldId) => Call("world_is_sleeping_enabled", worldId).AsBool();

        /// <summary>Enables or disables continuous collision detection.</summary>
        public void WorldEnableContinuous(long worldId, bool flag) => Call("world_enable_continuous", worldId, flag);

        /// <summary>Returns whether continuous collision detection is enabled.</summary>
        public bool WorldIsContinuousEnabled(long worldId) => Call("world_is_continuous_enabled", worldId).AsBool();

        /// <summary>Sets the restitution speed threshold.</summary>
        public void WorldSetRestitutionThreshold(long worldId, float value) => Call("world_set_restitution_threshold", worldId, value);

        /// <summary>Gets the restitution speed threshold.</summary>
        public float WorldGetRestitutionThreshold(long worldId) => Call("world_get_restitution_threshold", worldId).AsSingle();

        /// <summary>Sets the number of restitution solver iterations.</summary>
        public void WorldSetRestitutionIterations(long worldId, int iterations) => Call("world_set_restitution_iterations", worldId, iterations);

        /// <summary>Gets the number of restitution solver iterations.</summary>
        public int WorldGetRestitutionIterations(long worldId) => Call("world_get_restitution_iterations", worldId).AsInt32();

        /// <summary>Enables or disables experimental restitution contact propagation.</summary>
        public void WorldEnableRestitutionPropagation(long worldId, bool flag) => Call("world_enable_restitution_propagation", worldId, flag);

        /// <summary>Returns whether restitution contact propagation is enabled.</summary>
        public bool WorldIsRestitutionPropagationEnabled(long worldId) => Call("world_is_restitution_propagation_enabled", worldId).AsBool();

        /// <summary>Sets the impact speed threshold for hit events.</summary>
        public void WorldSetHitEventThreshold(long worldId, float value) => Call("world_set_hit_event_threshold", worldId, value);

        /// <summary>Gets the impact speed threshold for hit events.</summary>
        public float WorldGetHitEventThreshold(long worldId) => Call("world_get_hit_event_threshold", worldId).AsSingle();

        /// <summary>Sets the world gravity vector.</summary>
        public void WorldSetGravity(long worldId, Vector2 gravity) => Call("world_set_gravity", worldId, gravity);

        /// <summary>Gets the world gravity vector.</summary>
        public Vector2 WorldGetGravity(long worldId) => Call("world_get_gravity", worldId).AsVector2();

        /// <summary>Applies a radial explosion impulse to shapes in the world.</summary>
        public void WorldExplode(long worldId, Dictionary explosionDef) => Call("world_explode", worldId, explosionDef);

        /// <summary>Tunes contact stiffness, damping ratio, and maximum push speed.</summary>
        public void WorldSetContactTuning(long worldId, float hertz, float dampingRatio, float pushSpeed) =>
            Call("world_set_contact_tuning", worldId, hertz, dampingRatio, pushSpeed);

        /// <summary>Gets the current contact tuning parameters (<c>hertz</c>, <c>damping_ratio</c>, <c>push_speed</c>).</summary>
        public Dictionary WorldGetContactTuning(long worldId) => Call("world_get_contact_tuning", worldId).AsGodotDictionary();

        /// <summary>Sets the contact recycling distance.</summary>
        public void WorldSetContactRecycleDistance(long worldId, float distance) => Call("world_set_contact_recycle_distance", worldId, distance);

        /// <summary>Gets the contact recycling distance.</summary>
        public float WorldGetContactRecycleDistance(long worldId) => Call("world_get_contact_recycle_distance", worldId).AsSingle();

        /// <summary>Sets the maximum allowed linear speed for bodies.</summary>
        public void WorldSetMaxLinearSpeed(long worldId, float maxSpeed) => Call("world_set_max_linear_speed", worldId, maxSpeed);

        /// <summary>Gets the maximum allowed linear speed for bodies.</summary>
        public float WorldGetMaxLinearSpeed(long worldId) => Call("world_get_max_linear_speed", worldId).AsSingle();

        /// <summary>Enables or disables solver warm starting.</summary>
        public void WorldEnableWarmStarting(long worldId, bool flag) => Call("world_enable_warm_starting", worldId, flag);

        /// <summary>Returns whether solver warm starting is enabled.</summary>
        public bool WorldIsWarmStartingEnabled(long worldId) => Call("world_is_warm_starting_enabled", worldId).AsBool();

        /// <summary>Enables or disables SSE2 SIMD fallback.</summary>
        public void WorldEnableSse2Fallback(long worldId, bool flag) => Call("world_enable_sse2_fallback", worldId, flag);

        /// <summary>Returns the number of currently awake bodies.</summary>
        public int WorldGetAwakeBodyCount(long worldId) => Call("world_get_awake_body_count", worldId).AsInt32();

        /// <summary>Returns step timing profile breakdown in milliseconds.</summary>
        public Dictionary WorldGetProfile(long worldId) => Call("world_get_profile", worldId).AsGodotDictionary();

        /// <summary>Returns world simulation counters (body/shape/contact/joint/island counts, memory, tree heights).</summary>
        public Dictionary WorldGetCounters(long worldId) => Call("world_get_counters", worldId).AsGodotDictionary();

        /// <summary>Returns peak observed capacities for preallocation tuning.</summary>
        public Dictionary WorldGetMaxCapacity(long worldId) => Call("world_get_max_capacity", worldId).AsGodotDictionary();

        /// <summary>Sets an integer user-data tag on a standalone world.</summary>
        public void WorldSetUserData(long worldId, long userData) => Call("world_set_user_data", worldId, userData);

        /// <summary>Gets the integer user-data tag on a standalone world.</summary>
        public long WorldGetUserData(long worldId) => Call("world_get_user_data", worldId).AsInt64();

        /// <summary>Sets the worker thread count used by the world.</summary>
        public void WorldSetWorkerCount(long worldId, int count) => Call("world_set_worker_count", worldId, count);

        /// <summary>Gets the worker thread count used by the world.</summary>
        public int WorldGetWorkerCount(long worldId) => Call("world_get_worker_count", worldId).AsInt32();

        /// <summary>Dumps world memory statistics via Box2D's log callback.</summary>
        public void WorldDumpMemoryStats(long worldId) => Call("world_dump_memory_stats", worldId);

        /// <summary>Rebuilds the static broad-phase BVH tree.</summary>
        public void WorldRebuildStaticTree(long worldId) => Call("world_rebuild_static_tree", worldId);

        /// <summary>Returns the deterministic 64-bit hash of the world simulation state.</summary>
        public long WorldGetStateHash(long worldId) => Call("world_get_state_hash", worldId).AsInt64();

        /// <summary>Serializes the world simulation state to a binary snapshot.</summary>
        public byte[] WorldGetSnapshot(long worldId) => Call("world_get_snapshot", worldId).AsByteArray();

        /// <summary>Restores the world simulation state from a binary snapshot.</summary>
        public bool WorldRestoreFromSnapshot(long worldId, byte[] image) =>
            Call("world_restore_from_snapshot", worldId, Variant.CreateFrom(image)).AsBool();

        /// <summary>Creates a new Box2D world from a binary snapshot.</summary>
        public long WorldCreateFromSnapshot(byte[] image, int workerCount = 1) =>
            Call("world_create_from_snapshot", Variant.CreateFrom(image), workerCount).AsInt64();
    }
}
