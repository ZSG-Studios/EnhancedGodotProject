// C# wrapper for the gde_box3d Box3DDynamicTree class: a standalone broad-phase tree (b3DynamicTree).
using Godot;
using Godot.Collections;

namespace Gde
{
    /// <summary>
    /// Standalone broad-phase tree, independent of any physics world. Proxies are AABBs carrying a category bit
    /// mask and a user value; queries return the user values of matching proxies.
    /// </summary>
    public sealed class Box3DDynamicTree : GdeObject
    {
        public Box3DDynamicTree() : base("Box3DDynamicTree") { }

        /// <summary>Allocates the tree. Returns false when already allocated.</summary>
        public bool Create(int proxyCapacity = 16) => Call("create", proxyCapacity).AsBool();

        /// <summary>Frees the tree and every proxy.</summary>
        public void Destroy() => Call("destroy");

        public bool IsValid => Call("is_valid").AsBool();

        /// <summary>Adds a proxy and returns its id, or -1.</summary>
        public int CreateProxy(Aabb aabb, long categoryBits, long userData) =>
            Call("create_proxy", aabb, categoryBits, userData).AsInt32();

        public bool DestroyProxy(int proxyId) => Call("destroy_proxy", proxyId).AsBool();

        /// <summary>Moves a proxy to a new AABB (the caller guarantees the move is small).</summary>
        public bool MoveProxy(int proxyId, Aabb aabb) => Call("move_proxy", proxyId, aabb).AsBool();

        public bool EnlargeProxy(int proxyId, Aabb aabb) => Call("enlarge_proxy", proxyId, aabb).AsBool();

        public bool SetCategoryBits(int proxyId, long categoryBits) => Call("set_category_bits", proxyId, categoryBits).AsBool();

        public long GetCategoryBits(int proxyId) => Call("get_category_bits", proxyId).AsInt64();

        public long GetUserData(int proxyId) => Call("get_user_data", proxyId).AsInt64();

        public Aabb GetAabb(int proxyId) => Call("get_aabb", proxyId).AsAabb();

        /// <summary>Keys: hits (array of {proxy_id, user_data}), stats.</summary>
        public Dictionary Query(Aabb aabb, long maskBits, bool requireAllBits, int maxResults = 0) =>
            Call("query", aabb, maskBits, requireAllBits, maxResults).AsGodotDictionary();

        /// <summary>Keys: found, proxy_id, user_data, min_distance_sqr, stats.</summary>
        public Dictionary QueryClosest(Vector3 point, long maskBits, bool requireAllBits, float maxDistanceSqr = 3.4e38f) =>
            Call("query_closest", point, maskBits, requireAllBits, maxDistanceSqr).AsGodotDictionary();

        /// <summary>Keys: hits (array of {proxy_id, user_data, max_fraction}), stats.</summary>
        public Dictionary RayCast(Vector3 origin, Vector3 translation, long maskBits, bool requireAllBits, int maxResults = 0, float maxFraction = 1.0f) =>
            Call("ray_cast", origin, translation, maskBits, requireAllBits, maxResults, maxFraction).AsGodotDictionary();

        /// <summary>Keys: hits (array of {proxy_id, user_data, max_fraction}), stats.</summary>
        public Dictionary BoxCast(Aabb box, Vector3 translation, long maskBits, bool requireAllBits, int maxResults = 0) =>
            Call("box_cast", box, translation, maskBits, requireAllBits, maxResults).AsGodotDictionary();

        public int GetHeight() => Call("get_height").AsInt32();

        public float GetAreaRatio() => Call("get_area_ratio").AsSingle();

        public Aabb GetRootBounds() => Call("get_root_bounds").AsAabb();

        public int GetProxyCount() => Call("get_proxy_count").AsInt32();

        /// <summary>Rebalances the tree; returns the number of proxies moved.</summary>
        public int Rebuild(bool fullBuild = true) => Call("rebuild", fullBuild).AsInt32();

        public int GetByteCount() => Call("get_byte_count").AsInt32();

        /// <summary>Runs the library's structural checks on the tree.</summary>
        public bool Validate() => Call("validate").AsBool();

        /// <summary>True when no proxy is flagged as moved since the last rebuild.</summary>
        public bool ValidateNoMoved() => Call("validate_no_moved").AsBool();

        public bool Save(string fileName) => Call("save", fileName).AsBool();

        public bool Load(string fileName, float scale = 1.0f) => Call("load", fileName, scale).AsBool();
    }
}
