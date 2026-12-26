using Godot;
using LiteEntitySystem;

#nullable enable

namespace Gde.JoltLN
{
    /// <summary>Pose and velocities of a Jolt 3D body at one simulation tick.</summary>
    public readonly record struct JoltLNBodyState3D(
        Vector3 Position, Quaternion Rotation, Vector3 LinearVelocity, Vector3 AngularVelocity)
    {
        public Transform3D Transform => new(new Basis(Rotation), Position);

        internal static JoltLNBodyState3D From2D(in JoltLNBodyState2D state) => new(
            new Vector3(state.PosX, state.PosY, 0), new Quaternion(Vector3.Back, state.Rotation),
            new Vector3(state.VelX, state.VelY, 0), new Vector3(0, 0, state.AngVel));

        internal Transform2D Transform2D => new(Angle, new Vector2(Position.X, Position.Y));
        private float Angle => 2f * Mathf.Atan2(Rotation.Z, Rotation.W);

        internal JoltLNBodyState2D To2D() => new()
        {
            PosX = Position.X, PosY = Position.Y, Rotation = Angle,
            VelX = LinearVelocity.X, VelY = LinearVelocity.Y, AngVel = AngularVelocity.Z,
        };

        internal bool Matches(in JoltLNBodyState3D other, float positionTolerance, float velocityTolerance)
        {
            // Quaternion q and -q describe the same orientation. The chord test avoids acos losing
            // precision for small angles.
            Quaternion difference = (Rotation.Dot(other.Rotation) < 0 ? -Rotation : Rotation) - other.Rotation;
            float rotationTolerance = 2f * Mathf.Sin(Mathf.Min(positionTolerance * 0.025f, Mathf.Pi) * 0.25f);
            return Position.DistanceSquaredTo(other.Position) <= positionTolerance * positionTolerance
                && difference.LengthSquared() <= rotationTolerance * rotationTolerance
                && LinearVelocity.DistanceSquaredTo(other.LinearVelocity) <= velocityTolerance * velocityTolerance
                && AngularVelocity.DistanceSquaredTo(other.AngularVelocity) <= velocityTolerance * velocityTolerance * 0.0025f;
        }

        internal JoltLNBodyState3D ApplyError(in JoltLNBodyState3D prediction, in JoltLNBodyState3D authority) => new(
            Position + (authority.Position - prediction.Position),
            (authority.Rotation * prediction.Rotation.Inverse() * Rotation).Normalized(),
            LinearVelocity + (authority.LinearVelocity - prediction.LinearVelocity),
            AngularVelocity + (authority.AngularVelocity - prediction.AngularVelocity));
    }

    /// <summary>Host-simulated Jolt 3D body. Register this type in place of JoltLNBodyEntity for a Jolt 3D session.</summary>
    public class JoltLNBodyEntity3D : JoltLNBodyEntity
    {
        [SyncVarFlags(SyncFlags.Interpolated)] private SyncVar<float> _posZ;
        [SyncVarFlags(SyncFlags.Interpolated)] private SyncVar<float> _rotX, _rotY, _rotZ, _rotW;
        private SyncVar<float> _velZ, _spinX, _spinY;

        public JoltLNBodyEntity3D(EntityParams parameters) : base(parameters) { }

        public new JoltLNBodyState3D ReadAuthoritativeState() => Read(interpolated: false);
        public Transform3D InterpolatedTransform => Read(interpolated: true).Transform;

        internal override void WriteSimulationState(in JoltLNBodyState3D state)
        {
            // Keep consecutive samples in one hemisphere so normalized interpolation takes the short arc.
            Quaternion previous = new(_rotX.Value, _rotY.Value, _rotZ.Value, _rotW.Value);
            Quaternion rotation = previous.Dot(state.Rotation) < 0 ? -state.Rotation : state.Rotation;
            PosX.Value = state.Position.X;
            PosY.Value = state.Position.Y;
            _posZ.Value = state.Position.Z;
            _rotX.Value = rotation.X;
            _rotY.Value = rotation.Y;
            _rotZ.Value = rotation.Z;
            _rotW.Value = rotation.W;
            VelX.Value = state.LinearVelocity.X;
            VelY.Value = state.LinearVelocity.Y;
            _velZ.Value = state.LinearVelocity.Z;
            _spinX.Value = state.AngularVelocity.X;
            _spinY.Value = state.AngularVelocity.Y;
            AngVel.Value = state.AngularVelocity.Z;
        }

