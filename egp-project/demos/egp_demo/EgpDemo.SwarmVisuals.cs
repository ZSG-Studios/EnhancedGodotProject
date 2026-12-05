#nullable enable
using System;
using Godot;

namespace Egp.Demo;

public partial class EgpDemo
{
    private const int SwarmVisualCapacity = DemoLink.MaxBots;
    private const int SwarmVisualStride = 12;
    private const float SwarmSmoothingSeconds = 0.08f;
    private const double SwarmUploadInterval = 1.0 / 60.0;

    private struct PatrolVisualPose
    {
        public bool Active;
        public Vector2 From;
        public Vector2 Target;
        public float FromHeading;
        public float TargetHeading;
        public float Progress;

        public readonly Vector2 Position => From.Lerp(Target, Progress);
        public readonly float Heading => Mathf.LerpAngle(FromHeading, TargetHeading, Progress);
    }

    private MultiMeshInstance3D? _swarmVisuals;
    private readonly PatrolVisualPose[] _swarmPoses = new PatrolVisualPose[SwarmVisualCapacity];
    private readonly float[] _swarmVisualBuffer = new float[SwarmVisualCapacity * SwarmVisualStride];
    private double _swarmUploadTime = SwarmUploadInterval;
    private bool _swarmVisualDirty;

    private void UpdateSwarmVisuals(ReadOnlySpan<Vector2> positions)
    {
        int active = 0;
        for (int slot = 0; slot < _swarmPoses.Length; slot++)
        {
            ref PatrolVisualPose pose = ref _swarmPoses[slot];
            if (slot >= positions.Length || !positions[slot].IsFinite())
            {
                _swarmVisualDirty |= pose.Active;
                pose = default;
                continue;
            }

            active++;
            Vector2 position = positions[slot];
            if (!pose.Active)
            {
                pose = new PatrolVisualPose { Active = true, From = position, Target = position, Progress = 1f };
                _swarmVisualDirty = true;
            }
            else if (position != pose.Target)
            {
                Vector2 travel = position - pose.Target;
                pose.From = pose.Position;
                pose.FromHeading = pose.Heading;
                pose.Target = position;
                if (travel.LengthSquared() >= 0.0004f)
                    pose.TargetHeading = Mathf.Atan2(-travel.X, -travel.Y);
                pose.Progress = 0f;
                _swarmVisualDirty = true;
            }
        }

        if (active == 0 && _swarmVisuals is not null)
        {
            _swarmVisuals.Multimesh.VisibleInstanceCount = 0;
            _swarmVisuals.Visible = false;
            _swarmVisualDirty = false;
        }
    }

    private void TickSwarmVisuals(double delta)
    {
        _swarmUploadTime += delta;
        if (!_swarmVisualDirty)
        {
            _swarmUploadTime = Math.Min(_swarmUploadTime, SwarmUploadInterval);
            return;
        }

        float step = (float)(delta / SwarmSmoothingSeconds);
        for (int slot = 0; slot < _swarmPoses.Length; slot++)
        {
            ref PatrolVisualPose pose = ref _swarmPoses[slot];
            if (pose.Active && pose.Progress < 1f)
                pose.Progress = Math.Min(1f, pose.Progress + step);
        }

        if (_swarmUploadTime < SwarmUploadInterval)
            return;

        _swarmUploadTime %= SwarmUploadInterval;
        int count = 0;
        bool moving = false;
        foreach (PatrolVisualPose pose in _swarmPoses)
        {
            if (!pose.Active)
                continue;

            WriteSwarmTransform(count++, pose.Position, pose.Heading);
            moving |= pose.Progress < 1f;
        }

        MultiMeshInstance3D visuals = _swarmVisuals ??= CreateSwarmVisuals();
        visuals.Multimesh.Buffer = _swarmVisualBuffer;
        visuals.Multimesh.VisibleInstanceCount = count;
        visuals.Visible = count > 0;
        _swarmVisualDirty = moving;
    }

