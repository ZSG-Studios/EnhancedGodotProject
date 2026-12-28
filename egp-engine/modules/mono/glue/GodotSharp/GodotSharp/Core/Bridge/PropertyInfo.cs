namespace Godot.Bridge;

#nullable enable

/// <summary>
/// Describes a property, argument or return value for the engine: type, name, hint and usage.
/// </summary>
public readonly struct PropertyInfo
{
    /// <summary>
    /// The Variant type.
    /// </summary>
    public Variant.Type Type { get; init; }
    /// <summary>
    /// The name.
    /// </summary>
    public StringName Name { get; init; }
    /// <summary>
    /// The editor hint.
    /// </summary>
    public PropertyHint Hint { get; init; }
    /// <summary>
    /// The hint string; its meaning depends on <see cref="Hint"/>.
    /// </summary>
    public string HintString { get; init; }
    /// <summary>
    /// The usage flags.
    /// </summary>
    public PropertyUsageFlags Usage { get; init; }
    /// <summary>
    /// For an object type, the class name it must have; otherwise <see langword="null"/>.
    /// </summary>
    public StringName? ClassName { get; init; }
    /// <summary>
    /// Whether the property is exported to the editor.
    /// </summary>
    public bool Exported { get; init; }

    /// <summary>
    /// Creates a description with no class name.
    /// </summary>
    public PropertyInfo(Variant.Type type, StringName name, PropertyHint hint, string hintString,
        PropertyUsageFlags usage, bool exported)
        : this(type, name, hint, hintString, usage, className: null, exported) { }

    /// <summary>
    /// Creates a description with every field, including the required class name <paramref name="className"/>.
    /// </summary>
    public PropertyInfo(Variant.Type type, StringName name, PropertyHint hint, string hintString,
        PropertyUsageFlags usage, StringName? className, bool exported)
    {
        Type = type;
        Name = name;
        Hint = hint;
        HintString = hintString;
        Usage = usage;
        ClassName = className;
        Exported = exported;
    }
}
