using Godot;
using Godot.Collections;

namespace Gde
{
    public partial class Box2DNative
    {
        // --- Base Joint API ---

        /// <summary>Destroys a joint.</summary>
        public void JointDestroy(long jointId) => Call("joint_destroy", jointId);

        /// <summary>Returns true if the packed <c>b2JointId</c> is valid.</summary>
        public bool JointIsValid(long jointId) => Call("joint_is_valid", jointId).AsBool();

        /// <summary>Gets the joint type.</summary>
        public JointType JointGetType(long jointId) => (JointType)Call("joint_get_type", jointId).AsInt32();

        /// <summary>Gets the packed <c>b2BodyId</c> of body A.</summary>
        public long JointGetBodyA(long jointId) => Call("joint_get_body_a", jointId).AsInt64();

        /// <summary>Gets the packed <c>b2BodyId</c> of body B.</summary>
        public long JointGetBodyB(long jointId) => Call("joint_get_body_b", jointId).AsInt64();

        /// <summary>Gets the packed <c>b2WorldId</c> owning this joint.</summary>
        public long JointGetWorld(long jointId) => Call("joint_get_world", jointId).AsInt64();

        /// <summary>Sets local frame A on the joint.</summary>
        public void JointSetLocalFrameA(long jointId, Transform2D localFrame) => Call("joint_set_local_frame_a", jointId, localFrame);

        /// <summary>Gets local frame A on the joint.</summary>
        public Transform2D JointGetLocalFrameA(long jointId) => Call("joint_get_local_frame_a", jointId).AsTransform2D();

        /// <summary>Sets local frame B on the joint.</summary>
        public void JointSetLocalFrameB(long jointId, Transform2D localFrame) => Call("joint_set_local_frame_b", jointId, localFrame);

        /// <summary>Gets local frame B on the joint.</summary>
        public Transform2D JointGetLocalFrameB(long jointId) => Call("joint_get_local_frame_b", jointId).AsTransform2D();

        /// <summary>Sets whether the two joined bodies collide with each other.</summary>
        public void JointSetCollideConnected(long jointId, bool shouldCollide) => Call("joint_set_collide_connected", jointId, shouldCollide);

        /// <summary>Returns whether the two joined bodies collide with each other.</summary>
        public bool JointGetCollideConnected(long jointId) => Call("joint_get_collide_connected", jointId).AsBool();

        /// <summary>Sets an integer user-data tag on a standalone joint.</summary>
        public void JointSetUserData(long jointId, long userData) => Call("joint_set_user_data", jointId, userData);

        /// <summary>Gets the integer user-data tag on a standalone joint.</summary>
        public long JointGetUserData(long jointId) => Call("joint_get_user_data", jointId).AsInt64();

        /// <summary>Wakes both bodies connected by this joint.</summary>
        public void JointWakeBodies(long jointId) => Call("joint_wake_bodies", jointId);

        /// <summary>Gets the current linear constraint force.</summary>
        public Vector2 JointGetConstraintForce(long jointId) => Call("joint_get_constraint_force", jointId).AsVector2();

        /// <summary>Gets the current angular constraint torque.</summary>
        public float JointGetConstraintTorque(long jointId) => Call("joint_get_constraint_torque", jointId).AsSingle();

        /// <summary>Gets the current linear constraint separation error.</summary>
        public float JointGetLinearSeparation(long jointId) => Call("joint_get_linear_separation", jointId).AsSingle();

        /// <summary>Gets the current angular constraint separation error.</summary>
        public float JointGetAngularSeparation(long jointId) => Call("joint_get_angular_separation", jointId).AsSingle();

        /// <summary>Sets the constraint frequency (Hz) and damping ratio.</summary>
        public void JointSetConstraintTuning(long jointId, float hertz, float dampingRatio) =>
            Call("joint_set_constraint_tuning", jointId, hertz, dampingRatio);

        /// <summary>Gets constraint tuning as <c>Vector2(hertz, dampingRatio)</c>.</summary>
        public Vector2 JointGetConstraintTuning(long jointId) => Call("joint_get_constraint_tuning", jointId).AsVector2();

        /// <summary>Sets the force threshold that triggers joint events.</summary>
        public void JointSetForceThreshold(long jointId, float threshold) => Call("joint_set_force_threshold", jointId, threshold);

        /// <summary>Gets the force threshold for joint events.</summary>
        public float JointGetForceThreshold(long jointId) => Call("joint_get_force_threshold", jointId).AsSingle();

