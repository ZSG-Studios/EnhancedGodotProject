#nullable enable

using Godot;
using Godot.Collections;

namespace Gde
{
    public partial class Box2DNative
    {
        // --- Body API ---

        /// <summary>Creates a body in <paramref name="worldId"/> and returns its packed <c>b2BodyId</c>.</summary>
        public long BodyCreate(long worldId, Dictionary? def = null) =>
            Call("body_create", worldId, def ?? new Dictionary()).AsInt64();

        /// <summary>Destroys a body and its attached shapes and joints.</summary>
        public void BodyDestroy(long bodyId) => Call("body_destroy", bodyId);

        /// <summary>Returns true if the packed <c>b2BodyId</c> is valid.</summary>
        public bool BodyIsValid(long bodyId) => Call("body_is_valid", bodyId).AsBool();

        /// <summary>Gets the body simulation type.</summary>
        public BodyType BodyGetType(long bodyId) => (BodyType)Call("body_get_type", bodyId).AsInt32();

        /// <summary>Sets the body simulation type.</summary>
        public void BodySetType(long bodyId, BodyType type) => Call("body_set_type", bodyId, (int)type);

        /// <summary>Sets the debug name on a body.</summary>
        public void BodySetName(long bodyId, string name) => Call("body_set_name", bodyId, name);

        /// <summary>Gets the debug name on a body.</summary>
        public string BodyGetName(long bodyId) => Call("body_get_name", bodyId).AsString();

        /// <summary>Sets an integer user-data tag on a standalone body.</summary>
        public void BodySetUserData(long bodyId, long userData) => Call("body_set_user_data", bodyId, userData);

        /// <summary>Gets the integer user-data tag on a standalone body.</summary>
        public long BodyGetUserData(long bodyId) => Call("body_get_user_data", bodyId).AsInt64();

        /// <summary>Gets the body world position.</summary>
        public Vector2 BodyGetPosition(long bodyId) => Call("body_get_position", bodyId).AsVector2();

        /// <summary>Gets the body world rotation in radians.</summary>
        public float BodyGetRotation(long bodyId) => Call("body_get_rotation", bodyId).AsSingle();

        /// <summary>Gets the body world transform.</summary>
        public Transform2D BodyGetTransform(long bodyId) => Call("body_get_transform", bodyId).AsTransform2D();

        /// <summary>Teleports the body to <paramref name="position"/> and <paramref name="rotation"/> (radians).</summary>
        public void BodySetTransform(long bodyId, Vector2 position, float rotation) =>
            Call("body_set_transform", bodyId, position, rotation);

        /// <summary>Transforms a world-space point into body-local coordinates.</summary>
        public Vector2 BodyGetLocalPoint(long bodyId, Vector2 worldPoint) => Call("body_get_local_point", bodyId, worldPoint).AsVector2();

        /// <summary>Transforms a body-local point into world-space coordinates.</summary>
        public Vector2 BodyGetWorldPoint(long bodyId, Vector2 localPoint) => Call("body_get_world_point", bodyId, localPoint).AsVector2();

        /// <summary>Transforms a world-space direction vector into body-local coordinates.</summary>
        public Vector2 BodyGetLocalVector(long bodyId, Vector2 worldVector) => Call("body_get_local_vector", bodyId, worldVector).AsVector2();

        /// <summary>Transforms a body-local direction vector into world-space coordinates.</summary>
        public Vector2 BodyGetWorldVector(long bodyId, Vector2 localVector) => Call("body_get_world_vector", bodyId, localVector).AsVector2();

        /// <summary>Gets the body linear velocity.</summary>
        public Vector2 BodyGetLinearVelocity(long bodyId) => Call("body_get_linear_velocity", bodyId).AsVector2();

        /// <summary>Gets the body angular velocity in radians per second.</summary>
        public float BodyGetAngularVelocity(long bodyId) => Call("body_get_angular_velocity", bodyId).AsSingle();

        /// <summary>Sets the body linear velocity.</summary>
        public void BodySetLinearVelocity(long bodyId, Vector2 velocity) => Call("body_set_linear_velocity", bodyId, velocity);

        /// <summary>Sets the body angular velocity in radians per second.</summary>
        public void BodySetAngularVelocity(long bodyId, float velocity) => Call("body_set_angular_velocity", bodyId, velocity);

        /// <summary>Sets velocity on a kinematic body to reach <paramref name="target"/> over <paramref name="timeStep"/>.</summary>
        public void BodySetTargetTransform(long bodyId, Transform2D target, float timeStep, bool wake = true) =>
            Call("body_set_target_transform", bodyId, target, timeStep, wake);

        /// <summary>Gets the linear velocity of a local-space point on the body.</summary>
        public Vector2 BodyGetLocalPointVelocity(long bodyId, Vector2 localPoint) => Call("body_get_local_point_velocity", bodyId, localPoint).AsVector2();

