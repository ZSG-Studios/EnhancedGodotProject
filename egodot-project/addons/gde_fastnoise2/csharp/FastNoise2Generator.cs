// C# wrapper for the gde_fastnoise2 GDExtension (FastNoise2Generator).
using Godot;
using System;

namespace Gde
{
    /// <summary>Basic coherent noise node types for <see cref="FastNoise2Generator.CreateBasic"/>.</summary>
    public enum FastNoise2BasicType
    {
        /// <summary>Simplex noise.</summary>
        Simplex = 0,
        /// <summary>OpenSimplex2S (super simplex).</summary>
        OpenSimplex2 = 1,
        /// <summary>Classic Perlin noise.</summary>
        Perlin = 2,
        /// <summary>Value noise.</summary>
        Value = 3,
    }

    /// <summary>SIMD noise generator built on FastNoise2 node trees.</summary>
    public sealed class FastNoise2Generator : GdeObject
    {
        private const string ClassName = "FastNoise2Generator";

        public FastNoise2Generator() : base(ClassName) { }

        /// <summary>Rebuilds the node tree from a string produced by the FastNoise2 Node Editor.</summary>
        /// <exception cref="InvalidOperationException">The encoded tree is invalid.</exception>
        public void LoadNodeTree(string encoded) => ThrowIfError(Call("load_node_tree", encoded), "load_node_tree");

        /// <summary>Replaces the tree with a single noise node.</summary>
        /// <exception cref="InvalidOperationException">The type is not supported.</exception>
        public void CreateBasic(FastNoise2BasicType type, int seed, float frequency) =>
            ThrowIfError(Call("create_basic", (int)type, seed, frequency), "create_basic");

        public float GetNoise2d(float x, float y, int seed) => Call("get_noise_2d", x, y, seed).AsSingle();
        public float GetNoise3d(float x, float y, float z, int seed) => Call("get_noise_3d", x, y, z, seed).AsSingle();
        public float GetNoise4d(float x, float y, float z, float w, int seed) => Call("get_noise_4d", x, y, z, w, seed).AsSingle();

        /// <summary>Fills a width x height grid, x varying fastest.</summary>
        public float[] SampleGrid2d(int width, int height, float xStart, float yStart, float xStep, float yStep, int seed) =>
            Call("sample_grid_2d", width, height, xStart, yStart, xStep, yStep, seed).AsFloat32Array();

        /// <summary>Fills a width x height x depth grid, x varying fastest, then y, then z.</summary>
        public float[] SampleGrid3d(int width, int height, int depth, float xStart, float yStart, float zStart, float xStep, float yStep, float zStep, int seed) =>
            Call("sample_grid_3d", width, height, depth, xStart, yStart, zStart, xStep, yStep, zStep, seed).AsFloat32Array();

        /// <summary>Like <see cref="SampleGrid2d"/> but the result tiles seamlessly.</summary>
        public float[] SampleTileable2d(int width, int height, float xStep, float yStep, int seed) =>
            Call("sample_tileable_2d", width, height, xStep, yStep, seed).AsFloat32Array();

        public float[] SamplePositions2d(Vector2[] positions, int seed) =>
            Call("sample_positions_2d", Variant.CreateFrom(positions), seed).AsFloat32Array();

        public float[] SamplePositions3d(Vector3[] positions, int seed) =>
            Call("sample_positions_3d", Variant.CreateFrom(positions), seed).AsFloat32Array();

        /// <summary>Lowest value of the last Sample* call.</summary>
        public float OutputMin => Get<float>("output_min");

        /// <summary>Highest value of the last Sample* call.</summary>
        public float OutputMax => Get<float>("output_max");

        /// <summary>The SIMD feature set the node tree runs on, e.g. "AVX512".</summary>
        public string SimdLevel => Get<string>("simd_level");
    }
}
