using Godot;
using Godot.Collections;

namespace Gde
{
    public partial class Box2DNative
    {
        // --- Shape API ---

        /// <summary>Creates a circle shape on a body and returns its packed <c>b2ShapeId</c>.</summary>
        public long ShapeCreateCircle(long bodyId, Dictionary def, Dictionary circle) =>
            Call("shape_create_circle", bodyId, def, circle).AsInt64();

        /// <summary>Creates a segment shape on a body and returns its packed <c>b2ShapeId</c>.</summary>
        public long ShapeCreateSegment(long bodyId, Dictionary def, Dictionary segment) =>
            Call("shape_create_segment", bodyId, def, segment).AsInt64();

        /// <summary>Creates a standalone chain-segment shape on a body and returns its packed <c>b2ShapeId</c>.</summary>
        public long ShapeCreateChainSegment(long bodyId, Dictionary def, Dictionary chainSegment) =>
            Call("shape_create_chain_segment", bodyId, def, chainSegment).AsInt64();

        /// <summary>Creates a capsule shape on a body and returns its packed <c>b2ShapeId</c>.</summary>
        public long ShapeCreateCapsule(long bodyId, Dictionary def, Dictionary capsule) =>
            Call("shape_create_capsule", bodyId, def, capsule).AsInt64();

        /// <summary>Creates a convex polygon shape on a body and returns its packed <c>b2ShapeId</c>.</summary>
        public long ShapeCreatePolygon(long bodyId, Dictionary def, Dictionary polygon) =>
            Call("shape_create_polygon", bodyId, def, polygon).AsInt64();

        /// <summary>Destroys a shape and optionally updates its owning body's mass.</summary>
        public void ShapeDestroy(long shapeId, bool updateBodyMass = true) =>
            Call("shape_destroy", shapeId, updateBodyMass);

        /// <summary>Returns true if the packed <c>b2ShapeId</c> is valid.</summary>
        public bool ShapeIsValid(long shapeId) => Call("shape_is_valid", shapeId).AsBool();

        /// <summary>Gets the shape type.</summary>
        public ShapeType ShapeGetType(long shapeId) => (ShapeType)Call("shape_get_type", shapeId).AsInt32();

        /// <summary>Gets the packed <c>b2BodyId</c> owning this shape.</summary>
        public long ShapeGetBody(long shapeId) => Call("shape_get_body", shapeId).AsInt64();

        /// <summary>Gets the packed <c>b2WorldId</c> owning this shape.</summary>
        public long ShapeGetWorld(long shapeId) => Call("shape_get_world", shapeId).AsInt64();

        /// <summary>Returns true if this shape is a sensor.</summary>
        public bool ShapeIsSensor(long shapeId) => Call("shape_is_sensor", shapeId).AsBool();

        /// <summary>Sets an integer user-data tag on a standalone shape.</summary>
        public void ShapeSetUserData(long shapeId, long userData) => Call("shape_set_user_data", shapeId, userData);

        /// <summary>Gets the integer user-data tag on a standalone shape.</summary>
        public long ShapeGetUserData(long shapeId) => Call("shape_get_user_data", shapeId).AsInt64();

        /// <summary>Sets shape density and optionally updates the body's mass.</summary>
        public void ShapeSetDensity(long shapeId, float density, bool updateBodyMass = true) =>
            Call("shape_set_density", shapeId, density, updateBodyMass);

        /// <summary>Gets shape density.</summary>
        public float ShapeGetDensity(long shapeId) => Call("shape_get_density", shapeId).AsSingle();

        /// <summary>Sets shape friction.</summary>
        public void ShapeSetFriction(long shapeId, float friction) => Call("shape_set_friction", shapeId, friction);

        /// <summary>Gets shape friction.</summary>
        public float ShapeGetFriction(long shapeId) => Call("shape_get_friction", shapeId).AsSingle();

        /// <summary>Sets shape restitution (bounciness).</summary>
        public void ShapeSetRestitution(long shapeId, float restitution) => Call("shape_set_restitution", shapeId, restitution);

        /// <summary>Gets shape restitution.</summary>
        public float ShapeGetRestitution(long shapeId) => Call("shape_get_restitution", shapeId).AsSingle();

        /// <summary>Sets the 64-bit user material identifier.</summary>
        public void ShapeSetUserMaterial(long shapeId, long material) => Call("shape_set_user_material", shapeId, material);

        /// <summary>Gets the 64-bit user material identifier.</summary>
        public long ShapeGetUserMaterial(long shapeId) => Call("shape_get_user_material", shapeId).AsInt64();

