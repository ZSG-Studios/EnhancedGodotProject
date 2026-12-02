// C# wrapper for the gde_box3d Box3DReplayPlayer class: replays a Box3D recording frame by frame.
using Godot;
using Godot.Collections;

namespace Gde
{
    /// <summary>
    /// Replays a recording made with <see cref="Box3DNative.WorldStartRecording"/>. The replayed bodies live in
    /// the world id reported by <see cref="GetWorldId"/>; step frames, then read them like any other body.
    /// </summary>
    public sealed class Box3DReplayPlayer : GdeObject
    {
        public Box3DReplayPlayer() : base("Box3DReplayPlayer") { }

        /// <summary>Loads recording bytes. False when the data is not a valid replay.</summary>
        public bool Create(byte[] data, int workerCount = 1) =>
            Call("create", Variant.CreateFrom(data), workerCount).AsBool();

        public void Destroy() => Call("destroy");

        public bool IsValid => Call("is_valid").AsBool();

        /// <summary>Advances one frame; returns false at the end.</summary>
        public bool StepFrame() => Call("step_frame").AsBool();

        public void SubStepFrame() => Call("sub_step_frame");

        public void Restart() => Call("restart");

        public void SeekFrame(int targetFrame) => Call("seek_frame", targetFrame);

        public long GetWorldId() => Call("get_world_id").AsInt64();

        public int GetFrame() => Call("get_frame").AsInt32();

        public int GetFrameCount() => Call("get_frame_count").AsInt32();

        public bool IsAtEnd() => Call("is_at_end").AsBool();

        public bool IsAtPreStep() => Call("is_at_pre_step").AsBool();

        /// <summary>True when the replay left the recorded trajectory (for example after seeking).</summary>
        public bool HasDiverged() => Call("has_diverged").AsBool();

        /// <summary>Keys: frame_count, body_count, keyframe bytes.</summary>
        public Dictionary GetInfo() => Call("get_info").AsGodotDictionary();

        public int GetDivergeFrame() => Call("get_diverge_frame").AsInt32();

        public void SetWorkerCount(int count) => Call("set_worker_count", count);

        public void SetKeyframePolicy(long budgetBytes, int minIntervalFrames) =>
            Call("set_keyframe_policy", budgetBytes, minIntervalFrames);

        public long GetKeyframeBudget() => Call("get_keyframe_budget").AsInt64();

        public int GetKeyframeMinInterval() => Call("get_keyframe_min_interval").AsInt32();

        public int GetKeyframeInterval() => Call("get_keyframe_interval").AsInt32();

        public long GetKeyframeBytes() => Call("get_keyframe_bytes").AsInt64();

        public int GetBodyCount() => Call("get_body_count").AsInt32();

        /// <summary>Library body id of a replayed body, by index.</summary>
        public long GetBodyId(int index) => Call("get_body_id", index).AsInt64();

        public void EnableDebugShapeTracking() => Call("enable_debug_shape_tracking");

        public int GetTrackedDebugShapeCount() => Call("get_tracked_debug_shape_count").AsInt32();

        /// <summary>Keys: segments, points, spheres, capsules, bounds, boxes, strings, shapes.</summary>
        public Dictionary DrawFrameQueries(Dictionary options, int queryIndex = -1, int selectedIndex = -1) =>
            Call("draw_frame_queries", Variant.CreateFrom(options), queryIndex, selectedIndex).AsGodotDictionary();

        public int GetFrameQueryCount() => Call("get_frame_query_count").AsInt32();

        /// <summary>Keys: valid, type, filter, aabb, origin, translation, hit_count, key, id, name.</summary>
        public Dictionary GetFrameQuery(int index) => Call("get_frame_query", index).AsGodotDictionary();

        /// <summary>Keys: shape_id, point, normal, fraction.</summary>
        public Dictionary GetFrameQueryHit(int queryIndex, int hitIndex) =>
            Call("get_frame_query_hit", queryIndex, hitIndex).AsGodotDictionary();
    }
}
