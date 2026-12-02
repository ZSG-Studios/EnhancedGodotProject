using Godot;
using Godot.Collections;

namespace Gde
{
    /// <summary>
    /// Typed C# wrapper for the <c>Box2DNative</c> GDExtension class, exposing the full
    /// upstream Box2D v3 C API (worlds, bodies, shapes, chains, contacts, all 10 joint types,
    /// geometry, casts, distance, TOI, manifolds, mover plane solver, and diagnostics).
    /// </summary>
    public partial class Box2DNative : GdeObject
    {
        /// <summary>Box2D body simulation type (matches <c>b2BodyType</c>).</summary>
        public enum BodyType
        {
            Static = 0,
            Kinematic = 1,
            Dynamic = 2,
        }

        /// <summary>Box2D shape type (matches <c>b2ShapeType</c>).</summary>
        public enum ShapeType
        {
            Circle = 0,
            Capsule = 1,
            Segment = 2,
            Polygon = 3,
            ChainSegment = 4,
        }

        /// <summary>Box2D joint type (matches <c>b2JointType</c>).</summary>
        public enum JointType
        {
            Distance = 0,
            Filter = 1,
            Motor = 2,
            Mover = 3,
            Pogo = 4,
            Prismatic = 5,
            Revolute = 6,
            Weld = 7,
            Wheel = 8,
            MotionLock = 9,
        }

        /// <summary>Time-of-impact solver state (matches <c>b2TOIState</c>).</summary>
        public enum TOIState
        {
            Unknown = 0,
            Failed = 1,
            Overlapped = 2,
            Hit = 3,
            Separated = 4,
        }

        /// <summary>Chain merging status (matches <c>b2ChainStatus</c>).</summary>
        public enum ChainStatus
        {
            Success = 0,
            CornerTouch = 1,
            Overlap = 2,
        }

        /// <summary>Axis index for <c>MotionLockJoint</c> linear locks.</summary>
        public enum MotionLockAxis
        {
            X = 0,
            Y = 1,
        }

        /// <summary>Creates a new <c>Box2DNative</c> wrapper backed by a GDExtension instance.</summary>
        public Box2DNative() : base("Box2DNative") { }

        /// <summary>Wraps an existing native <c>Box2DNative</c> object.</summary>
        public Box2DNative(GodotObject native) : base(native) { }

        // --- RID converters ---

        /// <summary>Resolves a Godot 2D physics space RID to its packed <c>b2WorldId</c> (0 if invalid).</summary>
        public long WorldId(Rid space) => Call("world_id", space).AsInt64();

        /// <summary>Resolves a Godot 2D body RID to its owning packed <c>b2WorldId</c> (0 if invalid).</summary>
        public long BodyWorldId(Rid body) => Call("body_world_id", body).AsInt64();

        /// <summary>Resolves a Godot 2D body RID to its packed <c>b2BodyId</c> (0 if invalid).</summary>
        public long BodyId(Rid body) => Call("body_id", body).AsInt64();

        /// <summary>Resolves a shape on a Godot 2D body RID to its packed <c>b2ShapeId</c> (0 if invalid).</summary>
        public long ShapeId(Rid body, int shapeIndex = 0) => Call("shape_id", body, shapeIndex).AsInt64();

        /// <summary>Returns all packed <c>b2ShapeId</c> handles attached to a Godot 2D body RID.</summary>
        public long[] BodyShapeIds(Rid body) => Call("body_shape_ids", body).AsInt64Array();

        /// <summary>Resolves a Godot 2D joint RID (using an attached body RID hint) to its packed <c>b2JointId</c>.</summary>
        public long JointId(Rid joint, Rid bodyHint = default) => Call("joint_id", joint, bodyHint).AsInt64();

        /// <summary>Returns all packed <c>b2JointId</c> handles attached to a Godot 2D body RID.</summary>
        public long[] BodyJointIds(Rid body) => Call("body_joint_ids", body).AsInt64Array();

        // --- Default definitions ---

        /// <summary>Returns default <c>b2WorldDef</c> fields.</summary>
        public Dictionary DefaultWorldDef() => Call("default_world_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2BodyDef</c> fields.</summary>
        public Dictionary DefaultBodyDef() => Call("default_body_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2Filter</c> fields.</summary>
        public Dictionary DefaultFilter() => Call("default_filter").AsGodotDictionary();

        /// <summary>Returns default <c>b2QueryFilter</c> fields.</summary>
        public Dictionary DefaultQueryFilter() => Call("default_query_filter").AsGodotDictionary();

        /// <summary>Returns default <c>b2SurfaceMaterial</c> fields.</summary>
        public Dictionary DefaultSurfaceMaterial() => Call("default_surface_material").AsGodotDictionary();

        /// <summary>Returns default <c>b2ShapeDef</c> fields.</summary>
        public Dictionary DefaultShapeDef() => Call("default_shape_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2ChainDef</c> fields.</summary>
        public Dictionary DefaultChainDef() => Call("default_chain_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2DistanceJointDef</c> fields.</summary>
        public Dictionary DefaultDistanceJointDef() => Call("default_distance_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2FilterJointDef</c> fields.</summary>
        public Dictionary DefaultFilterJointDef() => Call("default_filter_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2MotorJointDef</c> fields.</summary>
        public Dictionary DefaultMotorJointDef() => Call("default_motor_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2MoverJointDef</c> fields.</summary>
        public Dictionary DefaultMoverJointDef() => Call("default_mover_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2PogoJointDef</c> fields.</summary>
        public Dictionary DefaultPogoJointDef() => Call("default_pogo_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2PrismaticJointDef</c> fields.</summary>
        public Dictionary DefaultPrismaticJointDef() => Call("default_prismatic_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2RevoluteJointDef</c> fields.</summary>
        public Dictionary DefaultRevoluteJointDef() => Call("default_revolute_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2WeldJointDef</c> fields.</summary>
        public Dictionary DefaultWeldJointDef() => Call("default_weld_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2MotionLockJointDef</c> fields.</summary>
        public Dictionary DefaultMotionLockJointDef() => Call("default_motion_lock_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2WheelJointDef</c> fields.</summary>
        public Dictionary DefaultWheelJointDef() => Call("default_wheel_joint_def").AsGodotDictionary();

        /// <summary>Returns default <c>b2ExplosionDef</c> fields.</summary>
        public Dictionary DefaultExplosionDef() => Call("default_explosion_def").AsGodotDictionary();
    }
}