    private void WriteSwarmTransform(int instance, Vector2 position, float heading)
    {
        // Godot packs a row-major 3x4 transform. The mesh faces -Z at zero heading.
        (float sine, float cosine) = MathF.SinCos(heading);
        int offset = instance * SwarmVisualStride;
        _swarmVisualBuffer[offset] = cosine;
        _swarmVisualBuffer[offset + 2] = sine;
        _swarmVisualBuffer[offset + 3] = position.X;
        _swarmVisualBuffer[offset + 5] = 1f;
        _swarmVisualBuffer[offset + 8] = -sine;
        _swarmVisualBuffer[offset + 10] = cosine;
        _swarmVisualBuffer[offset + 11] = position.Y;
    }

    private MultiMeshInstance3D CreateSwarmVisuals()
    {
        var mesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            Mesh = CreatePatrolRoverMesh(),
            InstanceCount = SwarmVisualCapacity,
            VisibleInstanceCount = 0,
        };
        var visuals = new MultiMeshInstance3D
        {
            Name = "PatrolRovers",
            Multimesh = mesh,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            PhysicsInterpolationMode = PhysicsInterpolationModeEnum.Off,
            Visible = false,
        };
        AddChild(visuals);
        return visuals;
    }

    private static ArrayMesh CreatePatrolRoverMesh()
    {
        using var surface = new SurfaceTool();
        surface.Begin(Mesh.PrimitiveType.Triangles);
        var material = Material(Colors.White);
        material.VertexColorUseAsAlbedo = true;
        material.VertexColorIsSrgb = true;
        surface.SetMaterial(material);

        var chassis = new Color("55636a");
        var body = new Color("d69b49");
        var glass = new Color("3f6268");
        Box(new Vector3(1.11f, 0.27f, 1.78f), new Vector3(0, 0.38f, 0), chassis);
        Box(new Vector3(1.03f, 0.40f, 1.42f), new Vector3(0, 0.62f, -0.06f), body);
        Box(new Vector3(0.78f, 0.27f, 0.66f), new Vector3(0, 0.94f, -0.25f), glass);
        Box(new Vector3(0.65f, 0.18f, 0.47f), new Vector3(0, 0.69f, 0.57f), chassis);

        using var wheel = new CylinderMesh { TopRadius = 0.28f, BottomRadius = 0.28f, Height = 0.24f, RadialSegments = 8, Rings = 0 };
        Basis axle = new(Vector3.Back, Mathf.Pi / 2f);
        var rubber = new Color("242a2d");
        var headlight = new Color("e0fce1");
        var taillight = new Color("ed7450");
        foreach (float side in new[] { -1f, 1f })
        {
            AppendPart(wheel, new Vector3(side * 0.60f, 0.28f, -0.56f), axle, rubber);
            AppendPart(wheel, new Vector3(side * 0.60f, 0.28f, 0.56f), axle, rubber);
            Box(new Vector3(0.17f, 0.12f, 0.08f), new Vector3(side * 0.35f, 0.62f, -0.80f), headlight);
            Box(new Vector3(0.13f, 0.10f, 0.08f), new Vector3(side * 0.40f, 0.53f, 0.88f), taillight);
        }
        return surface.Commit();

        void Box(Vector3 size, Vector3 center, Color color)
        {
            using var box = new BoxMesh { Size = size };
            AppendPart(box, center, Basis.Identity, color);
        }

        void AppendPart(PrimitiveMesh part, Vector3 center, Basis basis, Color color)
        {
            using var arrays = part.SurfaceGetArrays(0);
            Vector3[] vertices = arrays[(int)Mesh.ArrayType.Vertex].AsVector3Array();
            Vector3[] normals = arrays[(int)Mesh.ArrayType.Normal].AsVector3Array();
            int[] indices = arrays[(int)Mesh.ArrayType.Index].AsInt32Array();
            foreach (int index in indices)
            {
                surface.SetColor(color);
                surface.SetNormal(basis * normals[index]);
                surface.AddVertex(center + basis * vertices[index]);
            }
        }
    }
}
