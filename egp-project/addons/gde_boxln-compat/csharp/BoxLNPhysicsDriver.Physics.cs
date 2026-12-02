using Godot;

#nullable enable

namespace Gde.BoxLN
{
    public partial class BoxLNPhysicsDriver
    {
        private GodotObject? _box3D;
        public bool Is3D => _box3D != null;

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

        private BoxLNPhysicsSpace Physics => new(Space, Api, _box3D);
        private object? CaptureSnapshot() => Physics.Capture();
        private bool RestoreSnapshot(object image) => Physics.Restore(image);
        private void StepSpace(float step) => Physics.Step(step);
        private BoxLNBodyState3D ReadBody(Rid body) => Physics.Read(body);
        private void SetTransform(Rid body, in BoxLNBodyState3D state) => Physics.SetTransform(body, state);
        private void WriteBody(Rid body, in BoxLNBodyState3D state) => Physics.Write(body, state);
    }

    // The network driver and ECS fixtures share the same snapshot and body-state operations.
    internal readonly struct BoxLNPhysicsSpace(Rid space, Box2DRollbackApi? box2D, GodotObject? box3D)
    {
        internal bool Is3D => box3D != null;

        internal object? Capture()
        {
            if (box3D != null)
            {
                using Variant image = box3D.Call("space_snapshot", space);
                return image.AsGodotObject();
            }
            byte[] bytes = box2D!.SpaceSnapshot(space);
            return bytes.Length == 0 ? null : bytes;
        }

        internal bool Restore(object image)
        {
            if (box3D != null)
            {
                using Variant restored = box3D.Call("space_restore", space, (GodotObject)image);
                return restored.AsBool();
            }
            return box2D!.SpaceRestore(space, (byte[])image);
        }

        internal void Step(float step)
        {
            if (box3D != null)
            {
                box3D.Call("space_step", space, step).Dispose();
            }
            else
            {
                box2D!.SpaceStep(space, step);
            }
        }

        internal BoxLNBodyState3D Read(Rid body)
        {
            if (Is3D)
            {
                PhysicsDirectBodyState3D state = PhysicsServer3D.BodyGetDirectState(body);
                return new BoxLNBodyState3D(state.Transform.Origin,
                    state.Transform.Basis.Orthonormalized().GetRotationQuaternion(), state.LinearVelocity, state.AngularVelocity);
            }
            PhysicsDirectBodyState2D state2D = PhysicsServer2D.BodyGetDirectState(body);
            Transform2D transform = state2D.Transform;
            Vector2 velocity = state2D.LinearVelocity;
            return BoxLNBodyState3D.From2D(new BoxLNBodyState2D
            {
                PosX = transform.Origin.X, PosY = transform.Origin.Y, Rotation = transform.Rotation,
                VelX = velocity.X, VelY = velocity.Y, AngVel = state2D.AngularVelocity,
            });
        }

        internal void SetTransform(Rid body, in BoxLNBodyState3D state)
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
                PhysicsServer2D.BodySetState(body, PhysicsServer2D.BodyState.Transform, state.Transform2D);
            }
        }

        internal void Write(Rid body, in BoxLNBodyState3D state)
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