        /// <summary>Gets the linear velocity of a world-space point on the body.</summary>
        public Vector2 BodyGetWorldPointVelocity(long bodyId, Vector2 worldPoint) => Call("body_get_world_point_velocity", bodyId, worldPoint).AsVector2();

        /// <summary>Applies a force at a world-space point.</summary>
        public void BodyApplyForce(long bodyId, Vector2 force, Vector2 point, bool wake = true) =>
            Call("body_apply_force", bodyId, force, point, wake);

        /// <summary>Applies a force at the body's center of mass.</summary>
        public void BodyApplyForceToCenter(long bodyId, Vector2 force, bool wake = true) =>
            Call("body_apply_force_to_center", bodyId, force, wake);

        /// <summary>Applies a torque to the body.</summary>
        public void BodyApplyTorque(long bodyId, float torque, bool wake = true) =>
            Call("body_apply_torque", bodyId, torque, wake);

        /// <summary>Clears accumulated forces and torques on the body.</summary>
        public void BodyClearForces(long bodyId) => Call("body_clear_forces", bodyId);

        /// <summary>Applies a linear impulse at a world-space point.</summary>
        public void BodyApplyLinearImpulse(long bodyId, Vector2 impulse, Vector2 point, bool wake = true) =>
            Call("body_apply_linear_impulse", bodyId, impulse, point, wake);

        /// <summary>Applies a linear impulse at the body's center of mass.</summary>
        public void BodyApplyLinearImpulseToCenter(long bodyId, Vector2 impulse, bool wake = true) =>
            Call("body_apply_linear_impulse_to_center", bodyId, impulse, wake);

        /// <summary>Applies an angular impulse to the body.</summary>
        public void BodyApplyAngularImpulse(long bodyId, float impulse, bool wake = true) =>
            Call("body_apply_angular_impulse", bodyId, impulse, wake);

        /// <summary>Gets the body mass.</summary>
        public float BodyGetMass(long bodyId) => Call("body_get_mass", bodyId).AsSingle();

        /// <summary>Gets the body rotational inertia.</summary>
        public float BodyGetRotationalInertia(long bodyId) => Call("body_get_rotational_inertia", bodyId).AsSingle();

        /// <summary>Gets the local-space center of mass.</summary>
        public Vector2 BodyGetLocalCenter(long bodyId) => Call("body_get_local_center", bodyId).AsVector2();

        /// <summary>Gets the world-space center of mass.</summary>
        public Vector2 BodyGetWorldCenter(long bodyId) => Call("body_get_world_center", bodyId).AsVector2();

        /// <summary>Overrides the body's mass data.</summary>
        public void BodySetMassData(long bodyId, Dictionary massData) => Call("body_set_mass_data", bodyId, massData);

        /// <summary>Gets the body's mass data dictionary.</summary>
        public Dictionary BodyGetMassData(long bodyId) => Call("body_get_mass_data", bodyId).AsGodotDictionary();

        /// <summary>Recomputes the body's mass properties from its attached shapes.</summary>
        public void BodyUpdateMassFromShapes(long bodyId) => Call("body_update_mass_from_shapes", bodyId);

        /// <summary>Sets linear damping.</summary>
        public void BodySetLinearDamping(long bodyId, float damping) => Call("body_set_linear_damping", bodyId, damping);

        /// <summary>Gets linear damping.</summary>
        public float BodyGetLinearDamping(long bodyId) => Call("body_get_linear_damping", bodyId).AsSingle();

        /// <summary>Sets angular damping.</summary>
        public void BodySetAngularDamping(long bodyId, float damping) => Call("body_set_angular_damping", bodyId, damping);

        /// <summary>Gets angular damping.</summary>
        public float BodyGetAngularDamping(long bodyId) => Call("body_get_angular_damping", bodyId).AsSingle();

        /// <summary>Sets the gravity scale factor.</summary>
        public void BodySetGravityScale(long bodyId, float gravityScale) => Call("body_set_gravity_scale", bodyId, gravityScale);

        /// <summary>Gets the gravity scale factor.</summary>
        public float BodyGetGravityScale(long bodyId) => Call("body_get_gravity_scale", bodyId).AsSingle();

        /// <summary>Returns true if the body is awake.</summary>
        public bool BodyIsAwake(long bodyId) => Call("body_is_awake", bodyId).AsBool();

        /// <summary>Wakes or puts the body to sleep.</summary>
        public void BodySetAwake(long bodyId, bool awake) => Call("body_set_awake", bodyId, awake);

        /// <summary>Wakes all bodies currently touching this body.</summary>
        public void BodyWakeTouching(long bodyId) => Call("body_wake_touching", bodyId);

        /// <summary>Enables or disables sleeping for this body.</summary>
        public void BodyEnableSleeping(long bodyId, bool enable) => Call("body_enable_sleeping", bodyId, enable);

        /// <summary>Returns whether sleeping is enabled for this body.</summary>
        public bool BodyIsSleepingEnabled(long bodyId) => Call("body_is_sleeping_enabled", bodyId).AsBool();