        /// <summary>Sets the torque threshold that triggers joint events.</summary>
        public void JointSetTorqueThreshold(long jointId, float threshold) => Call("joint_set_torque_threshold", jointId, threshold);

        /// <summary>Gets the torque threshold for joint events.</summary>
        public float JointGetTorqueThreshold(long jointId) => Call("joint_get_torque_threshold", jointId).AsSingle();

        // --- Distance Joint ---

        /// <summary>Creates a distance joint and returns its packed <c>b2JointId</c>.</summary>
        public long DistanceJointCreate(long worldId, Dictionary def) => Call("distance_joint_create", worldId, def).AsInt64();

        /// <summary>Sets the distance joint rest length.</summary>
        public void DistanceJointSetRestLength(long jointId, float length) => Call("distance_joint_set_rest_length", jointId, length);

        /// <summary>Gets the distance joint rest length.</summary>
        public float DistanceJointGetRestLength(long jointId) => Call("distance_joint_get_rest_length", jointId).AsSingle();

        /// <summary>Enables or disables the distance joint spring.</summary>
        public void DistanceJointEnableSpring(long jointId, bool enable) => Call("distance_joint_enable_spring", jointId, enable);

        /// <summary>Returns whether the distance joint spring is enabled.</summary>
        public bool DistanceJointIsSpringEnabled(long jointId) => Call("distance_joint_is_spring_enabled", jointId).AsBool();

        /// <summary>Sets the lower (tension) and upper (compression) spring force bounds.</summary>
        public void DistanceJointSetSpringForceRange(long jointId, float lowerForce, float upperForce) =>
            Call("distance_joint_set_spring_force_range", jointId, lowerForce, upperForce);

        /// <summary>Gets the spring force range as <c>Vector2(lowerForce, upperForce)</c>.</summary>
        public Vector2 DistanceJointGetSpringForceRange(long jointId) => Call("distance_joint_get_spring_force_range", jointId).AsVector2();

        /// <summary>Sets the distance joint spring stiffness in Hz.</summary>
        public void DistanceJointSetSpringHertz(long jointId, float hertz) => Call("distance_joint_set_spring_hertz", jointId, hertz);

        /// <summary>Gets the distance joint spring stiffness in Hz.</summary>
        public float DistanceJointGetSpringHertz(long jointId) => Call("distance_joint_get_spring_hertz", jointId).AsSingle();

        /// <summary>Sets the distance joint spring damping ratio.</summary>
        public void DistanceJointSetSpringDampingRatio(long jointId, float dampingRatio) => Call("distance_joint_set_spring_damping_ratio", jointId, dampingRatio);

        /// <summary>Gets the distance joint spring damping ratio.</summary>
        public float DistanceJointGetSpringDampingRatio(long jointId) => Call("distance_joint_get_spring_damping_ratio", jointId).AsSingle();

        /// <summary>Gets the current spring force on the distance joint.</summary>
        public float DistanceJointGetSpringForce(long jointId) => Call("distance_joint_get_spring_force", jointId).AsSingle();

        /// <summary>Enables or disables distance limits.</summary>
        public void DistanceJointEnableLimit(long jointId, bool enable) => Call("distance_joint_enable_limit", jointId, enable);

        /// <summary>Returns whether distance limits are enabled.</summary>
        public bool DistanceJointIsLimitEnabled(long jointId) => Call("distance_joint_is_limit_enabled", jointId).AsBool();

        /// <summary>Sets minimum and maximum distance limits.</summary>
        public void DistanceJointSetLimits(long jointId, float minLength, float maxLength) =>
            Call("distance_joint_set_limits", jointId, minLength, maxLength);

        /// <summary>Gets the lower distance limit.</summary>
        public float DistanceJointGetLowerLimit(long jointId) => Call("distance_joint_get_lower_limit", jointId).AsSingle();

        /// <summary>Gets the upper distance limit.</summary>
        public float DistanceJointGetUpperLimit(long jointId) => Call("distance_joint_get_upper_limit", jointId).AsSingle();

        /// <summary>Gets the current distance between the two anchor points.</summary>
        public float DistanceJointGetCurrentLength(long jointId) => Call("distance_joint_get_current_length", jointId).AsSingle();

