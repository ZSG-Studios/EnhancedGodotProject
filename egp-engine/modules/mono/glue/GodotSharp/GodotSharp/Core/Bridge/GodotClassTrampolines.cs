using System;

namespace Godot.Bridge;

#nullable enable

/// <summary>
/// Struct representing a method trampoline, containing a delegate to the trampoline function.
/// The trampoline is a <c>delegate* managed</c> with a signature equivalent to the following C# delegate:
/// <code>
/// delegate GodotVariant MethodTrampoline(object godotObject, NativeVariantPtrArgs args, ref GodotVariantCallError callError);
/// </code>
/// </summary>
public readonly struct MethodTrampoline
{
    /// <summary>
    /// Creates a method trampoline from <paramref name="trampolineDelegate"/>; <paramref name="isStatic"/> says whether the method is static.
    /// </summary>
    public unsafe MethodTrampoline(MethodTrampolineDelegate trampolineDelegate, bool isStatic)
    {
        TrampolineDelegate = trampolineDelegate;
        IsStatic = isStatic;
    }

    /// <summary>
    /// Creates a method trampoline from the function pointer <paramref name="trampolineDelegate"/>, which must have the trampoline signature; <paramref name="isStatic"/> says whether the method is static.
    /// </summary>
    public unsafe MethodTrampoline(IntPtr trampolineDelegate, bool isStatic)
    {
        TrampolineDelegate = (MethodTrampolineDelegate)trampolineDelegate;
        IsStatic = isStatic;
    }

    /// <summary>
    /// The trampoline function.
    /// </summary>
    public unsafe MethodTrampolineDelegate TrampolineDelegate { get; }

    /// <summary>
    /// Whether the method is static; a static method is called with a null object.
    /// </summary>
    public bool IsStatic { get; }
}

/// <summary>
/// Struct representing a property getter trampoline, containing a delegate to the trampoline function.
/// The trampoline is a <c>delegate* managed</c> with a signature equivalent to the following C# delegate:
/// <code>
/// delegate GodotVariant PropertyGetterTrampoline(object godotObject);
/// </code>
/// </summary>
public readonly struct PropertyGetterTrampoline
{
    /// <summary>
    /// Creates a property getter trampoline from <paramref name="trampolineDelegate"/>.
    /// </summary>
    public unsafe PropertyGetterTrampoline(PropertyGetterTrampolineDelegate trampolineDelegate)
        => TrampolineDelegate = trampolineDelegate;

    /// <summary>
    /// Creates a property getter trampoline from the function pointer <paramref name="trampolineDelegate"/>, which must have the trampoline signature.
    /// </summary>
    public unsafe PropertyGetterTrampoline(IntPtr trampolineDelegate)
        => TrampolineDelegate = (PropertyGetterTrampolineDelegate)trampolineDelegate;

    /// <summary>
    /// The trampoline function.
    /// </summary>
    public unsafe PropertyGetterTrampolineDelegate TrampolineDelegate { get; }
}

/// <summary>
/// Struct representing a property setter trampoline, containing a delegate to the trampoline function.
/// The trampoline is a <c>delegate* managed</c> with a signature equivalent to the following C# delegate:
/// <code>
/// delegate void PropertySetterTrampoline(object godotObject, in GodotVariant value);
/// </code>
/// </summary>
public readonly struct PropertySetterTrampoline
{
    /// <summary>
    /// Creates a property setter trampoline from <paramref name="trampolineDelegate"/>.
    /// </summary>
    public unsafe PropertySetterTrampoline(PropertySetterTrampolineDelegate trampolineDelegate)
        => TrampolineDelegate = trampolineDelegate;

    /// <summary>
    /// Creates a property setter trampoline from the function pointer <paramref name="trampolineDelegate"/>, which must have the trampoline signature.
    /// </summary>
    public unsafe PropertySetterTrampoline(IntPtr trampolineDelegate)
        => TrampolineDelegate = (PropertySetterTrampolineDelegate)trampolineDelegate;

    /// <summary>
    /// The trampoline function.
    /// </summary>
    public unsafe PropertySetterTrampolineDelegate TrampolineDelegate { get; }
}

/// <summary>
/// Struct representing a raise signal trampoline, containing a delegate to the trampoline function.
/// The trampoline is a <c>delegate* managed</c> with a signature equivalent to the following C# delegate:
/// <code>
/// delegate void RaiseSignalTrampoline(object godotObject, NativeVariantPtrArgs args);
/// </code>
/// </summary>
public readonly struct RaiseSignalTrampoline
{
    /// <summary>
    /// Creates a signal raiser trampoline from <paramref name="trampolineDelegate"/>.
    /// </summary>
    public unsafe RaiseSignalTrampoline(RaiseSignalTrampolineDelegate trampolineDelegate)
        => TrampolineDelegate = trampolineDelegate;

    /// <summary>
    /// Creates a signal raiser trampoline from the function pointer <paramref name="trampolineDelegate"/>, which must have the trampoline signature.
    /// </summary>
    public unsafe RaiseSignalTrampoline(IntPtr trampolineDelegate)
        => TrampolineDelegate = (RaiseSignalTrampolineDelegate)trampolineDelegate;

    /// <summary>
    /// The trampoline function.
    /// </summary>
    public unsafe RaiseSignalTrampolineDelegate TrampolineDelegate { get; }
}
