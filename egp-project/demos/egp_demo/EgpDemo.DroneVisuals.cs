#nullable enable
using System;
using Godot;

namespace Egp.Demo;

public partial class EgpDemo
{
    private const int DroneGridWidth = 64;
    private const int DroneAltitudeLayers = 8;
    private const int DronesPerVisualLayer = DroneGridWidth * DroneGridWidth;
    private const int DroneVisualCount = DronesPerVisualLayer * DroneAltitudeLayers;
    private const int DroneOrbitSamples = 512;
    private const int DroneFlightBits = 7;
    private const int DroneFlightSamples = 1 << DroneFlightBits;
    private const int DroneInstanceStride = 16;
    private const int DroneCustomDataOffset = 12;
    private const int DroneFormationWidth = 4;
    private const int DroneSquadsPerAxis = DroneGridWidth / DroneFormationWidth;
    private const float DroneSquadSpacing = 29f;
    private const float DroneFormationSpacing = 4.2f;
    private const float DroneAltitudeBase = 4.8f;
    private const float DroneAltitudeStep = 2.2f;
    // A small allowance above the one-second snapshot interval avoids pausing between regular arrivals.
    private const float DroneBlendSeconds = 1.05f;
    private static readonly StringName DroneBlendUniform = new("pose_blend");

    private const string DroneOrbitShader = """
        shader_type spatial;
        render_mode unshaded, shadows_disabled, fog_disabled;

        uniform float pose_blend = 1.0;

        void vertex() {
            float group_phase = (INSTANCE_CUSTOM.x + INSTANCE_CUSTOM.y * pose_blend) * TAU;
            float flight_phase = (INSTANCE_CUSTOM.z + INSTANCE_CUSTOM.w * pose_blend) * TAU;
            float c = cos(flight_phase);
            float s = sin(flight_phase);
            vec2 local_position = VERTEX.xz;
            VERTEX.xz = vec2(-c * local_position.x + s * local_position.y,
                             -s * local_position.x - c * local_position.y);
            VERTEX.xz += vec2(cos(group_phase), 0.72 * sin(group_phase)) * 22.0;
            VERTEX.xz += vec2(c, s) * 3.3;
            VERTEX.y += sin(flight_phase * 2.0) * 1.45;
        }

        void fragment() {
            ALBEDO = vec3(0.42, 0.59, 0.87);
        }
        """;

    private MultiMeshInstance3D? _droneVisuals;
    private ShaderMaterial? _droneVisualMaterial;
    private float[]? _droneVisualBuffer;
    private ushort[]? _lastDroneVisualPoses;
    private float _droneVisualBlend = 1f;
    private bool _droneVisualSnapshotPending;

    private void UpdateDroneVisuals(ReadOnlySpan<ushort> poses)
    {
        if (poses.Length != DroneVisualCount)
            return;

        bool continuing = _droneVisuals?.Visible == true;
        if ((continuing || _droneVisualSnapshotPending) && poses.SequenceEqual(_lastDroneVisualPoses))
            return;

        _droneVisuals ??= CreateDroneVisuals();
        float[] buffer = _droneVisualBuffer ??= CreateDroneAnchorBuffer();
        for (int id = 0; id < DroneVisualCount; id++)
        {
            int offset = id * DroneInstanceStride + DroneCustomDataOffset;
            ushort current = poses[id];
            ushort previous = continuing ? _lastDroneVisualPoses![id] : current;
            WriteDronePhase(buffer.AsSpan(offset, 2), current >> DroneFlightBits, previous >> DroneFlightBits, DroneOrbitSamples, continuing);
            WriteDronePhase(buffer.AsSpan(offset + 2, 2), current & (DroneFlightSamples - 1), previous & (DroneFlightSamples - 1), DroneFlightSamples, continuing);
        }

        _droneVisualBlend = continuing ? 0f : 1f;
        poses.CopyTo(_lastDroneVisualPoses ??= new ushort[DroneVisualCount]);
        _droneVisualSnapshotPending = true;
    }

