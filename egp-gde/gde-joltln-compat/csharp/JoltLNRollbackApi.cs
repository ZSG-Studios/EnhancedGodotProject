using Godot;

#nullable enable

namespace Gde.JoltLN
{
    /// <summary>Manual stepping and local snapshots for the running Jolt Physics server.</summary>
    public sealed class JoltLNRollbackApi
    {
        private readonly GodotObject _server;
        public bool Is3D { get; }

        private JoltLNRollbackApi(GodotObject server, bool is3D)
        {
            _server = server;
            Is3D = is3D;
        }

        /// <summary>Gets the live server for the given dimension, when it runs on the main thread.</summary>
        public static JoltLNRollbackApi? GetInstance(bool is3D = false)
        {
            string singleton = is3D ? "JoltPhysicsServer3D" : "JoltPhysicsServer2D";
            string threadingSetting = is3D ? "physics/3d/run_on_separate_thread" : "physics/2d/run_on_separate_thread";
            using Variant threaded = ProjectSettings.GetSettingWithOverride(threadingSetting);
            if (threaded.AsBool() || !Engine.HasSingleton(singleton))
            {
                return null;
            }
            var api = new JoltLNRollbackApi(Engine.GetSingleton(singleton), is3D);
            return api.IsAvailable ? api : null;
        }

        /// <summary>Whether the native server exposes the Jolt rollback API.</summary>
        public bool IsAvailable => GodotObject.IsInstanceValid(_server) &&
            _server.HasMethod("space_snapshot") && _server.HasMethod("space_restore") && _server.HasMethod("space_step");

        /// <summary>Captures a local, space-specific snapshot. Empty when Jolt refuses the capture.</summary>
        public byte[] SpaceSnapshot(Rid space)
        {
            using Variant snapshot = _server.Call("space_snapshot", space);
            return snapshot.AsByteArray();
        }

        /// <summary>Restores a snapshot in its original space when the topology still matches.</summary>
        public bool SpaceRestore(Rid space, byte[] snapshot)
        {
            using Variant bytes = snapshot;
            using Variant restored = _server.Call("space_restore", space, bytes);
            return restored.AsBool();
        }

        /// <summary>Runs one full Jolt tick, including callbacks, between automatic physics steps.</summary>
        public bool SpaceStep(Rid space, float step)
        {
            using Variant stepped = _server.Call("space_step", space, step);
            return stepped.AsBool();
        }
    }
}
