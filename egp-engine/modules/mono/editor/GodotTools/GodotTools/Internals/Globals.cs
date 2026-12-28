using Godot;
using Godot.NativeInterop;
using System.Runtime.CompilerServices;

namespace GodotTools.Internals
{
    public static class Globals
    {
        public static float EditorScale => Internal.IcallGlobalsEditorScale();

        public static Variant GlobalDef(string setting, Variant defaultValue, bool restartIfChanged = false)
        {
            using GodotString settingIn = Marshaling.ConvertStringToNative(setting);
            using GodotVariant defaultValueIn = defaultValue.CopyNativeVariant();
            Internal.IcallGlobalsGlobalDef(settingIn, defaultValueIn, restartIfChanged,
                out GodotVariant result);
            return Variant.CreateTakingOwnershipOfDisposableValue(result);
        }

        public static Variant EditorDef(string setting, Variant defaultValue, bool restartIfChanged = false)
        {
            using GodotString settingIn = Marshaling.ConvertStringToNative(setting);
            using GodotVariant defaultValueIn = defaultValue.CopyNativeVariant();
            Internal.IcallGlobalsEditorDef(settingIn, defaultValueIn, restartIfChanged,
                out GodotVariant result);
            return Variant.CreateTakingOwnershipOfDisposableValue(result);
        }

        public static Shortcut EditorDefShortcut(string setting, string name, Key keycode = Key.None, bool physical = false)
        {
            using GodotString settingIn = Marshaling.ConvertStringToNative(setting);
            using GodotString nameIn = Marshaling.ConvertStringToNative(name);
            Internal.IcallGlobalsEditorDefShortcut(settingIn, nameIn, keycode, physical.ToGodotBool(), out GodotVariant result);
            return (Shortcut)Variant.CreateTakingOwnershipOfDisposableValue(result);
        }

        public static Shortcut EditorGetShortcut(string setting)
        {
            using GodotString settingIn = Marshaling.ConvertStringToNative(setting);
            Internal.IcallGlobalsEditorGetShortcut(settingIn, out GodotVariant result);
            return (Shortcut)Variant.CreateTakingOwnershipOfDisposableValue(result);
        }

        public static void EditorShortcutOverride(string setting, string feature, Key keycode = Key.None, bool physical = false)
        {
            using GodotString settingIn = Marshaling.ConvertStringToNative(setting);
            using GodotString featureIn = Marshaling.ConvertStringToNative(feature);
            Internal.IcallGlobalsEditorShortcutOverride(settingIn, featureIn, keycode, physical.ToGodotBool());
        }

        public static string Ttr(this string text)
        {
            using GodotString textIn = Marshaling.ConvertStringToNative(text);
            Internal.IcallGlobalsTTR(textIn, out GodotString dest);
            using (dest)
                return Marshaling.ConvertStringToManaged(dest);
        }
    }
}
