namespace Godot.Bridge;

#nullable enable

/// <summary>
/// Identifies a signal by name and argument count.
/// </summary>
public readonly struct SignalKey
{
    /// <summary>
    /// The name of the signal.
    /// </summary>
    public StringName Name { get; init; }
    /// <summary>
    /// The number of arguments.
    /// </summary>
    public int ArgumentCount { get; init; } = 0;

    /// <summary>
    /// Creates the key for signal <paramref name="name"/> with <paramref name="argumentCount"/> arguments.
    /// </summary>
    public SignalKey(StringName name, int argumentCount)
    {
        Name = name;
        ArgumentCount = argumentCount;
    }
}
