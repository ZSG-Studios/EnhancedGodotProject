using System;
using Godot;
using LiteEntitySystem;
using LiteNetLib;

namespace GodotLiteNet;

/// <summary>
/// Routes LiteNetLib and LiteEntitySystem log output into Godot's logging system.
/// </summary>
public sealed class GodotLiteNetLogger : INetLogger, ILogger
{
    /// <summary>The shared logger that <see cref="GodotLiteNetBootstrap"/> installs for both libraries.</summary>
    public static GodotLiteNetLogger Instance { get; } = new();

    /// <summary>Whether informational messages are printed. Warnings and errors are always reported. On by default.</summary>
    public bool EnableInfoLogs { get; set; } = true;

    /// <summary>
    /// Writes a LiteNetLib message: errors with <see cref="GD.PushError(string)"/>, warnings with
    /// <see cref="GD.PushWarning(string)"/>, and anything else with <see cref="GD.Print(string)"/> when
    /// <see cref="EnableInfoLogs"/> is on. Each line is prefixed with <c>[LiteNetLib]</c>.
    /// </summary>
    /// <param name="level">The LiteNetLib severity.</param>
    /// <param name="str">The message, or a composite format string when <paramref name="args"/> is not empty.</param>
    /// <param name="args">Values for the format items in <paramref name="str"/>.</param>
    public void WriteNet(NetLogLevel level, string str, params object[] args)
    {
        string message = args is { Length: > 0 } ? string.Format(str, args) : str;
        switch (level)
        {
            case NetLogLevel.Error:
                GD.PushError($"[LiteNetLib] {message}");
                break;
            case NetLogLevel.Warning:
                GD.PushWarning($"[LiteNetLib] {message}");
                break;
            default:
                if (EnableInfoLogs)
                {
                    GD.Print($"[LiteNetLib] {message}");
                }
                break;
        }
    }

    /// <summary>Prints a LiteEntitySystem message, prefixed with <c>[LiteEntitySystem]</c>, when <see cref="EnableInfoLogs"/> is on.</summary>
    /// <param name="log">The message.</param>
    public void Log(string log)
    {
        if (EnableInfoLogs)
        {
            GD.Print($"[LiteEntitySystem] {log}");
        }
    }

    /// <summary>Reports a LiteEntitySystem warning with <see cref="GD.PushWarning(string)"/>, prefixed with <c>[LiteEntitySystem]</c>.</summary>
    /// <param name="log">The warning.</param>
    public void LogWarning(string log)
    {
        GD.PushWarning($"[LiteEntitySystem] {log}");
    }

    /// <summary>Reports a LiteEntitySystem error with <see cref="GD.PushError(string)"/>, prefixed with <c>[LiteEntitySystem]</c>.</summary>
    /// <param name="log">The error.</param>
    public void LogError(string log)
    {
        GD.PushError($"[LiteEntitySystem] {log}");
    }
}
