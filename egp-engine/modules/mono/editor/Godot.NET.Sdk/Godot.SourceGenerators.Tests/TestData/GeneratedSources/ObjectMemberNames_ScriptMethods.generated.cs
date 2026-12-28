using Godot;
using Godot.NativeInterop;

partial class ObjectMemberNames
{
    /// <summary>
    /// Cached StringNames for the methods contained in this class, for fast lookup.
    /// </summary>
    public new class MethodName : global::Godot.GodotObject.MethodName {
        /// <summary>
        /// Cached name for the 'Equals' method.
        /// </summary>
        public new static readonly global::Godot.StringName @Equals = "Equals";
        /// <summary>
        /// Cached name for the 'ToString' method.
        /// </summary>
        public new static readonly global::Godot.StringName @ToString = "ToString";
        /// <summary>
        /// Cached name for the 'GetHashCode' method.
        /// </summary>
        public new static readonly global::Godot.StringName @GetHashCode = "GetHashCode";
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
        methods.Add(new(name: MethodName.@Equals, returnVal: new(type: (global::Godot.Variant.Type)0, name: "", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false), flags: (global::Godot.MethodFlags)1, arguments: null, defaultArguments: null));
        methods.Add(new(name: MethodName.@ToString, returnVal: new(type: (global::Godot.Variant.Type)4, name: "", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false), flags: (global::Godot.MethodFlags)1, arguments: null, defaultArguments: null));
        methods.Add(new(name: MethodName.@GetHashCode, returnVal: new(type: (global::Godot.Variant.Type)2, name: "", hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)6, exported: false), flags: (global::Godot.MethodFlags)1, arguments: null, defaultArguments: null));
        return methods;
    }
    protected internal static partial class GodotInternal
    {
        public static void GetGodotMethodTrampolines(global::Godot.Bridge.MethodTrampolineCollector collector)
        {
            static GodotVariant trampoline_0_Equals(object godotObject, NativeVariantPtrArgs args, ref GodotVariantCallError callError)
            {
                if (args.Count != 0) {
                    callError = GodotVariantCallError.CreateInvalidArgumentCountError(expected: 0, provided: args.Count);
                    return default;
                }
                ((global::ObjectMemberNames)godotObject).@Equals();
                return default;
            }
            var aux_delegate_0_Equals = trampoline_0_Equals;
            collector.TryAdd(new(MethodName.@Equals, 0), new(aux_delegate_0_Equals.Method.MethodHandle.GetFunctionPointer(), isStatic: false));
            static GodotVariant trampoline_0_ToString(object godotObject, NativeVariantPtrArgs args, ref GodotVariantCallError callError)
            {
                if (args.Count != 0) {
                    callError = GodotVariantCallError.CreateInvalidArgumentCountError(expected: 0, provided: args.Count);
                    return default;
                }
                var callRet = ((global::ObjectMemberNames)godotObject).@ToString();
                return global::Godot.NativeInterop.VariantUtils.CreateFrom<string>(callRet);
            }
            var aux_delegate_0_ToString = trampoline_0_ToString;
            collector.TryAdd(new(MethodName.@ToString, 0), new(aux_delegate_0_ToString.Method.MethodHandle.GetFunctionPointer(), isStatic: false));
            static GodotVariant trampoline_0_GetHashCode(object godotObject, NativeVariantPtrArgs args, ref GodotVariantCallError callError)
            {
                if (args.Count != 0) {
                    callError = GodotVariantCallError.CreateInvalidArgumentCountError(expected: 0, provided: args.Count);
                    return default;
                }
                var callRet = ((global::ObjectMemberNames)godotObject).@GetHashCode();
                return global::Godot.NativeInterop.VariantUtils.CreateFrom<int>(callRet);
            }
            var aux_delegate_0_GetHashCode = trampoline_0_GetHashCode;
            collector.TryAdd(new(MethodName.@GetHashCode, 0), new(aux_delegate_0_GetHashCode.Method.MethodHandle.GetFunctionPointer(), isStatic: false));
        }
    }
}
