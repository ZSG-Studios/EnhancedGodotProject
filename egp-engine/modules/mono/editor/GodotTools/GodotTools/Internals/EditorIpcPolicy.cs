using System;

namespace GodotTools.Internals
{
    internal static class EditorIpcPolicy
    {
        // Match the native process policy without adding an API/interop surface.
        // Only the exact opt-in value disables editor-owned IPC.
        internal static bool IsDisabled { get; } =
            Environment.GetEnvironmentVariable("GODOT_EDITOR_NO_IPC") == "1";
    }
}
