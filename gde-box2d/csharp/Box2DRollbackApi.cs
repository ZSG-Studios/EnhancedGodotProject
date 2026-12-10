// C# wrapper for the rollback half of the gde_box2d GDExtension (Box2DPhysicsServer2D).
// The live server object is reached through the engine singleton, not ClassDB.Instantiate:
// a second instance would own a second, empty physics world.
#nullable enable

using Godot;
using System;

namespace Gde
{
    /// <summary>World snapshot and manual stepping on the live Box2D server, for client-side rollback.</summary>
    public sealed class Box2DRollbackApi : GdeObject
    {
        private Box2DRollbackApi(GodotObject native) : base(native) { }

        /// <summary>The live physics server, or null when the project's 2D physics engine is not Box2D.</summary>
        public static Box2DRollbackApi? GetInstance()
        {
            if (!Engine.HasSingleton("PhysicsServer2D"))
            {
                return null;
            }
            GodotObject native = Engine.GetSingleton("PhysicsServer2D");
            if (native == null || !native.HasMethod("space_snapshot"))
            {
                return null;
            }
            return new Box2DRollbackApi(native);
        }

        /// <summary>True when the running server exposes the rollback methods.</summary>
        public bool IsAvailable => Native.HasMethod("space_snapshot");

        /// <summary>
        /// Captures the whole simulation state of a space. Call between physics steps.
        /// Empty when the space is mid-step or the snapshot failed.
        /// </summary>
        public byte[] SpaceSnapshot(Rid space) => Call("space_snapshot", space).AsByteArray();

        /// <summary>
        /// Restores a space from <see cref="SpaceSnapshot"/>. Body, shape and joint ids stay valid.
        /// </summary>
        public bool SpaceRestore(Rid space, byte[] image) => Call("space_restore", space, image).AsBool();

        /// <summary>Advances a space by one fixed step outside the engine's physics loop, for resimulation.</summary>
        public void SpaceStep(Rid space, float step) => Call("space_step", space, step);
    }
}
