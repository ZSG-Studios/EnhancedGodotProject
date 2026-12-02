using Godot;
using Godot.Collections;

namespace Gde
{
    public partial class Box2DNative
    {
        // --- Geometry, Polygons, Hulls, Chains ---

        /// <summary>Computes a convex hull from up to 8 points.</summary>
        public Dictionary ComputeHull(Vector2[] points) =>
            Call("compute_hull", Variant.CreateFrom(points)).AsGodotDictionary();

        /// <summary>Validates that a hull dictionary is convex and non-degenerate.</summary>
        public bool ValidateHull(Dictionary hull) => Call("validate_hull", hull).AsBool();

        /// <summary>Constructs a convex polygon from a computed hull and optional rounding radius.</summary>
        public Dictionary MakePolygon(Dictionary hull, float radius = 0.0f) =>
            Call("make_polygon", hull, radius).AsGodotDictionary();

        /// <summary>Constructs an offset convex polygon from a computed hull.</summary>
        public Dictionary MakeOffsetPolygon(Dictionary hull, Vector2 position, float rotation) =>
            Call("make_offset_polygon", hull, position, rotation).AsGodotDictionary();

        /// <summary>Constructs an offset rounded convex polygon from a computed hull.</summary>
        public Dictionary MakeOffsetRoundedPolygon(Dictionary hull, Vector2 position, float rotation, float radius) =>
            Call("make_offset_rounded_polygon", hull, position, rotation, radius).AsGodotDictionary();

        /// <summary>Constructs a square polygon with the given half-width.</summary>
        public Dictionary MakeSquare(float halfWidth) => Call("make_square", halfWidth).AsGodotDictionary();

        /// <summary>Constructs a box polygon with the given half-extents.</summary>
        public Dictionary MakeBox(float halfWidth, float halfHeight) => Call("make_box", halfWidth, halfHeight).AsGodotDictionary();

        /// <summary>Constructs a rounded box polygon.</summary>
        public Dictionary MakeRoundedBox(float halfWidth, float halfHeight, float radius) =>
            Call("make_rounded_box", halfWidth, halfHeight, radius).AsGodotDictionary();

        /// <summary>Constructs an offset and rotated box polygon.</summary>
        public Dictionary MakeOffsetBox(float halfWidth, float halfHeight, Vector2 center, float rotation) =>
            Call("make_offset_box", halfWidth, halfHeight, center, rotation).AsGodotDictionary();

        /// <summary>Constructs an offset, rotated, rounded box polygon.</summary>
        public Dictionary MakeOffsetRoundedBox(float halfWidth, float halfHeight, Vector2 center, float rotation, float radius) =>
            Call("make_offset_rounded_box", halfWidth, halfHeight, center, rotation, radius).AsGodotDictionary();

        /// <summary>Transforms a polygon by <paramref name="transform"/>.</summary>
        public Dictionary TransformPolygon(Transform2D transform, Dictionary polygon) =>
            Call("transform_polygon", transform, polygon).AsGodotDictionary();

        /// <summary>Merges adjacent polygons into chain loops (<c>chains</c> array and <c>status</c>).</summary>
        public Dictionary ComputeChains(Array polygons, float weldTolerance = 0.005f) =>
            Call("compute_chains", polygons, weldTolerance).AsGodotDictionary();

        // --- Mass & Bounds ---

        /// <summary>Computes mass data for a circle at <paramref name="density"/>.</summary>
        public Dictionary ComputeCircleMass(Dictionary circle, float density) => Call("compute_circle_mass", circle, density).AsGodotDictionary();

        /// <summary>Computes mass data for a capsule at <paramref name="density"/>.</summary>
        public Dictionary ComputeCapsuleMass(Dictionary capsule, float density) => Call("compute_capsule_mass", capsule, density).AsGodotDictionary();

        /// <summary>Computes mass data for a polygon at <paramref name="density"/>.</summary>
        public Dictionary ComputePolygonMass(Dictionary polygon, float density) => Call("compute_polygon_mass", polygon, density).AsGodotDictionary();

