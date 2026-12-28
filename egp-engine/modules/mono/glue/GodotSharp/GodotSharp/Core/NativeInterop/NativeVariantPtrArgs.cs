using System.Runtime.CompilerServices;

namespace Godot.NativeInterop
{
    // Our source generators will add trampolines methods that access variant arguments.
    // This struct makes that possible without having to enable `AllowUnsafeBlocks` in game projects.

    /// <summary>
    /// The arguments of a call from the engine, as native Variants. Source-generated trampolines read them without the game project enabling unsafe code.
    /// </summary>
    public unsafe ref struct NativeVariantPtrArgs
    {
        private GodotVariant** _args;
        private int _argc;

        internal NativeVariantPtrArgs(GodotVariant** args, int argc)
        {
            _args = args;
            _argc = argc;
        }

        /// <summary>
        /// Returns the number of arguments.
        /// </summary>
        public int Count
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _argc;
        }

        /// <summary>
        /// Returns a reference to the argument at <paramref name="index"/>; the index is not checked against <see cref="Count"/>.
        /// </summary>
        public ref GodotVariant this[int index]
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => ref *_args[index];
        }
    }
}
