// Hand-written C# for the Box3DNative members that are hand-written in C++ (box3d_native_manual.cpp).
using Godot;
using Godot.Collections;

namespace Gde
{
    public sealed partial class Box3DNative
    {
        /// <summary>Library id of a physics space, or 0 when the RID is not a live Box3D space.</summary>
        public long WorldIdFromRid(Rid space) => Call("world_id_from_rid", Variant.CreateFrom(space)).AsInt64();

        /// <summary>Library id of a body, or 0 when the RID is not a live Box3D body.</summary>
        public long BodyIdFromRid(Rid body) => Call("body_id_from_rid", Variant.CreateFrom(body)).AsInt64();

        /// <summary>Library id of an area (a sensor body), or 0 when the RID is not a live Box3D area.</summary>
        public long AreaIdFromRid(Rid area) => Call("area_id_from_rid", Variant.CreateFrom(area)).AsInt64();

        /// <summary>Library id of a shape on a body or area, by index, or 0 when there is no such shape.</summary>
        public long ShapeIdFromRid(Rid bodyOrArea, int index = 0) =>
            Call("shape_id_from_rid", Variant.CreateFrom(bodyOrArea), index).AsInt64();

        /// <summary>Library id of a joint, or 0 when the RID is not a live Box3D joint.</summary>
        public long JointIdFromRid(Rid joint) => Call("joint_id_from_rid", Variant.CreateFrom(joint)).AsInt64();

        /// <summary>Milliseconds elapsed since <paramref name="ticks"/>; Y is the new tick count to store.</summary>
        public Vector2 GetMillisecondsAndReset(long ticks) => Call("get_milliseconds_and_reset", ticks).AsVector2();

        /// <summary>X = cosine, Y = sine.</summary>
        public Vector2 ComputeCosSin(float radians) => Call("compute_cos_sin", radians).AsVector2();

        /// <summary>True when the bytes are a replay file this build can replay.</summary>
        public bool ValidateReplay(byte[] data, int workerCount = 1) =>
            Call("validate_replay", Variant.CreateFrom(data), workerCount).AsBool();

        /// <summary>Registers serialized compound bytes and returns the compound handle, or 0.</summary>
        public long CompoundFromBytes(byte[] bytes) => Call("compound_from_bytes", Variant.CreateFrom(bytes)).AsInt64();

        /// <summary>Returns the compound version the bytes were written with, or 0 when invalid.</summary>
        public long ValidateCompound(byte[] bytes) => Call("validate_compound", Variant.CreateFrom(bytes)).AsInt64();

        /// <summary>A compound child capsule with a "valid" key.</summary>
        public Dictionary GetCompoundCapsule(long compoundHandle, int index) =>
            Call("get_compound_capsule", compoundHandle, index).AsGodotDictionary();

        /// <summary>A compound child sphere with a "valid" key.</summary>
        public Dictionary GetCompoundSphere(long compoundHandle, int index) =>
            Call("get_compound_sphere", compoundHandle, index).AsGodotDictionary();

        /// <summary>True while the contact id (three ints) refers to a live contact.</summary>
        public bool ContactIsValid(int[] contactId) => Call("contact_is_valid", Variant.CreateFrom(contactId)).AsBool();

        /// <summary>Contact data for a contact id: manifold, shape ids, normal.</summary>
        public Dictionary ContactGetData(int[] contactId) => Call("contact_get_data", Variant.CreateFrom(contactId)).AsGodotDictionary();

        /// <summary>Keys: distance, point, valid.</summary>
        public Dictionary BodyGetClosestPoint(long bodyId, Vector3 target) =>
            Call("body_get_closest_point", bodyId, target).AsGodotDictionary();

        /// <summary>Keys: mesh_handle, scale, valid.</summary>
        public Dictionary ShapeGetMesh(long shapeId) => Call("shape_get_mesh", shapeId).AsGodotDictionary();

        /// <summary>Prints the world's memory statistics to the log.</summary>
        public void WorldDumpMemoryStats(long worldId) => Call("world_dump_memory_stats", worldId);

        /// <summary>Frees a hull created with one of the hull builders. False when the handle is unknown.</summary>
        public bool DestroyHull(long hullHandle) => Call("destroy_hull", hullHandle).AsBool();

        /// <summary>Frees a mesh built with one of the mesh builders.</summary>
        public bool DestroyMesh(long meshHandle) => Call("destroy_mesh", meshHandle).AsBool();

        /// <summary>Frees a height field built with one of the height field builders.</summary>
        public bool DestroyHeightField(long heightFieldHandle) => Call("destroy_height_field", heightFieldHandle).AsBool();

        /// <summary>Frees a compound.</summary>
        public bool DestroyCompound(long compoundHandle) => Call("destroy_compound", compoundHandle).AsBool();

        /// <summary>Frees a recording handle.</summary>
        public bool DestroyRecordingHandle(long recordingHandle) => Call("destroy_recording_handle", recordingHandle).AsBool();

        /// <summary>Frees every hull, mesh, height field, compound and recording handle this process still owns.</summary>
        public void CleanupAllHandles() => Call("cleanup_all_handles");

        /// <summary>
        /// Character mover plane solver. Keys: position, velocity, iterations; "planes" holds the updated planes.
        /// </summary>
        public Dictionary SolvePlanes(Vector3 targetDelta, Array<Dictionary> planes) =>
            Call("solve_planes", targetDelta, Variant.CreateFrom(planes)).AsGodotDictionary();

        /// <summary>Removes the part of <paramref name="vector"/> that points into any of the planes.</summary>
        public Vector3 ClipVector(Vector3 vector, Array<Dictionary> planes) =>
            Call("clip_vector", vector, Variant.CreateFrom(planes)).AsVector3();
    }
}