        /// <summary>Enables or disables the distance joint motor.</summary>
        public void DistanceJointEnableMotor(long jointId, bool enable) => Call("distance_joint_enable_motor", jointId, enable);

        /// <summary>Returns whether the distance joint motor is enabled.</summary>
        public bool DistanceJointIsMotorEnabled(long jointId) => Call("distance_joint_is_motor_enabled", jointId).AsBool();

        /// <summary>Sets the distance joint target motor speed.</summary>
        public void DistanceJointSetTargetMotorSpeed(long jointId, float speed) => Call("distance_joint_set_target_motor_speed", jointId, speed);

        /// <summary>Gets the distance joint target motor speed.</summary>
        public float DistanceJointGetTargetMotorSpeed(long jointId) => Call("distance_joint_get_target_motor_speed", jointId).AsSingle();

        /// <summary>Sets the distance joint maximum motor force.</summary>
        public void DistanceJointSetMaxMotorForce(long jointId, float force) => Call("distance_joint_set_max_motor_force", jointId, force);

        /// <summary>Gets the distance joint maximum motor force.</summary>
        public float DistanceJointGetMaxMotorForce(long jointId) => Call("distance_joint_get_max_motor_force", jointId).AsSingle();

        /// <summary>Gets the current motor force on the distance joint.</summary>
        public float DistanceJointGetCurrentMotorForce(long jointId) => Call("distance_joint_get_current_motor_force", jointId).AsSingle();

        // --- Filter Joint ---

        /// <summary>Creates a collision filter joint between two bodies.</summary>
        public long FilterJointCreate(long worldId, Dictionary def) => Call("filter_joint_create", worldId, def).AsInt64();

        // --- Motor Joint ---

        /// <summary>Creates a motor joint and returns its packed <c>b2JointId</c>.</summary>
        public long MotorJointCreate(long worldId, Dictionary def) => Call("motor_joint_create", worldId, def).AsInt64();

        /// <summary>Sets the motor joint target linear velocity.</summary>
        public void MotorJointSetLinearVelocity(long jointId, Vector2 velocity) => Call("motor_joint_set_linear_velocity", jointId, velocity);

        /// <summary>Gets the motor joint target linear velocity.</summary>
        public Vector2 MotorJointGetLinearVelocity(long jointId) => Call("motor_joint_get_linear_velocity", jointId).AsVector2();

        /// <summary>Sets the motor joint target angular velocity.</summary>
        public void MotorJointSetAngularVelocity(long jointId, float velocity) => Call("motor_joint_set_angular_velocity", jointId, velocity);

        /// <summary>Gets the motor joint target angular velocity.</summary>
        public float MotorJointGetAngularVelocity(long jointId) => Call("motor_joint_get_angular_velocity", jointId).AsSingle();

        /// <summary>Sets the motor joint maximum velocity force.</summary>
        public void MotorJointSetMaxVelocityForce(long jointId, float maxForce) => Call("motor_joint_set_max_velocity_force", jointId, maxForce);

        /// <summary>Gets the motor joint maximum velocity force.</summary>
        public float MotorJointGetMaxVelocityForce(long jointId) => Call("motor_joint_get_max_velocity_force", jointId).AsSingle();

        /// <summary>Sets the motor joint maximum velocity torque.</summary>
        public void MotorJointSetMaxVelocityTorque(long jointId, float maxTorque) => Call("motor_joint_set_max_velocity_torque", jointId, maxTorque);

        /// <summary>Gets the motor joint maximum velocity torque.</summary>
        public float MotorJointGetMaxVelocityTorque(long jointId) => Call("motor_joint_get_max_velocity_torque", jointId).AsSingle();

        /// <summary>Sets the motor joint linear spring frequency in Hz.</summary>
        public void MotorJointSetLinearHertz(long jointId, float hertz) => Call("motor_joint_set_linear_hertz", jointId, hertz);

        /// <summary>Gets the motor joint linear spring frequency in Hz.</summary>
        public float MotorJointGetLinearHertz(long jointId) => Call("motor_joint_get_linear_hertz", jointId).AsSingle();

        /// <summary>Sets the motor joint linear spring damping ratio.</summary>
        public void MotorJointSetLinearDampingRatio(long jointId, float damping) => Call("motor_joint_set_linear_damping_ratio", jointId, damping);

        /// <summary>Gets the motor joint linear spring damping ratio.</summary>
        public float MotorJointGetLinearDampingRatio(long jointId) => Call("motor_joint_get_linear_damping_ratio", jointId).AsSingle();

