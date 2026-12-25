// Typed C# wrapper for the gde_box3d GDExtension (Box3DPhysicsServer3D & Box3DDirectSpaceState3D).
#nullable enable

using Godot;
using Godot.Collections;
using System;

namespace Gde
{
    /// <summary>
    /// Typed C# access to the Box3D-specific APIs exposed on <c>Box3DPhysicsServer3D</c>
    /// and <c>Box3DDirectSpaceState3D</c> beyond standard <see cref="PhysicsServer3D"/>.
    /// </summary>
    public static class Box3DPhysics
    {
        private const string SingletonName = "Box3DPhysicsServer3D";

        public static bool IsAvailable => Engine.HasSingleton(SingletonName);

        private static GodotObject Server
        {
            get
            {
                if (!Engine.HasSingleton(SingletonName))
                {
                    throw new InvalidOperationException(
                        "Box3DPhysicsServer3D singleton is not active. Install the Box3D addon; it is the 3D physics server for physics/3d/physics_engine DEFAULT or \"Box3D\".");
                }
                return Engine.GetSingleton(SingletonName);
            }
        }

        // --- Space APIs ---

        public static Godot.Collections.Array SpaceGetBodyMoveEvents(Rid space) =>
            Server.Call("space_get_body_move_events", space).AsGodotArray();

        public static Godot.Collections.Array<Dictionary> SpaceGetContactHitEvents(Rid space) =>
            Server.Call("space_get_contact_hit_events", space).AsGodotArray<Dictionary>();

        public static Godot.Collections.Array<Dictionary> SpaceGetJointEvents(Rid space) =>
            Server.Call("space_get_joint_events", space).AsGodotArray<Dictionary>();

        public static void SpaceExplode(
            Rid space,
            Vector3 position,
            float radius,
            float falloff,
            float impulsePerArea,
            uint collisionMask = uint.MaxValue) =>
            Server.Call("space_explode", space, position, radius, falloff, impulsePerArea, collisionMask);

        public static Aabb SpaceGetBounds(Rid space) =>
            Server.Call("space_get_bounds", space).AsAabb();

        public static Dictionary SpaceGetProfile(Rid space) =>
            Server.Call("space_get_profile", space).AsGodotDictionary();

        public static Dictionary SpaceGetCounters(Rid space) =>
            Server.Call("space_get_counters", space).AsGodotDictionary();

        public static bool SpaceStartRecording(Rid space, int initialCapacity = 0) =>
            Server.Call("space_start_recording", space, initialCapacity).AsBool();

        public static bool SpaceStopRecording(Rid space, string savePath = "") =>
            Server.Call("space_stop_recording", space, savePath).AsBool();

        public static bool ValidateReplay(string path) =>
            Server.Call("validate_replay", path).AsBool();

        // --- Body APIs ---

        public static void BodySetUserData(Rid body, Variant data) =>
            Server.Call("body_set_user_data", body, data);

        public static Variant BodyGetUserData(Rid body) =>
            Server.Call("body_get_user_data", body);

        public static void BodySetTargetTransform(Rid body, Transform3D target, float timeStep, bool wake = true) =>
            Server.Call("body_set_target_transform", body, target, timeStep, wake);

        public static void BodySetAllowFastRotation(Rid body, bool allow) =>
            Server.Call("body_set_allow_fast_rotation", body, allow);

        public static bool BodyIsFastRotationAllowed(Rid body) =>
            Server.Call("body_is_fast_rotation_allowed", body).AsBool();

        public static void BodySetSafetyFactor(Rid body, float factor) =>
            Server.Call("body_set_safety_factor", body, factor);

        public static float BodyGetSafetyFactor(Rid body) =>
            Server.Call("body_get_safety_factor", body).AsSingle();

        public static void BodySetEnableContactRecycling(Rid body, bool enable) =>
            Server.Call("body_set_enable_contact_recycling", body, enable);

        public static bool BodyIsContactRecyclingEnabled(Rid body) =>
            Server.Call("body_is_contact_recycling_enabled", body).AsBool();

        public static void BodySetEnableHitEvents(Rid body, bool enable) =>
            Server.Call("body_set_enable_hit_events", body, enable);

        public static void BodySetRollingResistance(Rid body, float resistance) =>
            Server.Call("body_set_rolling_resistance", body, resistance);

        public static float BodyGetRollingResistance(Rid body) =>
            Server.Call("body_get_rolling_resistance", body).AsSingle();

        public static void BodySetTangentVelocity(Rid body, Vector3 velocity) =>
            Server.Call("body_set_tangent_velocity", body, velocity);

        public static Vector3 BodyGetTangentVelocity(Rid body) =>
            Server.Call("body_get_tangent_velocity", body).AsVector3();

        public static void BodyApplyWind(Rid body, Vector3 wind, float drag, float lift, float maxSpeed, bool wake = true) =>
            Server.Call("body_apply_wind", body, wind, drag, lift, maxSpeed, wake);

        // --- Native Box3D Joint APIs ---

