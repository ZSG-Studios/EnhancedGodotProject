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
    public static GodotLiteNetLogger Instance { get; } = new();

    public bool EnableInfoLogs { get; set; } = true;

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

    public void Log(string log)
    {
        if (EnableInfoLogs)
        {
            GD.Print($"[LiteEntitySystem] {log}");
        }
    }

    public void LogWarning(string log)
    {
        GD.PushWarning($"[LiteEntitySystem] {log}");
    }

    public void LogError(string log)
    {
        GD.PushError($"[LiteEntitySystem] {log}");
    }
}
