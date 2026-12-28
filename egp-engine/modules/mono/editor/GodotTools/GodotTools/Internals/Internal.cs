using System;
using System.Diagnostics.CodeAnalysis;
using System.Runtime.CompilerServices;
using Godot;
using Godot.NativeInterop;
using Godot.SourceGenerators.Internal;
using GodotTools.IdeMessaging.Requests;

namespace GodotTools.Internals
{
    [GenerateUnmanagedCallbacks(typeof(InternalUnmanagedCallbacks))]
    internal static partial class Internal
    {
        public const string CSharpLanguageType = "CSharpScript";
        public const string CSharpLanguageExtension = ".cs";

        public static string FullExportTemplatesDir
        {
            get
            {
                IcallInternalFullExportTemplatesDir(out GodotString dest);
                using (dest)
                    return Marshaling.ConvertStringToManaged(dest);
            }
        }

        public static string SimplifyGodotPath(this string path) => Godot.StringExtensions.SimplifyPath(path);

        public static bool GodotIs32Bits() => IcallInternalGodotIs32Bits();

        public static bool GodotIsRealTDouble() => IcallInternalGodotIsRealTDouble();

        public static void GodotMainIteration() => IcallInternalGodotMainIteration();

        public static bool IsAssembliesReloadingNeeded() => IcallInternalIsAssembliesReloadingNeeded();

        public static void ReloadAssemblies() => IcallInternalReloadAssemblies();

        public static void EditorDebuggerNodeReloadScripts() => IcallInternalEditorDebuggerNodeReloadScripts();

        public static void EditorTranslationParserAddParser(EditorTranslationParserPlugin translationParserPlugin) =>
            IcallEditorTranslationParserAddParser(translationParserPlugin.NativeInstance);

        public static bool ScriptEditorEdit(Resource resource, int line, int col, bool grabFocus = true) =>
            IcallInternalScriptEditorEdit(resource.NativeInstance, line, col, grabFocus);

        public static void EditorNodeShowScriptScreen() => IcallInternalEditorNodeShowScriptScreen();

        public static void EditorRunPlay() => IcallInternalEditorRunPlay();

        public static void EditorRunStop() => IcallInternalEditorRunStop();

        public static void EditorPluginAddControlToEditorRunBar(Control control) =>
            IcallInternalEditorPluginAddControlToEditorRunBar(control.NativeInstance);

        public static void ScriptEditorDebuggerReloadScripts() =>
            IcallInternalScriptEditorDebuggerReloadScripts();

        public static string[] CodeCompletionRequest(CodeCompletionRequest.CompletionKind kind,
            string scriptFile)
        {
            using GodotString scriptFileIn = Marshaling.ConvertStringToNative(scriptFile);
            IcallInternalCodeCompletionRequest((int)kind, scriptFileIn, out GodotPackedStringArray res);
            using (res)
                return Marshaling.ConvertNativePackedStringArrayToSystemArray(res);
        }

        #region Internal

        private static bool _initialized = false;

        internal static unsafe void Initialize(IntPtr unmanagedCallbacks, int unmanagedCallbacksSize)
        {
            if (_initialized)
                throw new InvalidOperationException("Already initialized.");
            _initialized = true;

            if (unmanagedCallbacksSize != sizeof(InternalUnmanagedCallbacks))
                throw new ArgumentException("Unmanaged callbacks size mismatch.", nameof(unmanagedCallbacksSize));

            _unmanagedCallbacks = Unsafe.AsRef<InternalUnmanagedCallbacks>((void*)unmanagedCallbacks);
        }

        private partial struct InternalUnmanagedCallbacks
        {
        }

        /*
         * IMPORTANT:
         * The order of the methods defined in NativeFuncs must match the order
         * in the array defined at the bottom of 'editor/editor_internal_calls.cpp'.
         */

        public static partial void IcallGodotSharpDirsResMetadataDir(out GodotString dest);

        public static partial void IcallGodotSharpDirsMonoUserDir(out GodotString dest);

        public static partial void IcallGodotSharpDirsBuildLogsDirs(out GodotString dest);

        public static partial void IcallGodotSharpDirsDataEditorToolsDir(out GodotString dest);

        public static partial void IcallGodotSharpDirsCSharpProjectName(out GodotString dest);

        public static partial void IcallEditorProgressCreate(in GodotString task, in GodotString label,
            int amount, bool canCancel);

        public static partial void IcallEditorProgressDispose(in GodotString task);

        public static partial bool IcallEditorProgressStep(in GodotString task, in GodotString state,
            int step,
            bool forceRefresh);

        public static partial void IcallEditorTranslationParserAddParser(IntPtr translationParserPlugin);

        private static partial void IcallInternalFullExportTemplatesDir(out GodotString dest);

        private static partial bool IcallInternalGodotIs32Bits();

        private static partial bool IcallInternalGodotIsRealTDouble();

        private static partial void IcallInternalGodotMainIteration();

        private static partial bool IcallInternalIsAssembliesReloadingNeeded();

        private static partial void IcallInternalReloadAssemblies();

        private static partial void IcallInternalEditorDebuggerNodeReloadScripts();

        private static partial bool IcallInternalScriptEditorEdit(IntPtr resource, int line, int col,
            bool grabFocus);

        private static partial void IcallInternalEditorNodeShowScriptScreen();

        private static partial void IcallInternalEditorRunPlay();

        private static partial void IcallInternalEditorRunStop();

        private static partial void IcallInternalEditorPluginAddControlToEditorRunBar(IntPtr control);

        private static partial void IcallInternalScriptEditorDebuggerReloadScripts();

        private static partial void IcallInternalCodeCompletionRequest(int kind, in GodotString scriptFile,
            out GodotPackedStringArray res);

        public static partial float IcallGlobalsEditorScale();

        public static partial void IcallGlobalsGlobalDef(in GodotString setting, in GodotVariant defaultValue,
            bool restartIfChanged, out GodotVariant result);

        public static partial void IcallGlobalsEditorDef(in GodotString setting, in GodotVariant defaultValue,
            bool restartIfChanged, out GodotVariant result);

        public static partial void
            IcallGlobalsEditorDefShortcut(in GodotString setting, in GodotString name, Key keycode, GodotBool physical, out GodotVariant result);

        public static partial void
            IcallGlobalsEditorGetShortcut(in GodotString setting, out GodotVariant result);

        public static partial void
            IcallGlobalsEditorShortcutOverride(in GodotString setting, in GodotString feature, Key keycode, GodotBool physical);

        public static partial void IcallGlobalsTTR(in GodotString text, out GodotString dest);

        public static partial void IcallUtilsOSGetPlatformName(out GodotString dest);

        public static partial bool IcallUtilsOSUnixFileHasExecutableAccess(in GodotString filePath);

        #endregion
    }
}