        /// <summary>Computes the world-space AABB of a transformed circle.</summary>
        public Rect2 ComputeCircleBounds(Dictionary circle, Transform2D transform) => Call("compute_circle_bounds", circle, transform).AsRect2();

        /// <summary>Computes the world-space AABB of a transformed capsule.</summary>
        public Rect2 ComputeCapsuleBounds(Dictionary capsule, Transform2D transform) => Call("compute_capsule_bounds", capsule, transform).AsRect2();

        /// <summary>Computes the world-space AABB of a transformed polygon.</summary>
        public Rect2 ComputePolygonBounds(Dictionary polygon, Transform2D transform) => Call("compute_polygon_bounds", polygon, transform).AsRect2();

        /// <summary>Computes the world-space AABB of a transformed segment.</summary>
        public Rect2 ComputeSegmentBounds(Dictionary segment, Transform2D transform) => Call("compute_segment_bounds", segment, transform).AsRect2();

        // --- Point Tests & Local Casts ---

        /// <summary>Tests if a local-space point lies inside a circle.</summary>
        public bool PointInCircle(Dictionary circle, Vector2 point) => Call("point_in_circle", circle, point).AsBool();

        /// <summary>Tests if a local-space point lies inside a capsule.</summary>
        public bool PointInCapsule(Dictionary capsule, Vector2 point) => Call("point_in_capsule", capsule, point).AsBool();

        /// <summary>Tests if a local-space point lies inside a convex polygon.</summary>
        public bool PointInPolygon(Dictionary polygon, Vector2 point) => Call("point_in_polygon", polygon, point).AsBool();

        /// <summary>Casts a local-space ray against a circle.</summary>
        public Dictionary CastRayCircle(Dictionary circle, Vector2 origin, Vector2 translation, float maxFraction = 1.0f) =>
            Call("cast_ray_circle", circle, origin, translation, maxFraction).AsGodotDictionary();

        /// <summary>Casts a local-space ray against a capsule.</summary>
        public Dictionary CastRayCapsule(Dictionary capsule, Vector2 origin, Vector2 translation, float maxFraction = 1.0f) =>
            Call("cast_ray_capsule", capsule, origin, translation, maxFraction).AsGodotDictionary();

        /// <summary>Casts a local-space ray against a line segment.</summary>
        public Dictionary CastRaySegment(Dictionary segment, Vector2 origin, Vector2 translation, float maxFraction = 1.0f, bool oneSided = false) =>
            Call("cast_ray_segment", segment, origin, translation, maxFraction, oneSided).AsGodotDictionary();

        /// <summary>Casts a local-space ray against a convex polygon.</summary>
        public Dictionary CastRayPolygon(Dictionary polygon, Vector2 origin, Vector2 translation, float maxFraction = 1.0f) =>
            Call("cast_ray_polygon", polygon, origin, translation, maxFraction).AsGodotDictionary();

        /// <summary>Casts a shape proxy against a circle.</summary>
        public Dictionary CastShapeCircle(Dictionary circle, Dictionary proxy, Vector2 translation, float maxFraction = 1.0f, bool canEncroach = false) =>
            Call("cast_shape_circle", circle, proxy, translation, maxFraction, canEncroach).AsGodotDictionary();

        /// <summary>Casts a shape proxy against a capsule.</summary>
        public Dictionary CastShapeCapsule(Dictionary capsule, Dictionary proxy, Vector2 translation, float maxFraction = 1.0f, bool canEncroach = false) =>
            Call("cast_shape_capsule", capsule, proxy, translation, maxFraction, canEncroach).AsGodotDictionary();

        /// <summary>Casts a shape proxy against a line segment.</summary>
        public Dictionary CastShapeSegment(Dictionary segment, Dictionary proxy, Vector2 translation, float maxFraction = 1.0f, bool canEncroach = false) =>
            Call("cast_shape_segment", segment, proxy, translation, maxFraction, canEncroach).AsGodotDictionary();

        /// <summary>Casts a shape proxy against a convex polygon.</summary>
        public Dictionary CastShapePolygon(Dictionary polygon, Dictionary proxy, Vector2 translation, float maxFraction = 1.0f, bool canEncroach = false) =>
            Call("cast_shape_polygon", polygon, proxy, translation, maxFraction, canEncroach).AsGodotDictionary();