        /// <summary>Sets the full surface material dictionary on the shape.</summary>
        public void ShapeSetSurfaceMaterial(long shapeId, Dictionary material) => Call("shape_set_surface_material", shapeId, material);

        /// <summary>Gets the full surface material dictionary on the shape.</summary>
        public Dictionary ShapeGetSurfaceMaterial(long shapeId) => Call("shape_get_surface_material", shapeId).AsGodotDictionary();

        /// <summary>Gets the collision filter dictionary on the shape.</summary>
        public Dictionary ShapeGetFilter(long shapeId) => Call("shape_get_filter", shapeId).AsGodotDictionary();

        /// <summary>Sets the collision filter dictionary on the shape.</summary>
        public void ShapeSetFilter(long shapeId, Dictionary filter) => Call("shape_set_filter", shapeId, filter);

        /// <summary>Enables or disables sensor events for this shape.</summary>
        public void ShapeEnableSensorEvents(long shapeId, bool flag) => Call("shape_enable_sensor_events", shapeId, flag);

        /// <summary>Returns whether sensor events are enabled for this shape.</summary>
        public bool ShapeAreSensorEventsEnabled(long shapeId) => Call("shape_are_sensor_events_enabled", shapeId).AsBool();

        /// <summary>Enables or disables contact events for this shape.</summary>
        public void ShapeEnableContactEvents(long shapeId, bool flag) => Call("shape_enable_contact_events", shapeId, flag);

        /// <summary>Returns whether contact events are enabled for this shape.</summary>
        public bool ShapeAreContactEventsEnabled(long shapeId) => Call("shape_are_contact_events_enabled", shapeId).AsBool();

        /// <summary>Enables or disables pre-solve events for this shape.</summary>
        public void ShapeEnablePreSolveEvents(long shapeId, bool flag) => Call("shape_enable_pre_solve_events", shapeId, flag);

        /// <summary>Returns whether pre-solve events are enabled for this shape.</summary>
        public bool ShapeArePreSolveEventsEnabled(long shapeId) => Call("shape_are_pre_solve_events_enabled", shapeId).AsBool();

        /// <summary>Enables or disables hit events for this shape.</summary>
        public void ShapeEnableHitEvents(long shapeId, bool flag) => Call("shape_enable_hit_events", shapeId, flag);

        /// <summary>Returns whether hit events are enabled for this shape.</summary>
        public bool ShapeAreHitEventsEnabled(long shapeId) => Call("shape_are_hit_events_enabled", shapeId).AsBool();

        /// <summary>Tests if a world-space point overlaps this shape.</summary>
        public bool ShapeTestPoint(long shapeId, Vector2 point) => Call("shape_test_point", shapeId, point).AsBool();

        /// <summary>Casts a world-space ray directly against this shape.</summary>
        public Dictionary ShapeCastRay(long shapeId, Vector2 origin, Vector2 translation) =>
            Call("shape_cast_ray", shapeId, origin, translation).AsGodotDictionary();

        /// <summary>Gets circle geometry from a circle shape.</summary>
        public Dictionary ShapeGetCircle(long shapeId) => Call("shape_get_circle", shapeId).AsGodotDictionary();

        /// <summary>Gets segment geometry from a segment shape.</summary>
        public Dictionary ShapeGetSegment(long shapeId) => Call("shape_get_segment", shapeId).AsGodotDictionary();

        /// <summary>Gets chain-segment geometry from a chain-segment shape.</summary>
        public Dictionary ShapeGetChainSegment(long shapeId) => Call("shape_get_chain_segment", shapeId).AsGodotDictionary();

        /// <summary>Gets capsule geometry from a capsule shape.</summary>
        public Dictionary ShapeGetCapsule(long shapeId) => Call("shape_get_capsule", shapeId).AsGodotDictionary();

        /// <summary>Gets polygon geometry from a polygon shape.</summary>
        public Dictionary ShapeGetPolygon(long shapeId) => Call("shape_get_polygon", shapeId).AsGodotDictionary();

        /// <summary>Updates geometry on a circle shape.</summary>
        public void ShapeSetCircle(long shapeId, Dictionary circle) => Call("shape_set_circle", shapeId, circle);

        /// <summary>Updates geometry on a capsule shape.</summary>
        public void ShapeSetCapsule(long shapeId, Dictionary capsule) => Call("shape_set_capsule", shapeId, capsule);

        /// <summary>Updates geometry on a segment shape.</summary>
        public void ShapeSetSegment(long shapeId, Dictionary segment) => Call("shape_set_segment", shapeId, segment);

        /// <summary>Updates geometry on a polygon shape.</summary>
        public void ShapeSetPolygon(long shapeId, Dictionary polygon) => Call("shape_set_polygon", shapeId, polygon);

