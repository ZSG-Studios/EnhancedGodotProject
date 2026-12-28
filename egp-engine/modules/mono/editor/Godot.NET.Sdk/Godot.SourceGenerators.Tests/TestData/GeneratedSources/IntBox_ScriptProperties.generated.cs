using Godot;
using Godot.NativeInterop;

partial class IntBox
{
    /// <summary>
    /// Cached StringNames for the properties and fields contained in this class, for fast lookup.
    /// </summary>
    public new class PropertyName : global::GenericBox<int>.PropertyName {
        /// <summary>
        /// Cached name for the 'Count' property.
        /// </summary>
        public static readonly global::Godot.StringName @Count = "Count";
    }
    protected internal new static partial class GodotInternal
    {
        public static void GetGodotPropertyTrampolines(global::Godot.Bridge.PropertyTrampolineCollector collector)
        {
            static GodotVariant trampoline_get_Count(object godotObject)
            {
                var ret = ((global::IntBox)godotObject).@Count;
                return global::Godot.NativeInterop.VariantUtils.CreateFrom<int>(ret);
            }
            static void trampoline_set_Count(object godotObject, in GodotVariant value)
            {
                ((global::IntBox)godotObject).@Count = global::Godot.NativeInterop.VariantUtils.ConvertTo<int>(value);
            }
            var aux_delegate_get_Count = trampoline_get_Count;
            var aux_delegate_set_Count = trampoline_set_Count;
            collector.TryAdd(PropertyName.@Count, new(aux_delegate_get_Count.Method.MethodHandle.GetFunctionPointer()), new(aux_delegate_set_Count.Method.MethodHandle.GetFunctionPointer()));
        }
    }
    /// <summary>
    /// Get the property information for all the properties declared in this class.
    /// This method is used by Godot to register the available properties in the editor.
    /// Do not call this method.
    /// </summary>
    [global::System.ComponentModel.EditorBrowsable(global::System.ComponentModel.EditorBrowsableState.Never)]
    internal static global::System.Collections.Generic.List<global::Godot.Bridge.PropertyInfo> GetGodotPropertyList()
    {
        var properties = new global::System.Collections.Generic.List<global::Godot.Bridge.PropertyInfo>();
        properties.Add(new(type: (global::Godot.Variant.Type)2, name: PropertyName.@Count, hint: (global::Godot.PropertyHint)0, hintString: "", usage: (global::Godot.PropertyUsageFlags)4096, exported: false));
        return properties;
    }
}