        /// <summary>Sets the motor joint angular spring frequency in Hz.</summary>
        public void MotorJointSetAngularHertz(long jointId, float hertz) => Call("motor_joint_set_angular_hertz", jointId, hertz);

        /// <summary>Gets the motor joint angular spring frequency in Hz.</summary>
        public float MotorJointGetAngularHertz(long jointId) => Call("motor_joint_get_angular_hertz", jointId).AsSingle();

        /// <summary>Sets the motor joint angular spring damping ratio.</summary>
        public void MotorJointSetAngularDampingRatio(long jointId, float damping) => Call("motor_joint_set_angular_damping_ratio", jointId, damping);

        /// <summary>Gets the motor joint angular spring damping ratio.</summary>
        public float MotorJointGetAngularDampingRatio(long jointId) => Call("motor_joint_get_angular_damping_ratio", jointId).AsSingle();

        /// <summary>Sets the motor joint maximum spring force.</summary>
        public void MotorJointSetMaxSpringForce(long jointId, float maxForce) => Call("motor_joint_set_max_spring_force", jointId, maxForce);

        /// <summary>Gets the motor joint maximum spring force.</summary>
        public float MotorJointGetMaxSpringForce(long jointId) => Call("motor_joint_get_max_spring_force", jointId).AsSingle();

        /// <summary>Sets the motor joint maximum spring torque.</summary>
        public void MotorJointSetMaxSpringTorque(long jointId, float maxTorque) => Call("motor_joint_set_max_spring_torque", jointId, maxTorque);

        /// <summary>Gets the motor joint maximum spring torque.</summary>
        public float MotorJointGetMaxSpringTorque(long jointId) => Call("motor_joint_get_max_spring_torque", jointId).AsSingle();

        // --- Mover Joint ---

        /// <summary>Creates a dynamic character mover joint and returns its packed <c>b2JointId</c>.</summary>
        public long MoverJointCreate(long worldId, Dictionary def) => Call("mover_joint_create", worldId, def).AsInt64();

        /// <summary>Sets the mover joint target linear velocity.</summary>
        public void MoverJointSetLinearVelocity(long jointId, Vector2 velocity) => Call("mover_joint_set_linear_velocity", jointId, velocity);

        /// <summary>Gets the mover joint target linear velocity.</summary>
        public Vector2 MoverJointGetLinearVelocity(long jointId) => Call("mover_joint_get_linear_velocity", jointId).AsVector2();

        /// <summary>Sets the per-axis maximum velocity force on the mover joint.</summary>
        public void MoverJointSetMaxVelocityForce(long jointId, Vector2 maxForce) => Call("mover_joint_set_max_velocity_force", jointId, maxForce);

        /// <summary>Gets the per-axis maximum velocity force on the mover joint.</summary>
        public Vector2 MoverJointGetMaxVelocityForce(long jointId) => Call("mover_joint_get_max_velocity_force", jointId).AsVector2();

        // --- Pogo Joint ---

        /// <summary>Creates a pogo joint for dynamic character ground suspension.</summary>
        public long PogoJointCreate(long worldId, Dictionary def) => Call("pogo_joint_create", worldId, def).AsInt64();

        /// <summary>Sets the pogo spring rest length.</summary>
        public void PogoJointSetRestLength(long jointId, float length) => Call("pogo_joint_set_rest_length", jointId, length);

        /// <summary>Gets the pogo spring rest length.</summary>
        public float PogoJointGetRestLength(long jointId) => Call("pogo_joint_get_rest_length", jointId).AsSingle();

        /// <summary>Sets the pogo spring stiffness in Hz.</summary>
        public void PogoJointSetSpringHertz(long jointId, float hertz) => Call("pogo_joint_set_spring_hertz", jointId, hertz);

        /// <summary>Gets the pogo spring stiffness in Hz.</summary>
        public float PogoJointGetSpringHertz(long jointId) => Call("pogo_joint_get_spring_hertz", jointId).AsSingle();

        /// <summary>Sets the pogo spring damping ratio.</summary>
        public void PogoJointSetSpringDampingRatio(long jointId, float dampingRatio) => Call("pogo_joint_set_spring_damping_ratio", jointId, dampingRatio);

        /// <summary>Gets the pogo spring damping ratio.</summary>
        public float PogoJointGetSpringDampingRatio(long jointId) => Call("pogo_joint_get_spring_damping_ratio", jointId).AsSingle();