        /// <summary>Updates geometry on a chain-segment shape.</summary>
        public void ShapeSetChainSegment(long shapeId, Dictionary chainSegment) => Call("shape_set_chain_segment", shapeId, chainSegment);

        /// <summary>Gets the parent packed <c>b2ChainId</c> (0 if not part of a chain).</summary>
        public long ShapeGetParentChain(long shapeId) => Call("shape_get_parent_chain", shapeId).AsInt64();

        /// <summary>Gets contact capacity for this shape.</summary>
        public int ShapeGetContactCapacity(long shapeId) => Call("shape_get_contact_capacity", shapeId).AsInt32();

        /// <summary>Gets active touching contact data dictionaries for this shape.</summary>
        public Array ShapeGetContactData(long shapeId) => Call("shape_get_contact_data", shapeId).AsGodotArray();

        /// <summary>Gets overlapping sensor visitor capacity for a sensor shape.</summary>
        public int ShapeGetSensorCapacity(long shapeId) => Call("shape_get_sensor_capacity", shapeId).AsInt32();

        /// <summary>Gets packed <c>b2ShapeId</c> handles overlapping this sensor shape.</summary>
        public long[] ShapeGetSensorData(long shapeId) => Call("shape_get_sensor_data", shapeId).AsInt64Array();

        /// <summary>Gets the world-space AABB of this shape.</summary>
        public Rect2 ShapeGetBounds(long shapeId) => Call("shape_get_bounds", shapeId).AsRect2();

        /// <summary>Computes mass data for this shape.</summary>
        public Dictionary ShapeComputeMassData(long shapeId) => Call("shape_compute_mass_data", shapeId).AsGodotDictionary();

        /// <summary>Finds the closest point on this shape to <paramref name="target"/> in world space.</summary>
        public Vector2 ShapeGetClosestPoint(long shapeId, Vector2 target) => Call("shape_get_closest_point", shapeId, target).AsVector2();

        /// <summary>Applies aerodynamic drag and lift forces from wind to this shape.</summary>
        public void ShapeApplyWind(long shapeId, Vector2 wind, float drag, float lift, bool wake = true) =>
            Call("shape_apply_wind", shapeId, wind, drag, lift, wake);

        // --- Chain API ---

        /// <summary>Creates a chain shape on a body and returns its packed <c>b2ChainId</c>.</summary>
        public long ChainCreate(long bodyId, Dictionary def) => Call("chain_create", bodyId, def).AsInt64();

        /// <summary>Destroys a chain shape and all its child segments.</summary>
        public void ChainDestroy(long chainId) => Call("chain_destroy", chainId);

        /// <summary>Returns true if the packed <c>b2ChainId</c> is valid.</summary>
        public bool ChainIsValid(long chainId) => Call("chain_is_valid", chainId).AsBool();

        /// <summary>Gets the packed <c>b2WorldId</c> owning this chain.</summary>
        public long ChainGetWorld(long chainId) => Call("chain_get_world", chainId).AsInt64();

        /// <summary>Gets the number of segments in this chain.</summary>
        public int ChainGetSegmentCount(long chainId) => Call("chain_get_segment_count", chainId).AsInt32();

        /// <summary>Gets all child segment packed <c>b2ShapeId</c> handles in this chain.</summary>
        public long[] ChainGetSegments(long chainId) => Call("chain_get_segments", chainId).AsInt64Array();

        /// <summary>Sets the surface material on every segment of the chain.</summary>
        public void ChainSetAllSurfaceMaterials(long chainId, Dictionary material) =>
            Call("chain_set_all_surface_materials", chainId, material);

        /// <summary>Sets the surface material on one segment of the chain.</summary>
        public void ChainSetSurfaceMaterial(long chainId, Dictionary material, int segmentIndex) =>
            Call("chain_set_surface_material", chainId, material, segmentIndex);

        /// <summary>Gets the surface material on one segment of the chain.</summary>
        public Dictionary ChainGetSurfaceMaterial(long chainId, int segmentIndex) =>
            Call("chain_get_surface_material", chainId, segmentIndex).AsGodotDictionary();

        // --- Contact API ---

        /// <summary>Returns true if the packed 3-int <c>b2ContactId</c> is still valid.</summary>
        public bool ContactIsValid(int[] contactId) => Call("contact_is_valid", Variant.CreateFrom(contactId)).AsBool();

        /// <summary>Gets contact data (shape IDs and manifold) for a valid <c>b2ContactId</c>.</summary>
        public Dictionary ContactGetData(int[] contactId) =>
            Call("contact_get_data", Variant.CreateFrom(contactId)).AsGodotDictionary();
    }
}
