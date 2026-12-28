using Godot;
using Godot.NativeInterop;

partial class Methods
{
    /// <summary>
    /// Cached StringNames for the methods contained in this class, for fast lookup.
    /// </summary>
    public new class MethodName : global::Godot.GodotObject.MethodName {
        /// <summary>
        /// Cached name for the 'MethodWithOverload' method.
        /// </summary>
        public static readonly global::Godot.StringName @MethodWithOverload = "MethodWithOverload";
    }
    /// <summary>
    /// Get the method information for all the methods declared in this class.
    /// This method is used by Godot to register the available methods in the editor.
    /// Do not call this method.
    /// </summary>
    [global::System.ComponentModel.EditorBrowsable(global::System.ComponentModel.EditorBrowsableState.Never)]
    internal static global::System.Collections.Generic.List<global::Godot.Bridge.MethodInfo> GetGodotMethodList()
    {
        var methods = new global::System.Collections.Generic.List<global::Godot.Bridge.MethodInfo>(3);
        methods.Add(new(name: MethodName.@MethodWithOverload, returnVal: new(type: (global::Godot.Variant.Type)0, name: "", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false), flags: (global::Godot.MethodFlags)1, arguments: null, defaultArguments: null));
        methods.Add(new(name: MethodName.@MethodWithOverload, returnVal: new(type: (global::Godot.Variant.Type)0, name: "", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false), flags: (global::Godot.MethodFlags)1, arguments: new() { new(type: (global::Godot.Variant.Type)2, name: "a", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false),  }, defaultArguments: null));
        methods.Add(new(name: MethodName.@MethodWithOverload, returnVal: new(type: (global::Godot.Variant.Type)0, name: "", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false), flags: (global::Godot.MethodFlags)1, arguments: new() { new(type: (global::Godot.Variant.Type)2, name: "a", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false), new(type: (global::Godot.Variant.Type)2, name: "b", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false),  }, defaultArguments: null));
        return methods;
    }
    protected internal static partial class GodotInternal
    {
        public static void GetGodotMethodTrampolines(global::Godot.Bridge.MethodTrampolineCollector collector)
        {
            static GodotVariant trampoline_0_MethodWithOverload(object godotObject, NativeVariantPtrArgs args, ref GodotVariantCallError callError)
            {
                if (args.Count != 0) {
                    callError = GodotVariantCallError.CreateInvalidArgumentCountError(expected: 0, provided: args.Count);
                    return default;
                }
                ((global::Methods)godotObject).@MethodWithOverload();
                return default;
            }
            var aux_delegate_0_MethodWithOverload = trampoline_0_MethodWithOverload;
            collector.TryAdd(new(MethodName.@MethodWithOverload, 0), new(aux_delegate_0_MethodWithOverload.Method.MethodHandle.GetFunctionPointer(), isStatic: false));
            static GodotVariant trampoline_1_MethodWithOverload(object godotObject, NativeVariantPtrArgs args, ref GodotVariantCallError callError)
            {
                if (args.Count != 1) {
                    callError = GodotVariantCallError.CreateInvalidArgumentCountError(expected: 1, provided: args.Count);
                    return default;
                }
                ((global::Methods)godotObject).@MethodWithOverload(global::Godot.NativeInterop.VariantUtils.ConvertTo<int>(args[0]));
                return default;
            }
            var aux_delegate_1_MethodWithOverload = trampoline_1_MethodWithOverload;
            collector.TryAdd(new(MethodName.@MethodWithOverload, 1), new(aux_delegate_1_MethodWithOverload.Method.MethodHandle.GetFunctionPointer(), isStatic: false));
            static GodotVariant trampoline_2_MethodWithOverload(object godotObject, NativeVariantPtrArgs args, ref GodotVariantCallError callError)
            {
                if (args.Count != 2) {
                    callError = GodotVariantCallError.CreateInvalidArgumentCountError(expected: 2, provided: args.Count);
                    return default;
                }
                ((global::Methods)godotObject).@MethodWithOverload(global::Godot.NativeInterop.VariantUtils.ConvertTo<int>(args[0]), global::Godot.NativeInterop.VariantUtils.ConvertTo<int>(args[1]));
                return default;
            }
            var aux_delegate_2_MethodWithOverload = trampoline_2_MethodWithOverload;
            collector.TryAdd(new(MethodName.@MethodWithOverload, 2), new(aux_delegate_2_MethodWithOverload.Method.MethodHandle.GetFunctionPointer(), isStatic: false));
        }
    }
}