        /// <summary>Gets the current pogo spring length.</summary>
        public float PogoJointGetCurrentLength(long jointId) => Call("pogo_joint_get_current_length", jointId).AsSingle();

        /// <summary>Gets the current pogo compression/extension speed.</summary>
        public float PogoJointGetCurrentSpeed(long jointId) => Call("pogo_joint_get_current_speed", jointId).AsSingle();

        /// <summary>Gets the current pogo impulse.</summary>
        public float PogoJointGetImpulse(long jointId) => Call("pogo_joint_get_impulse", jointId).AsSingle();

        // --- Prismatic Joint ---

        /// <summary>Creates a prismatic (slider) joint and returns its packed <c>b2JointId</c>.</summary>
        public long PrismaticJointCreate(long worldId, Dictionary def) => Call("prismatic_joint_create", worldId, def).AsInt64();

        /// <summary>Enables or disables the prismatic joint spring.</summary>
        public void PrismaticJointEnableSpring(long jointId, bool enable) => Call("prismatic_joint_enable_spring", jointId, enable);

        /// <summary>Returns whether the prismatic joint spring is enabled.</summary>
        public bool PrismaticJointIsSpringEnabled(long jointId) => Call("prismatic_joint_is_spring_enabled", jointId).AsBool();

        /// <summary>Sets the prismatic joint spring stiffness in Hz.</summary>
        public void PrismaticJointSetSpringHertz(long jointId, float hertz) => Call("prismatic_joint_set_spring_hertz", jointId, hertz);

        /// <summary>Gets the prismatic joint spring stiffness in Hz.</summary>
        public float PrismaticJointGetSpringHertz(long jointId) => Call("prismatic_joint_get_spring_hertz", jointId).AsSingle();

        /// <summary>Sets the prismatic joint spring damping ratio.</summary>
        public void PrismaticJointSetSpringDampingRatio(long jointId, float dampingRatio) => Call("prismatic_joint_set_spring_damping_ratio", jointId, dampingRatio);

        /// <summary>Gets the prismatic joint spring damping ratio.</summary>
        public float PrismaticJointGetSpringDampingRatio(long jointId) => Call("prismatic_joint_get_spring_damping_ratio", jointId).AsSingle();

        /// <summary>Sets the prismatic joint target spring translation.</summary>
        public void PrismaticJointSetTargetTranslation(long jointId, float translation) => Call("prismatic_joint_set_target_translation", jointId, translation);

        /// <summary>Gets the prismatic joint target spring translation.</summary>
        public float PrismaticJointGetTargetTranslation(long jointId) => Call("prismatic_joint_get_target_translation", jointId).AsSingle();

        /// <summary>Enables or disables prismatic translation limits.</summary>
        public void PrismaticJointEnableLimit(long jointId, bool enable) => Call("prismatic_joint_enable_limit", jointId, enable);

        /// <summary>Returns whether prismatic translation limits are enabled.</summary>
        public bool PrismaticJointIsLimitEnabled(long jointId) => Call("prismatic_joint_is_limit_enabled", jointId).AsBool();

        /// <summary>Gets the lower translation limit.</summary>
        public float PrismaticJointGetLowerLimit(long jointId) => Call("prismatic_joint_get_lower_limit", jointId).AsSingle();

        /// <summary>Gets the upper translation limit.</summary>
        public float PrismaticJointGetUpperLimit(long jointId) => Call("prismatic_joint_get_upper_limit", jointId).AsSingle();

        /// <summary>Sets the lower and upper translation limits.</summary>
        public void PrismaticJointSetLimits(long jointId, float lower, float upper) => Call("prismatic_joint_set_limits", jointId, lower, upper);

        /// <summary>Enables or disables the prismatic joint motor.</summary>
        public void PrismaticJointEnableMotor(long jointId, bool enable) => Call("prismatic_joint_enable_motor", jointId, enable);

        /// <summary>Returns whether the prismatic joint motor is enabled.</summary>
        public bool PrismaticJointIsMotorEnabled(long jointId) => Call("prismatic_joint_is_motor_enabled", jointId).AsBool();

        /// <summary>Sets the prismatic target motor speed.</summary>
        public void PrismaticJointSetTargetMotorSpeed(long jointId, float speed) => Call("prismatic_joint_set_target_motor_speed", jointId, speed);