    private void WriteDronePhase(Span<float> pair, int target, int previous, int samples, bool continuing)
    {
        // Keep the current rendered pose when a new snapshot arrives before the previous blend ends.
        float start = continuing ? pair[0] + pair[1] * _droneVisualBlend : target / (float)samples;
        float remaining = continuing ? pair[1] * (1f - _droneVisualBlend) : 0f;
        int advance = (target - previous) & (samples - 1);
        pair[0] = start - MathF.Floor(start);
        pair[1] = remaining + advance / (float)samples;
    }

    private void TickDroneVisuals(double delta)
    {
        if (_droneVisuals is not { } visuals || _droneVisualMaterial is not { } material)
            return;

        if (_droneVisualSnapshotPending)
        {
            // Apply the new custom data and its starting blend in the same render tick.
            visuals.Multimesh.Buffer = _droneVisualBuffer!;
            visuals.Visible = true;
            _droneVisualSnapshotPending = false;
        }
        else
        {
            if (_droneVisualBlend >= 1f || delta <= 0)
                return;
            _droneVisualBlend = Math.Min(1f, _droneVisualBlend + (float)delta / DroneBlendSeconds);
        }
        material.SetShaderParameter(DroneBlendUniform, _droneVisualBlend);
    }

    private void ClearDroneVisuals()
    {
        if (_droneVisuals is not null)
            _droneVisuals.Visible = false;
        _droneVisualBlend = 1f;
        _droneVisualSnapshotPending = false;
    }

    private MultiMeshInstance3D CreateDroneVisuals()
    {
        _droneVisualMaterial = new ShaderMaterial { Shader = new Shader { Code = DroneOrbitShader } };
        var drone = new PrismMesh
        {
            Size = new Vector3(2.50f, 0.62f, 2.35f),
            Material = _droneVisualMaterial,
        };
        var mesh = new MultiMesh
        {
            TransformFormat = MultiMesh.TransformFormatEnum.Transform3D,
            UseCustomData = true,
            Mesh = drone,
            InstanceCount = DroneVisualCount,
            CustomAabb = new Aabb(
                new Vector3(-FieldEdge, 0, -FieldEdge),
                new Vector3(2 * FieldEdge, 24, 2 * FieldEdge)),
        };
        var visuals = new MultiMeshInstance3D
        {
            Name = "FieldDrones",
            Multimesh = mesh,
            CastShadow = GeometryInstance3D.ShadowCastingSetting.Off,
            PhysicsInterpolationMode = PhysicsInterpolationModeEnum.Off,
            Visible = false,
        };
        AddChild(visuals);
        return visuals;
    }

    private static float[] CreateDroneAnchorBuffer()
    {
        var buffer = new float[DroneVisualCount * DroneInstanceStride];
        for (int id = 0; id < DroneVisualCount; id++)
        {
            int offset = id * DroneInstanceStride;
            int column = id % DroneGridWidth;
            int row = id / DroneGridWidth % DroneGridWidth;
            int layer = id / DronesPerVisualLayer;

            // Godot packs a row-major 3x4 transform followed by four custom floats.
            buffer[offset] = buffer[offset + 5] = buffer[offset + 10] = 1f;
            buffer[offset + 3] = FormationAxis(column);
            buffer[offset + 7] = DroneAltitudeBase + layer * DroneAltitudeStep;
            buffer[offset + 11] = FormationAxis(row);
        }
        return buffer;
    }

    private static int DroneSquad(int id) =>
        id % DroneGridWidth / DroneFormationWidth +
        id / DroneGridWidth % DroneGridWidth / DroneFormationWidth * DroneSquadsPerAxis;

    private static float FormationAxis(int index) =>
        (index / DroneFormationWidth - (DroneSquadsPerAxis - 1) * 0.5f) * DroneSquadSpacing +
        (index % DroneFormationWidth - (DroneFormationWidth - 1) * 0.5f) * DroneFormationSpacing;
}
