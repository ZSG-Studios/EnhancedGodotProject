using Godot;

#nullable enable

namespace Gde.JoltLN
{
    public partial class JoltLNPhysicsDriver
    {
        public bool Is3D => Api?.Is3D ?? false;

        // The mode enums have the same values in Godot's two physics servers.
        private int StaticMode => Is3D ? (int)PhysicsServer3D.BodyMode.Static : (int)PhysicsServer2D.BodyMode.Static;
        private int KinematicMode => Is3D ? (int)PhysicsServer3D.BodyMode.Kinematic : (int)PhysicsServer2D.BodyMode.Kinematic;

        private bool IsSpaceActive() => Is3D ? PhysicsServer3D.SpaceIsActive(Space) : PhysicsServer2D.SpaceIsActive(Space);

        private void SetSpaceActive(bool active)
        {
            if (Is3D)
            {
                PhysicsServer3D.SpaceSetActive(Space, active);
            }
            else
            {
                PhysicsServer2D.SpaceSetActive(Space, active);
            }
        }

        internal void ValidateBody(Rid body)
        {
            if (Session == null || !body.IsValid ||
                (Is3D ? PhysicsServer3D.BodyGetSpace(body) : PhysicsServer2D.BodyGetSpace(body)) != Space)
            {
                throw new System.ArgumentException("Put the body in the driver's bound space before registering it.", nameof(body));
            }
        }

        internal int ReadMode(Rid body) => Is3D ? (int)PhysicsServer3D.BodyGetMode(body) : (int)PhysicsServer2D.BodyGetMode(body);

        private void SetMode(Rid body, int mode)
        {
            if (Is3D)
            {
                PhysicsServer3D.BodySetMode(body, (PhysicsServer3D.BodyMode)mode);
            }
            else
            {
                PhysicsServer2D.BodySetMode(body, (PhysicsServer2D.BodyMode)mode);
            }
        }

        private JoltLNPhysicsSpace Physics => new(Space, Api);
        private JoltLNBodyState3D ReadBody(Rid body) => Physics.Read(body);
        private void SetTransform(Rid body, in JoltLNBodyState3D state) => Physics.SetTransform(body, state);
        private void WriteBody(Rid body, in JoltLNBodyState3D state) => Physics.Write(body, state);
    }

    // The network driver and ECS fixtures share the same snapshot and body-state operations.
    internal readonly struct JoltLNPhysicsSpace(Rid space, JoltLNRollbackApi api)
    {
        internal bool Is3D => api.Is3D;

        internal byte[]? Capture()
        {
            byte[] image = api.SpaceSnapshot(space);
            return image.Length == 0 ? null : image;
        }

        internal bool Restore(byte[] image) => api.SpaceRestore(space, image);

        internal void Step(float step)
        {
            if (!api.SpaceStep(space, step))
            {
                throw new System.InvalidOperationException("Jolt Physics refused the session step.");
            }
        }

        internal JoltLNBodyState3D Read(Rid body)
        {
            if (Is3D)
            {
                PhysicsDirectBodyState3D state = PhysicsServer3D.BodyGetDirectState(body);
                return new JoltLNBodyState3D(state.Transform.Origin,
                    state.Transform.Basis.Orthonormalized().GetRotationQuaternion(), state.LinearVelocity, state.AngularVelocity);
            }
            PhysicsDirectBodyState2D state2D = PhysicsServer2D.BodyGetDirectState(body);
            Transform2D transform = state2D.Transform;
            Vector2 velocity = state2D.LinearVelocity;
            return JoltLNBodyState3D.From2D(new JoltLNBodyState2D
            {
                PosX = transform.Origin.X, PosY = transform.Origin.Y, Rotation = transform.Rotation,
                VelX = velocity.X, VelY = velocity.Y, AngVel = state2D.AngularVelocity,
            });
        }

        internal void SetTransform(Rid body, in JoltLNBodyState3D state)
        {
            if (Is3D)
            {
                Transform3D pose = state.Transform;
                Transform3D current = PhysicsServer3D.BodyGetDirectState(body).Transform;
                pose.Basis = pose.Basis.ScaledLocal(current.Basis.Scale);
                PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.Transform, pose);
            }
            else
            {
                Transform2D current = PhysicsServer2D.BodyGetDirectState(body).Transform;
                Transform2D pose = state.Transform2D;
                PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform,
                    new Transform2D(pose.Rotation, current.Scale, current.Skew, pose.Origin));
            }
        }

        internal void Write(Rid body, in JoltLNBodyState3D state)
        {
            SetTransform(body, state);
            if (Is3D)
            {
                PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.LinearVelocity, state.LinearVelocity);
                PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.AngularVelocity, state.AngularVelocity);
                PhysicsServer3D.BodySetState(body, PhysicsServer3D.BodyState.Sleeping, false);
            }
            else
            {
                PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.LinearVelocity,
                    new Vector2(state.LinearVelocity.X, state.LinearVelocity.Y));
                PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.AngularVelocity, state.AngularVelocity.Z);
                PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Sleeping, false);
            }
        }
    }
}