        /// <summary>Gets the prismatic target motor speed.</summary>
        public float PrismaticJointGetTargetMotorSpeed(long jointId) => Call("prismatic_joint_get_target_motor_speed", jointId).AsSingle();

        /// <summary>Sets the prismatic maximum motor force.</summary>
        public void PrismaticJointSetMaxMotorForce(long jointId, float force) => Call("prismatic_joint_set_max_motor_force", jointId, force);

        /// <summary>Gets the prismatic maximum motor force.</summary>
        public float PrismaticJointGetMaxMotorForce(long jointId) => Call("prismatic_joint_get_max_motor_force", jointId).AsSingle();

        /// <summary>Gets the current translation along the prismatic axis.</summary>
        public float PrismaticJointGetCurrentTranslation(long jointId) => Call("prismatic_joint_get_current_translation", jointId).AsSingle();

        /// <summary>Gets the current sliding speed along the prismatic axis.</summary>
        public float PrismaticJointGetCurrentSpeed(long jointId) => Call("prismatic_joint_get_current_speed", jointId).AsSingle();

        /// <summary>Gets the current prismatic motor force.</summary>
        public float PrismaticJointGetCurrentMotorForce(long jointId) => Call("prismatic_joint_get_current_motor_force", jointId).AsSingle();

        // --- Revolute Joint ---

        /// <summary>Creates a revolute (hinge) joint and returns its packed <c>b2JointId</c>.</summary>
        public long RevoluteJointCreate(long worldId, Dictionary def) => Call("revolute_joint_create", worldId, def).AsInt64();

        /// <summary>Enables or disables the revolute joint spring.</summary>
        public void RevoluteJointEnableSpring(long jointId, bool enable) => Call("revolute_joint_enable_spring", jointId, enable);

        /// <summary>Returns whether the revolute joint spring is enabled.</summary>
        public bool RevoluteJointIsSpringEnabled(long jointId) => Call("revolute_joint_is_spring_enabled", jointId).AsBool();

        /// <summary>Sets the revolute joint spring stiffness in Hz.</summary>
        public void RevoluteJointSetSpringHertz(long jointId, float hertz) => Call("revolute_joint_set_spring_hertz", jointId, hertz);

        /// <summary>Gets the revolute joint spring stiffness in Hz.</summary>
        public float RevoluteJointGetSpringHertz(long jointId) => Call("revolute_joint_get_spring_hertz", jointId).AsSingle();

        /// <summary>Sets the revolute joint spring damping ratio.</summary>
        public void RevoluteJointSetSpringDampingRatio(long jointId, float dampingRatio) => Call("revolute_joint_set_spring_damping_ratio", jointId, dampingRatio);

        /// <summary>Gets the revolute joint spring damping ratio.</summary>
        public float RevoluteJointGetSpringDampingRatio(long jointId) => Call("revolute_joint_get_spring_damping_ratio", jointId).AsSingle();

        /// <summary>Sets the revolute spring target angle in radians.</summary>
        public void RevoluteJointSetTargetAngle(long jointId, float angle) => Call("revolute_joint_set_target_angle", jointId, angle);

        /// <summary>Gets the revolute spring target angle in radians.</summary>
        public float RevoluteJointGetTargetAngle(long jointId) => Call("revolute_joint_get_target_angle", jointId).AsSingle();

        /// <summary>Enables or disables revolute angle limits.</summary>
        public void RevoluteJointEnableLimit(long jointId, bool enable) => Call("revolute_joint_enable_limit", jointId, enable);

        /// <summary>Returns whether revolute angle limits are enabled.</summary>
        public bool RevoluteJointIsLimitEnabled(long jointId) => Call("revolute_joint_is_limit_enabled", jointId).AsBool();

        /// <summary>Gets the lower angle limit in radians.</summary>
        public float RevoluteJointGetLowerLimit(long jointId) => Call("revolute_joint_get_lower_limit", jointId).AsSingle();

        /// <summary>Gets the upper angle limit in radians.</summary>
        public float RevoluteJointGetUpperLimit(long jointId) => Call("revolute_joint_get_upper_limit", jointId).AsSingle();

        /// <summary>Sets the lower and upper angle limits in radians.</summary>
        public void RevoluteJointSetLimits(long jointId, float lower, float upper) => Call("revolute_joint_set_limits", jointId, lower, upper);

