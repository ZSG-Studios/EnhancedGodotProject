namespace Godot.Bridge;

/// <summary>
/// Configures whether assembly reloading support is on: it switches the tracking that lets script assembly load contexts unload (see <see cref="CustomGCHandle"/> and <see cref="ScriptManagerBridge"/>). It does not decide whether a context is collectible; GodotPlugins does that when it loads the project.
/// </summary>
public static class AlcReloadCfg
{
    private static bool _configured;

    /// <summary>
    /// Enables or disables assembly reloading. Only the first call has an effect; GodotPlugins calls it at startup, enabled in the editor.
    /// </summary>
    public static void Configure(bool alcReloadEnabled)
    {
        if (_configured)
            return;

        _configured = true;

        IsAlcReloadingEnabled = alcReloadEnabled;
    }

    internal static bool IsAlcReloadingEnabled;
}