        public static void JointMakeDistance(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_distance", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakeWeld(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_weld", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakeMotor(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_motor", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakeWheel(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_wheel", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakeParallel(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_parallel", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakeMotionLock(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_motion_lock", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakeMover(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_mover", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakePogo(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_pogo", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointMakeTire(Rid joint, Rid bodyA, Transform3D frameA, Rid bodyB, Transform3D frameB, Dictionary? options = null) =>
            Server.Call("joint_make_tire", joint, bodyA, frameA, bodyB, frameB, options ?? new Dictionary());

        public static void JointSetConstraintTuning(Rid joint, float hertz, float dampingRatio) =>
            Server.Call("joint_set_constraint_tuning", joint, hertz, dampingRatio);

        public static Vector2 JointGetConstraintTuning(Rid joint) =>
            Server.Call("joint_get_constraint_tuning", joint).AsVector2();

        public static void JointSetForceThreshold(Rid joint, float threshold) =>
            Server.Call("joint_set_force_threshold", joint, threshold);

        public static void JointSetTorqueThreshold(Rid joint, float threshold) =>
            Server.Call("joint_set_torque_threshold", joint, threshold);

        public static Vector3 JointGetConstraintForce(Rid joint) =>
            Server.Call("joint_get_constraint_force", joint).AsVector3();

        public static Vector3 JointGetConstraintTorque(Rid joint) =>
            Server.Call("joint_get_constraint_torque", joint).AsVector3();

        public static float JointGetLinearSeparation(Rid joint) =>
            Server.Call("joint_get_linear_separation", joint).AsSingle();

        public static float JointGetAngularSeparation(Rid joint) =>
            Server.Call("joint_get_angular_separation", joint).AsSingle();

        public static void WheelJointSetSpinMotorSpeed(Rid joint, float speed) =>
            Server.Call("wheel_joint_set_spin_motor_speed", joint, speed);

        public static void WheelJointSetTargetSteeringAngle(Rid joint, float radians) =>
            Server.Call("wheel_joint_set_target_steering_angle", joint, radians);

        public static void TireJointSetContact(Rid joint, Vector3 localPointA, Vector3 normal) =>
            Server.Call("tire_joint_set_contact", joint, localPointA, normal);

        public static void TireJointSetBrakeForce(Rid joint, float force) =>
            Server.Call("tire_joint_set_brake_force", joint, force);

        public static void MoverJointSetLinearVelocity(Rid joint, Vector3 velocity) =>
            Server.Call("mover_joint_set_linear_velocity", joint, velocity);

        public static void PogoJointSetNormal(Rid joint, Vector3 normal) =>
            Server.Call("pogo_joint_set_normal", joint, normal);

        public static void DistanceJointSetLength(Rid joint, float length) =>
            Server.Call("distance_joint_set_length", joint, length);

        public static void MotorJointSetLinearVelocity(Rid joint, Vector3 velocity) =>
            Server.Call("motor_joint_set_linear_velocity", joint, velocity);

        public static void MotorJointSetAngularVelocity(Rid joint, Vector3 velocity) =>
            Server.Call("motor_joint_set_angular_velocity", joint, velocity);

        // --- Direct Space State 3D extra APIs ---

        public static Dictionary CastShape(PhysicsDirectSpaceState3D spaceState, PhysicsShapeQueryParameters3D parameters) =>
            spaceState.Call("cast_shape", parameters).AsGodotDictionary();

        public static Godot.Collections.Array<Dictionary> CastShapeAll(
            PhysicsDirectSpaceState3D spaceState,
            PhysicsShapeQueryParameters3D parameters,
            int maxResults = 32) =>
            spaceState.Call("cast_shape_all", parameters, maxResults).AsGodotArray<Dictionary>();

        public static float CastMover(
            PhysicsDirectSpaceState3D spaceState,
            Vector3 origin,
            Vector3 center1,
            Vector3 center2,
            float radius,
            Vector3 translation,
            uint collisionMask = uint.MaxValue,
            Godot.Collections.Array<Rid>? exclude = null) =>
            spaceState.Call("cast_mover", origin, center1, center2, radius, translation, collisionMask, exclude ?? new Godot.Collections.Array<Rid>()).AsSingle();

        public static Godot.Collections.Array<Dictionary> CollideMover(
            PhysicsDirectSpaceState3D spaceState,
            Vector3 origin,
            Vector3 center1,
            Vector3 center2,
            float radius,
            uint collisionMask = uint.MaxValue,
            Godot.Collections.Array<Rid>? exclude = null,
            int maxPlanes = 16) =>
            spaceState.Call("collide_mover", origin, center1, center2, radius, collisionMask, exclude ?? new Godot.Collections.Array<Rid>(), maxPlanes).AsGodotArray<Dictionary>();

        public static Dictionary SolveMoverPlanes(
            PhysicsDirectSpaceState3D spaceState,
            Vector3 targetDelta,
            Godot.Collections.Array<Dictionary> planes) =>
            spaceState.Call("solve_mover_planes", targetDelta, planes).AsGodotDictionary();
    }
}