        /// <summary>Enables or disables the revolute motor.</summary>
        public void RevoluteJointEnableMotor(long jointId, bool enable) => Call("revolute_joint_enable_motor", jointId, enable);

        /// <summary>Returns whether the revolute motor is enabled.</summary>
        public bool RevoluteJointIsMotorEnabled(long jointId) => Call("revolute_joint_is_motor_enabled", jointId).AsBool();

        /// <summary>Sets the revolute target motor speed in radians per second.</summary>
        public void RevoluteJointSetTargetMotorSpeed(long jointId, float speed) => Call("revolute_joint_set_target_motor_speed", jointId, speed);

        /// <summary>Gets the revolute target motor speed in radians per second.</summary>
        public float RevoluteJointGetTargetMotorSpeed(long jointId) => Call("revolute_joint_get_target_motor_speed", jointId).AsSingle();

        /// <summary>Sets the revolute maximum motor torque.</summary>
        public void RevoluteJointSetMaxMotorTorque(long jointId, float torque) => Call("revolute_joint_set_max_motor_torque", jointId, torque);

        /// <summary>Gets the revolute maximum motor torque.</summary>
        public float RevoluteJointGetMaxMotorTorque(long jointId) => Call("revolute_joint_get_max_motor_torque", jointId).AsSingle();

        /// <summary>Gets the current relative hinge angle in radians.</summary>
        public float RevoluteJointGetCurrentAngle(long jointId) => Call("revolute_joint_get_current_angle", jointId).AsSingle();

        /// <summary>Gets the current angular speed in radians per second.</summary>
        public float RevoluteJointGetCurrentSpeed(long jointId) => Call("revolute_joint_get_current_speed", jointId).AsSingle();

        /// <summary>Gets the current revolute motor torque.</summary>
        public float RevoluteJointGetCurrentMotorTorque(long jointId) => Call("revolute_joint_get_current_motor_torque", jointId).AsSingle();

        // --- Weld Joint ---

        /// <summary>Creates a weld joint and returns its packed <c>b2JointId</c>.</summary>
        public long WeldJointCreate(long worldId, Dictionary def) => Call("weld_joint_create", worldId, def).AsInt64();

        /// <summary>Sets the weld linear spring stiffness in Hz.</summary>
        public void WeldJointSetLinearHertz(long jointId, float hertz) => Call("weld_joint_set_linear_hertz", jointId, hertz);

        /// <summary>Gets the weld linear spring stiffness in Hz.</summary>
        public float WeldJointGetLinearHertz(long jointId) => Call("weld_joint_get_linear_hertz", jointId).AsSingle();

        /// <summary>Sets the weld linear damping ratio.</summary>
        public void WeldJointSetLinearDampingRatio(long jointId, float dampingRatio) => Call("weld_joint_set_linear_damping_ratio", jointId, dampingRatio);

        /// <summary>Gets the weld linear damping ratio.</summary>
        public float WeldJointGetLinearDampingRatio(long jointId) => Call("weld_joint_get_linear_damping_ratio", jointId).AsSingle();

        /// <summary>Sets the weld angular spring stiffness in Hz.</summary>
        public void WeldJointSetAngularHertz(long jointId, float hertz) => Call("weld_joint_set_angular_hertz", jointId, hertz);

        /// <summary>Gets the weld angular spring stiffness in Hz.</summary>
        public float WeldJointGetAngularHertz(long jointId) => Call("weld_joint_get_angular_hertz", jointId).AsSingle();

        /// <summary>Sets the weld angular damping ratio.</summary>
        public void WeldJointSetAngularDampingRatio(long jointId, float dampingRatio) => Call("weld_joint_set_angular_damping_ratio", jointId, dampingRatio);

        /// <summary>Gets the weld angular damping ratio.</summary>
        public float WeldJointGetAngularDampingRatio(long jointId) => Call("weld_joint_get_angular_damping_ratio", jointId).AsSingle();

        // --- Motion Lock Joint ---

        /// <summary>Creates a motion lock joint restricting translation along X and/or Y.</summary>
        public long MotionLockJointCreate(long worldId, Dictionary def) => Call("motion_lock_joint_create", worldId, def).AsInt64();

        /// <summary>Enables or disables linear translation lock on the specified axis.</summary>
        public void MotionLockJointEnableLinearLock(long jointId, MotionLockAxis axis, bool flag) =>
            Call("motion_lock_joint_enable_linear_lock", jointId, (int)axis, flag);