        internal override JoltLNBodyState3D ReadPresentationState() => Read(interpolated: true);

        private JoltLNBodyState3D Read(bool interpolated)
        {
            Quaternion rotation = interpolated
                ? new(_rotX.InterpolatedValue, _rotY.InterpolatedValue, _rotZ.InterpolatedValue, _rotW.InterpolatedValue)
                : new(_rotX.Value, _rotY.Value, _rotZ.Value, _rotW.Value);
            return new JoltLNBodyState3D(
                interpolated ? new(PosX.InterpolatedValue, PosY.InterpolatedValue, _posZ.InterpolatedValue)
                    : new(PosX.Value, PosY.Value, _posZ.Value),
                rotation.LengthSquared() > 0 ? rotation.Normalized() : Quaternion.Identity,
                new Vector3(VelX.Value, VelY.Value, _velZ.Value), new Vector3(_spinX.Value, _spinY.Value, AngVel.Value));
        }
    }

    /// <summary>Jolt 3D pawn predicted by its owning client and followed by other clients.</summary>
    public abstract class JoltLNPawn3D : JoltLNPawn
    {
        [SyncVarFlags(SyncFlags.Interpolated)] private SyncVar<float> _posZ;
        [SyncVarFlags(SyncFlags.Interpolated)] private SyncVar<float> _rotX, _rotY, _rotZ, _rotW;
        private SyncVar<float> _velZ, _spinX, _spinY;

        protected JoltLNPawn3D(EntityParams parameters) : base(parameters) { }

        public new JoltLNBodyState3D ReadAuthoritativeState() => Read(interpolated: false);
        public Transform3D InterpolatedTransform => Read(interpolated: true).Transform;
        public Transform3D PresentationTransform3D => ReadPresentationPose().Transform;

        internal override void WriteSimulationState(in JoltLNBodyState3D state)
        {
            // Keep consecutive samples in one hemisphere so normalized interpolation takes the short arc.
            Quaternion previous = new(_rotX.Value, _rotY.Value, _rotZ.Value, _rotW.Value);
            Quaternion rotation = previous.Dot(state.Rotation) < 0 ? -state.Rotation : state.Rotation;
            PosX.Value = state.Position.X;
            PosY.Value = state.Position.Y;
            _posZ.Value = state.Position.Z;
            _rotX.Value = rotation.X;
            _rotY.Value = rotation.Y;
            _rotZ.Value = rotation.Z;
            _rotW.Value = rotation.W;
            VelX.Value = state.LinearVelocity.X;
            VelY.Value = state.LinearVelocity.Y;
            _velZ.Value = state.LinearVelocity.Z;
            _spinX.Value = state.AngularVelocity.X;
            _spinY.Value = state.AngularVelocity.Y;
            AngVel.Value = state.AngularVelocity.Z;
        }

        internal override JoltLNBodyState3D ReadSimulationState() => ReadAuthoritativeState();
        internal override JoltLNBodyState3D ReadFollowerState() => Read(interpolated: true);

        private JoltLNBodyState3D Read(bool interpolated)
        {
            Quaternion rotation = interpolated
                ? new(_rotX.InterpolatedValue, _rotY.InterpolatedValue, _rotZ.InterpolatedValue, _rotW.InterpolatedValue)
                : new(_rotX.Value, _rotY.Value, _rotZ.Value, _rotW.Value);
            return new JoltLNBodyState3D(
                interpolated ? new(PosX.InterpolatedValue, PosY.InterpolatedValue, _posZ.InterpolatedValue)
                    : new(PosX.Value, PosY.Value, _posZ.Value),
                rotation.LengthSquared() > 0 ? rotation.Normalized() : Quaternion.Identity,
                new Vector3(VelX.Value, VelY.Value, _velZ.Value), new Vector3(_spinX.Value, _spinY.Value, AngVel.Value));
        }
    }
}