        /// <summary>Performs a linear shape cast of moving <paramref name="proxyB"/> against fixed <paramref name="proxyA"/>.</summary>
        public Dictionary CastShapePair(Dictionary proxyA, Dictionary proxyB, Transform2D transformBInA, Vector2 translationB, float maxFraction = 1.0f, bool canEncroach = false) =>
            Call("cast_shape_pair", proxyA, proxyB, transformBInA, translationB, maxFraction, canEncroach).AsGodotDictionary();

        /// <summary>Constructs a distance/cast shape proxy from points and radius.</summary>
        public Dictionary MakeProxy(Vector2[] points, float radius = 0.0f) =>
            Call("make_proxy", Variant.CreateFrom(points), radius).AsGodotDictionary();

        /// <summary>Constructs a transformed distance/cast shape proxy.</summary>
        public Dictionary MakeOffsetProxy(Vector2[] points, float radius, Vector2 position, float rotation) =>
            Call("make_offset_proxy", Variant.CreateFrom(points), radius, position, rotation).AsGodotDictionary();

        // --- Distance, Sweep, TOI & Manifolds ---

        /// <summary>Computes the closest points and squared distance between two line segments.</summary>
        public Dictionary ComputeSegmentDistance(Vector2 p1, Vector2 q1, Vector2 p2, Vector2 q2) =>
            Call("compute_segment_distance", p1, q1, p2, q2).AsGodotDictionary();

        /// <summary>Computes the GJK closest points and distance between two shape proxies.</summary>
        public Dictionary ComputeShapeDistance(Dictionary proxyA, Dictionary proxyB, Transform2D transformBInA, bool useRadii = true) =>
            Call("compute_shape_distance", proxyA, proxyB, transformBInA, useRadii).AsGodotDictionary();

        /// <summary>Evaluates a sweep transform at normalized time <paramref name="time"/> in [0, 1].</summary>
        public Transform2D GetSweepTransform(Dictionary sweep, float time) =>
            Call("get_sweep_transform", sweep, time).AsTransform2D();