        /// <summary>Returns whether linear translation lock is enabled on the specified axis.</summary>
        public bool MotionLockJointIsLinearLockEnabled(long jointId, MotionLockAxis axis) =>
            Call("motion_lock_joint_is_linear_lock_enabled", jointId, (int)axis).AsBool();

        // --- Wheel Joint ---

        /// <summary>Creates a wheel joint and returns its packed <c>b2JointId</c>.</summary>
        public long WheelJointCreate(long worldId, Dictionary def) => Call("wheel_joint_create", worldId, def).AsInt64();

        /// <summary>Enables or disables the wheel suspension spring.</summary>
        public void WheelJointEnableSpring(long jointId, bool enable) => Call("wheel_joint_enable_spring", jointId, enable);

        /// <summary>Returns whether the wheel suspension spring is enabled.</summary>
        public bool WheelJointIsSpringEnabled(long jointId) => Call("wheel_joint_is_spring_enabled", jointId).AsBool();

        /// <summary>Sets the wheel suspension spring stiffness in Hz.</summary>
        public void WheelJointSetSpringHertz(long jointId, float hertz) => Call("wheel_joint_set_spring_hertz", jointId, hertz);

        /// <summary>Gets the wheel suspension spring stiffness in Hz.</summary>
        public float WheelJointGetSpringHertz(long jointId) => Call("wheel_joint_get_spring_hertz", jointId).AsSingle();

        /// <summary>Sets the wheel suspension spring damping ratio.</summary>
        public void WheelJointSetSpringDampingRatio(long jointId, float dampingRatio) => Call("wheel_joint_set_spring_damping_ratio", jointId, dampingRatio);

        /// <summary>Gets the wheel suspension spring damping ratio.</summary>
        public float WheelJointGetSpringDampingRatio(long jointId) => Call("wheel_joint_get_spring_damping_ratio", jointId).AsSingle();

        /// <summary>Enables or disables wheel suspension translation limits.</summary>
        public void WheelJointEnableLimit(long jointId, bool enable) => Call("wheel_joint_enable_limit", jointId, enable);

        /// <summary>Returns whether wheel suspension limits are enabled.</summary>
        public bool WheelJointIsLimitEnabled(long jointId) => Call("wheel_joint_is_limit_enabled", jointId).AsBool();

        /// <summary>Gets the lower wheel suspension limit.</summary>
        public float WheelJointGetLowerLimit(long jointId) => Call("wheel_joint_get_lower_limit", jointId).AsSingle();

        /// <summary>Gets the upper wheel suspension limit.</summary>
        public float WheelJointGetUpperLimit(long jointId) => Call("wheel_joint_get_upper_limit", jointId).AsSingle();

        /// <summary>Sets the lower and upper wheel suspension limits.</summary>
        public void WheelJointSetLimits(long jointId, float lower, float upper) => Call("wheel_joint_set_limits", jointId, lower, upper);

        /// <summary>Enables or disables the wheel rotational motor.</summary>
        public void WheelJointEnableMotor(long jointId, bool enable) => Call("wheel_joint_enable_motor", jointId, enable);

        /// <summary>Returns whether the wheel rotational motor is enabled.</summary>
        public bool WheelJointIsMotorEnabled(long jointId) => Call("wheel_joint_is_motor_enabled", jointId).AsBool();

        /// <summary>Sets the wheel motor target speed in radians per second.</summary>
        public void WheelJointSetTargetMotorSpeed(long jointId, float speed) => Call("wheel_joint_set_target_motor_speed", jointId, speed);

        /// <summary>Gets the wheel motor target speed in radians per second.</summary>
        public float WheelJointGetTargetMotorSpeed(long jointId) => Call("wheel_joint_get_target_motor_speed", jointId).AsSingle();

        /// <summary>Sets the wheel maximum motor torque.</summary>
        public void WheelJointSetMaxMotorTorque(long jointId, float torque) => Call("wheel_joint_set_max_motor_torque", jointId, torque);

        /// <summary>Gets the wheel maximum motor torque.</summary>
        public float WheelJointGetMaxMotorTorque(long jointId) => Call("wheel_joint_get_max_motor_torque", jointId).AsSingle();

        /// <summary>Gets the current wheel motor torque.</summary>
        public float WheelJointGetCurrentMotorTorque(long jointId) => Call("wheel_joint_get_current_motor_torque", jointId).AsSingle();
    }
}
