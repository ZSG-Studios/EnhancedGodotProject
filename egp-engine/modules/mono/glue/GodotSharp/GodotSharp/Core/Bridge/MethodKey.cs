namespace Godot.Bridge;

#nullable enable

/// <summary>
/// Identifies a method by name and argument count, for overload lookup.
/// </summary>
public readonly struct MethodKey
{
    /// <summary>
    /// The name of the method.
    /// </summary>
    public StringName Name { get; init; }
    /// <summary>
    /// The number of arguments.
    /// </summary>
    public int ArgumentCount { get; init; } = 0;

    /// <summary>
    /// Creates the key for method <paramref name="name"/> with <paramref name="argumentCount"/> arguments.
    /// </summary>
    public MethodKey(StringName name, int argumentCount)
    {
        Name = name;
        ArgumentCount = argumentCount;
    }
}
