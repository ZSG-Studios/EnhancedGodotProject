using System.Collections.Generic;

namespace Godot.Bridge;

#nullable enable

/// <summary>
/// Describes a method or signal of a script class for the engine: name, return value, flags and arguments. Source-generated code builds these lists.
/// </summary>
public readonly struct MethodInfo
{
    /// <summary>
    /// The name of the method or signal.
    /// </summary>
    public StringName Name { get; init; }
    /// <summary>
    /// The return value; its <see cref="PropertyInfo.Type"/> is <see cref="Variant.Type.Nil"/> for none.
    /// </summary>
    public PropertyInfo ReturnVal { get; init; }
    /// <summary>
    /// The method flags, such as <see cref="MethodFlags.Static"/>.
    /// </summary>
    public MethodFlags Flags { get; init; }
    /// <summary>
    /// An identifier for the method; 0 by default.
    /// </summary>
    public int Id { get; init; } = 0;
    /// <summary>
    /// The arguments, in order, or <see langword="null"/> for none.
    /// </summary>
    public List<PropertyInfo>? Arguments { get; init; }
    /// <summary>
    /// The default values of the last arguments, in order, or <see langword="null"/> for none.
    /// </summary>
    public List<Variant>? DefaultArguments { get; init; }

    /// <summary>
    /// Creates a description of method <paramref name="name"/> with the given return value, flags, arguments and default arguments.
    /// </summary>
    public MethodInfo(StringName name, PropertyInfo returnVal, MethodFlags flags,
        List<PropertyInfo>? arguments, List<Variant>? defaultArguments)
    {
        Name = name;
        ReturnVal = returnVal;
        Flags = flags;
        Arguments = arguments;
        DefaultArguments = defaultArguments;
    }
}
