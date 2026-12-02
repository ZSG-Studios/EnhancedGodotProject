using Godot;
using Godot.Collections;

namespace Gde
{
    /// <summary>
    /// Typed C# wrapper for <c>Box2DNativeDynamicTree</c>, exposing Box2D's standalone
    /// dynamic AABB BVH tree for general spatial indexing, ray casting, and box sweeping.
    /// </summary>
    public class Box2DNativeDynamicTree : GdeObject
    {
        /// <summary>Creates a new <c>Box2DNativeDynamicTree</c> wrapper. Call <see cref="Create"/> to initialize the tree.</summary>
        public Box2DNativeDynamicTree() : base("Box2DNativeDynamicTree") { }

        /// <summary>Wraps an existing native <c>Box2DNativeDynamicTree</c> object.</summary>
        public Box2DNativeDynamicTree(GodotObject native) : base(native) { }

        /// <summary>Allocates and initializes the internal dynamic tree with <paramref name="proxyCapacity"/> slots.</summary>
        public void Create(int proxyCapacity = 16) => Call("create", proxyCapacity);

        /// <summary>Frees the internal dynamic tree.</summary>
        public void Destroy() => Call("destroy");

        /// <summary>Returns true if the dynamic tree has been created and not destroyed.</summary>
        public bool IsValid() => Call("is_valid").AsBool();

        /// <summary>Inserts a proxy with the given bounds, category mask, and 64-bit user data; returns its proxy ID.</summary>
        public int CreateProxy(Rect2 aabb, long categoryBits, long userData) =>
            Call("create_proxy", aabb, categoryBits, userData).AsInt32();

        /// <summary>Removes a proxy from the tree.</summary>
        public void DestroyProxy(int proxyId) => Call("destroy_proxy", proxyId);

        /// <summary>Moves a proxy to new bounds.</summary>
        public void MoveProxy(int proxyId, Rect2 aabb) => Call("move_proxy", proxyId, aabb);

        /// <summary>Updates the category bitmask of a proxy.</summary>
        public void SetCategoryBits(int proxyId, long categoryBits) => Call("set_category_bits", proxyId, categoryBits);

        /// <summary>Gets the category bitmask of a proxy.</summary>
        public long GetCategoryBits(int proxyId) => Call("get_category_bits", proxyId).AsInt64();

        /// <summary>Gets the 64-bit user data of a proxy.</summary>
        public long GetUserData(int proxyId) => Call("get_user_data", proxyId).AsInt64();

        /// <summary>Gets the current AABB bounds of a proxy.</summary>
        public Rect2 GetProxyBounds(int proxyId) => Call("get_proxy_bounds", proxyId).AsRect2();

        /// <summary>Queries proxies overlapping <paramref name="aabb"/> matching <paramref name="maskBits"/>.</summary>
        public Dictionary OverlapAabb(Rect2 aabb, long maskBits = -1, int maxResults = 64) =>
            Call("overlap_aabb", aabb, maskBits, maxResults).AsGodotDictionary();

        /// <summary>Queries all proxies overlapping <paramref name="aabb"/> without category filtering.</summary>
        public Dictionary OverlapAabbAll(Rect2 aabb, int maxResults = 64) =>
            Call("overlap_aabb_all", aabb, maxResults).AsGodotDictionary();

        /// <summary>Casts a ray through the tree and returns matching proxy hits and traversal stats.</summary>
        public Dictionary CastRay(Vector2 origin, Vector2 translation, float maxFraction = 1.0f, long maskBits = -1, int maxResults = 64) =>
            Call("cast_ray", origin, translation, maxFraction, maskBits, maxResults).AsGodotDictionary();

        /// <summary>Sweeps an AABB through the tree and returns matching proxy hits and traversal stats.</summary>
        public Dictionary CastBox(Rect2 box, Vector2 translation, float maxFraction = 1.0f, long maskBits = -1, int maxResults = 64) =>
            Call("cast_box", box, translation, maxFraction, maskBits, maxResults).AsGodotDictionary();

        /// <summary>Returns the current height of the binary tree.</summary>
        public int GetHeight() => Call("get_height").AsInt32();

        /// <summary>Returns the surface area heuristic ratio of internal nodes to root.</summary>
        public float GetAreaRatio() => Call("get_area_ratio").AsSingle();

        /// <summary>Returns the bounding box containing the entire tree.</summary>
        public Rect2 GetRootBounds() => Call("get_root_bounds").AsRect2();

        /// <summary>Returns the number of active proxies in the tree.</summary>
        public int GetProxyCount() => Call("get_proxy_count").AsInt32();

        /// <summary>Returns the memory footprint in bytes of the tree.</summary>
        public long GetByteCount() => Call("get_byte_count").AsInt64();

        /// <summary>Validates internal tree invariants (debug diagnostic).</summary>
        public void Validate() => Call("validate");
    }
}