        /// <summary>Computes the time of impact between two swept shape proxies.</summary>
        public Dictionary ComputeTimeOfImpact(Dictionary proxyA, Dictionary proxyB, Dictionary sweepA, Dictionary sweepB, float maxFraction = 1.0f) =>
            Call("compute_time_of_impact", proxyA, proxyB, sweepA, sweepB, maxFraction).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between two circles.</summary>
        public Dictionary CollideCircles(Dictionary circleA, Dictionary circleB, Transform2D xf) =>
            Call("collide_circles", circleA, circleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a capsule and a circle.</summary>
        public Dictionary CollideCapsuleAndCircle(Dictionary capsuleA, Dictionary circleB, Transform2D xf) =>
            Call("collide_capsule_and_circle", capsuleA, circleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a segment and a circle.</summary>
        public Dictionary CollideSegmentAndCircle(Dictionary segmentA, Dictionary circleB, Transform2D xf) =>
            Call("collide_segment_and_circle", segmentA, circleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a polygon and a circle.</summary>
        public Dictionary CollidePolygonAndCircle(Dictionary polygonA, Dictionary circleB, Transform2D xf) =>
            Call("collide_polygon_and_circle", polygonA, circleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between two capsules.</summary>
        public Dictionary CollideCapsules(Dictionary capsuleA, Dictionary capsuleB, Transform2D xf) =>
            Call("collide_capsules", capsuleA, capsuleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a segment and a capsule.</summary>
        public Dictionary CollideSegmentAndCapsule(Dictionary segmentA, Dictionary capsuleB, Transform2D xf) =>
            Call("collide_segment_and_capsule", segmentA, capsuleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a polygon and a capsule.</summary>
        public Dictionary CollidePolygonAndCapsule(Dictionary polygonA, Dictionary capsuleB, Transform2D xf) =>
            Call("collide_polygon_and_capsule", polygonA, capsuleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between two convex polygons.</summary>
        public Dictionary CollidePolygons(Dictionary polygonA, Dictionary polygonB, Transform2D xf) =>
            Call("collide_polygons", polygonA, polygonB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a segment and a convex polygon.</summary>
        public Dictionary CollideSegmentAndPolygon(Dictionary segmentA, Dictionary polygonB, Transform2D xf) =>
            Call("collide_segment_and_polygon", segmentA, polygonB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a chain segment and a circle.</summary>
        public Dictionary CollideChainSegmentAndCircle(Dictionary segmentA, Dictionary circleB, Transform2D xf) =>
            Call("collide_chain_segment_and_circle", segmentA, circleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a chain segment and a capsule.</summary>
        public Dictionary CollideChainSegmentAndCapsule(Dictionary segmentA, Dictionary capsuleB, Transform2D xf) =>
            Call("collide_chain_segment_and_capsule", segmentA, capsuleB, xf).AsGodotDictionary();

        /// <summary>Computes the local contact manifold between a chain segment and a polygon.</summary>
        public Dictionary CollideChainSegmentAndPolygon(Dictionary segmentA, Dictionary polygonB, Transform2D xf) =>
            Call("collide_chain_segment_and_polygon", segmentA, polygonB, xf).AsGodotDictionary();

        // --- Character Mover Plane Solver ---

        /// <summary>Solves a character mover translation against collision planes and returns updated planes.</summary>
        public Dictionary SolvePlanes(Vector2 targetDelta, Array planes) =>
            Call("solve_planes", targetDelta, planes).AsGodotDictionary();

        /// <summary>Clips a velocity vector against solved collision planes.</summary>
        public Vector2 ClipVector(Vector2 vector, Array planes) =>
            Call("clip_vector", vector, planes).AsVector2();

        // --- Math, Diagnostics, Timer & Library Info ---

        /// <summary>Deterministic cross-platform <c>atan2(y, x)</c> in radians.</summary>
        public float Atan2(float y, float x) => Call("atan2", y, x).AsSingle();

        /// <summary>Computes the rotation angle in radians between two unit vectors.</summary>
        public float ComputeRotationBetweenUnitVectors(Vector2 v1, Vector2 v2) =>
            Call("compute_rotation_between_unit_vectors", v1, v2).AsSingle();

        /// <summary>Returns the Box2D library version (<c>major</c>, <c>minor</c>, <c>revision</c>).</summary>
        public Dictionary GetVersion() => Call("get_version").AsGodotDictionary();

        /// <summary>Returns total heap bytes currently allocated by Box2D.</summary>
        public long GetByteCount() => Call("get_byte_count").AsInt64();

        /// <summary>Returns the hex RGB color assigned to constraint graph slot <paramref name="index"/>.</summary>
        public int GetGraphColor(int index) => Call("get_graph_color", index).AsInt32();

        /// <summary>Returns current high-resolution system ticks.</summary>
        public long GetTicks() => Call("get_ticks").AsInt64();

        /// <summary>Returns elapsed milliseconds since <paramref name="ticks"/>.</summary>
        public float GetMilliseconds(long ticks) => Call("get_milliseconds", ticks).AsSingle();

        /// <summary>Returns elapsed milliseconds and updated tick counter (<c>milliseconds</c>, <c>ticks</c>).</summary>
        public Dictionary GetMillisecondsAndReset(long ticks) => Call("get_milliseconds_and_reset", ticks).AsGodotDictionary();

        /// <summary>Returns true if AVX2 SIMD is available on this CPU.</summary>
        public bool IsAvx2Available() => Call("is_avx2_available").AsBool();

        /// <summary>Returns true if Box2D was compiled with double-precision world coordinates.</summary>
        public bool IsDoublePrecision() => Call("is_double_precision").AsBool();

        /// <summary>Sets Box2D's global length-units-per-meter scaling factor.</summary>
        public void SetLengthUnitsPerMeter(float lengthUnits) => Call("set_length_units_per_meter", lengthUnits);

        /// <summary>Gets Box2D's global length-units-per-meter scaling factor.</summary>
        public float GetLengthUnitsPerMeter() => Call("get_length_units_per_meter").AsSingle();
    }
}
