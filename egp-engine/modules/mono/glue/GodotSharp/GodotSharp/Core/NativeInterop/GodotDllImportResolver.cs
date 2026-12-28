using System;
using System.Reflection;
using System.Runtime.InteropServices;

#nullable enable

namespace Godot.NativeInterop
{
    /// <summary>
    /// Resolves P/Invoke imports of the <c>__Internal</c> library to the engine executable, so bindings can call functions it exports.
    /// </summary>
    public class GodotDllImportResolver
    {
        private IntPtr _internalHandle;

        /// <summary>
        /// Creates a resolver; on Linux, <paramref name="internalHandle"/> is the handle of the engine module returned for <c>__Internal</c>.
        /// </summary>
        public GodotDllImportResolver(IntPtr internalHandle)
        {
            _internalHandle = internalHandle;
        }

        /// <summary>
        /// Returns the engine module handle when <paramref name="libraryName"/> is <c>__Internal</c> (on Windows the handle of the executable, on Linux the handle given at construction); otherwise <see cref="IntPtr.Zero"/>, so the default resolution runs. <paramref name="assembly"/> and <paramref name="searchPath"/> are not used.
        /// </summary>
        public IntPtr OnResolveDllImport(string libraryName, Assembly assembly, DllImportSearchPath? searchPath)
        {
            if (libraryName == "__Internal")
            {
                if (RuntimeInformation.IsOSPlatform(OSPlatform.Windows))
                {
                    return Win32.GetModuleHandle(IntPtr.Zero);
                }
                else if (RuntimeInformation.IsOSPlatform(OSPlatform.Linux))
                {
                    return _internalHandle;
                }
            }

            return IntPtr.Zero;
        }

        private static class Win32
        {
            private const string SystemLibrary = "Kernel32.dll";

            [DllImport(SystemLibrary)]
            public static extern IntPtr GetModuleHandle(IntPtr lpModuleName);
        }
    }
}
