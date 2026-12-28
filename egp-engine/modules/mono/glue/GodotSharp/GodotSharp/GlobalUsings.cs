#if REAL_T_IS_DOUBLE
global using real_t = System.Double;
#else
global using real_t = System.Single;
#endif

global using unsafe MethodTrampolineDelegate = delegate* managed<
    /* godotObject: */ object,
    /* args: */ Godot.NativeInterop.NativeVariantPtrArgs,
    /* callError: */ ref Godot.NativeInterop.GodotVariantCallError,
    /* return (value): */ Godot.NativeInterop.GodotVariant>;
global using unsafe PropertyGetterTrampolineDelegate = delegate* managed<
    /* godotObject: */ object,
    /* return (value): */ Godot.NativeInterop.GodotVariant>;
global using unsafe PropertySetterTrampolineDelegate = delegate* managed<
    /* godotObject: */ object,
    /* value: */ in Godot.NativeInterop.GodotVariant,
    /* return: */ void>;
global using unsafe RaiseSignalTrampolineDelegate = delegate* managed<
    /* godotObject: */ object,
    /* args: */ Godot.NativeInterop.NativeVariantPtrArgs,
    /* callError: */ ref Godot.NativeInterop.GodotVariantCallError,
    /* return */ void>;

global using unsafe TryAddMethodTrampolineDelegate = delegate* unmanaged<
    /* scriptPtr: */ System.IntPtr,
    /* name: */ Godot.NativeInterop.GodotStringName*,
    /* argCount: */ int,
    /* trampolineDelegate: */ void*,
    /* isStatic: */ Godot.NativeInterop.GodotBool,
    /* return */ void>;
global using unsafe TryAddPropertyTrampolineDelegate = delegate* unmanaged<
    /* scriptPtr: */ System.IntPtr,
    /* name: */ Godot.NativeInterop.GodotStringName*,
    /* getterTrampolineDelegate: */ void*,
    /* setterTrampolineDelegate: */ void*,
    /* return */ void>;
global using unsafe TryAddRaiseSignalTrampolineDelegate = delegate* unmanaged<
    /* scriptPtr: */ System.IntPtr,
    /* name: */ Godot.NativeInterop.GodotStringName*,
    /* argCount: */ int,
    /* trampolineDelegate: */ void*,
    /* return */ void>;