        /// <summary>Sets the linear speed threshold below which this body may sleep.</summary>
        public void BodySetSleepThreshold(long bodyId, float threshold) => Call("body_set_sleep_threshold", bodyId, threshold);

        /// <summary>Gets the sleep speed threshold.</summary>
        public float BodyGetSleepThreshold(long bodyId) => Call("body_get_sleep_threshold", bodyId).AsSingle();

        /// <summary>Sets the continuous collision safety factor.</summary>
        public void BodySetSafetyFactor(long bodyId, float factor) => Call("body_set_safety_factor", bodyId, factor);

        /// <summary>Gets the continuous collision safety factor.</summary>
        public float BodyGetSafetyFactor(long bodyId) => Call("body_get_safety_factor", bodyId).AsSingle();

        /// <summary>Returns true if the body is enabled in the simulation.</summary>
        public bool BodyIsEnabled(long bodyId) => Call("body_is_enabled", bodyId).AsBool();

        /// <summary>Disables the body (removes from simulation without destroying).</summary>
        public void BodyDisable(long bodyId) => Call("body_disable", bodyId);

        /// <summary>Re-enables a disabled body.</summary>
        public void BodyEnable(long bodyId) => Call("body_enable", bodyId);

        /// <summary>Locks or unlocks body rotation.</summary>
        public void BodySetFixedRotation(long bodyId, bool flag) => Call("body_set_fixed_rotation", bodyId, flag);

        /// <summary>Returns true if body rotation is locked.</summary>
        public bool BodyIsFixedRotation(long bodyId) => Call("body_is_fixed_rotation", bodyId).AsBool();

        /// <summary>Enables or disables bullet CCD mode on a dynamic body.</summary>
        public void BodySetBullet(long bodyId, bool flag) => Call("body_set_bullet", bodyId, flag);

        /// <summary>Returns true if bullet CCD mode is enabled.</summary>
        public bool BodyIsBullet(long bodyId) => Call("body_is_bullet", bodyId).AsBool();

        /// <summary>Enables or disables contact recycling on this body.</summary>
        public void BodyEnableContactRecycling(long bodyId, bool flag) => Call("body_enable_contact_recycling", bodyId, flag);

        /// <summary>Returns true if contact recycling is enabled.</summary>
        public bool BodyIsContactRecyclingEnabled(long bodyId) => Call("body_is_contact_recycling_enabled", bodyId).AsBool();

        /// <summary>Enables or disables contact begin/end events for all shapes on the body.</summary>
        public void BodyEnableContactEvents(long bodyId, bool flag) => Call("body_enable_contact_events", bodyId, flag);

        /// <summary>Enables or disables hit events for all shapes on the body.</summary>
        public void BodyEnableHitEvents(long bodyId, bool flag) => Call("body_enable_hit_events", bodyId, flag);

        /// <summary>Returns the packed <c>b2WorldId</c> owning this body.</summary>
        public long BodyGetWorld(long bodyId) => Call("body_get_world", bodyId).AsInt64();

        /// <summary>Returns the number of shapes attached to this body.</summary>
        public int BodyGetShapeCount(long bodyId) => Call("body_get_shape_count", bodyId).AsInt32();

        /// <summary>Returns all packed <c>b2ShapeId</c> handles attached to this body.</summary>
        public long[] BodyGetShapes(long bodyId) => Call("body_get_shapes", bodyId).AsInt64Array();

        /// <summary>Returns the number of joints attached to this body.</summary>
        public int BodyGetJointCount(long bodyId) => Call("body_get_joint_count", bodyId).AsInt32();

        /// <summary>Returns all packed <c>b2JointId</c> handles attached to this body.</summary>
        public long[] BodyGetJoints(long bodyId) => Call("body_get_joints", bodyId).AsInt64Array();

        /// <summary>Returns the contact capacity needed for this body.</summary>
        public int BodyGetContactCapacity(long bodyId) => Call("body_get_contact_capacity", bodyId).AsInt32();

        /// <summary>Returns all active touching contact data dictionaries on this body.</summary>
        public Array BodyGetContactData(long bodyId) => Call("body_get_contact_data", bodyId).AsGodotArray();

        /// <summary>Computes the world-space AABB enclosing all shapes on this body.</summary>
        public Rect2 BodyComputeBounds(long bodyId) => Call("body_compute_bounds", bodyId).AsRect2();

        /// <summary>Returns the minimum extent of the body's shapes.</summary>
        public float BodyGetMinExtent(long bodyId) => Call("body_get_min_extent", bodyId).AsSingle();

        /// <summary>Returns the maximum extent of the body's shapes.</summary>
        public float BodyGetMaxExtent(long bodyId) => Call("body_get_max_extent", bodyId).AsSingle();

        /// <summary>Returns the maximum extent from the body's origin.</summary>
        public float BodyGetMaxExtentFromOrigin(long bodyId) => Call("body_get_max_extent_from_origin", bodyId).AsSingle();
    }
}
