using System;
using System.Diagnostics.CodeAnalysis;
using Godot.NativeInterop;

#nullable enable

namespace Godot
{
    /// <summary>
    /// StringNames are immutable strings designed for general-purpose representation of unique names.
    /// StringName ensures that only one instance of a given name exists (so two StringNames with the
    /// same value are the same object).
    /// Comparing them is much faster than with regular strings, because only the pointers are compared,
    /// not the whole strings.
    /// </summary>
    public sealed class StringName : IDisposable, IEquatable<StringName?>
    {
        internal GodotStringName.Movable NativeValue;

        private WeakReference<IDisposable>? _weakReferenceToSelf;

        /// <summary>
        /// Releases the native string name if <see cref="Dispose()"/> was not called.
        /// </summary>
        ~StringName()
        {
            Dispose(false);
        }

        /// <summary>
        /// Disposes of this <see cref="StringName"/>.
        /// </summary>
        public void Dispose()
        {
            Dispose(true);
            GC.SuppressFinalize(this);
        }

        /// <summary>
        /// Releases the native value. Called by <see cref="Dispose()"/> with <paramref name="disposing"/> <see langword="true"/> and by the finalizer with <see langword="false"/>; the native value is released either way.
        /// </summary>
        public void Dispose(bool disposing)
        {
            // Always dispose `NativeValue` even if disposing is true
            NativeValue.DangerousSelfRef.Dispose();

            if (_weakReferenceToSelf != null)
            {
                DisposablesTracker.UnregisterDisposable(_weakReferenceToSelf);
                _weakReferenceToSelf = null;
            }
        }

        private StringName(GodotStringName nativeValueToOwn)
        {
            NativeValue = (GodotStringName.Movable)nativeValueToOwn;
            _weakReferenceToSelf = DisposablesTracker.RegisterDisposable(this);
        }

        // Explicit name to make it very clear
        internal static StringName CreateTakingOwnershipOfDisposableValue(GodotStringName nativeValueToOwn)
            => new StringName(nativeValueToOwn);

        /// <summary>
        /// Constructs an empty <see cref="StringName"/>.
        /// </summary>
        public StringName()
        {
        }

        /// <summary>
        /// Constructs a <see cref="StringName"/> from the given <paramref name="name"/> string.
        /// </summary>
        /// <param name="name">String to construct the <see cref="StringName"/> from.</param>
        public StringName(string name)
        {
            if (!string.IsNullOrEmpty(name))
            {
                NativeValue = (GodotStringName.Movable)NativeFuncs.StringNameNewFromString(name);
                _weakReferenceToSelf = DisposablesTracker.RegisterDisposable(this);
            }
        }

        /// <summary>
        /// Converts a string to a <see cref="StringName"/>.
        /// </summary>
        /// <param name="from">The string to convert.</param>
        public static implicit operator StringName(string from) => new StringName(from);

        /// <summary>
        /// Converts a <see cref="StringName"/> to a string.
        /// </summary>
        /// <param name="from">The <see cref="StringName"/> to convert.</param>
        [return: NotNullIfNotNull("from")]
        public static implicit operator string?(StringName? from) => from?.ToString();

        /// <summary>
        /// Converts this <see cref="StringName"/> to a string.
        /// </summary>
        /// <returns>A string representation of this <see cref="StringName"/>.</returns>
        public override string ToString()
        {
            if (IsEmpty)
                return string.Empty;

            var src = (GodotStringName)NativeValue;
            NativeFuncs.StringNameAsString(out GodotString dest, src);
            using (dest)
                return Marshaling.ConvertStringToManaged(dest);
        }

        /// <summary>
        /// Check whether this <see cref="StringName"/> is empty.
        /// </summary>
        /// <returns>If the <see cref="StringName"/> is empty.</returns>
        public bool IsEmpty => NativeValue.DangerousSelfRef.IsEmpty;

        /// <summary>
        /// Returns whether both are <see langword="null"/> or refer to the same name.
        /// </summary>
        public static bool operator ==(StringName? left, StringName? right)
        {
            if (left is null)
                return right is null;
            return left.Equals(right);
        }

        /// <summary>
        /// Returns whether the two differ, as the opposite of <c>==</c>.
        /// </summary>
        public static bool operator !=(StringName? left, StringName? right)
        {
            return !(left == right);
        }

        /// <summary>
        /// Returns whether <paramref name="other"/> is not <see langword="null"/> and refers to the same name.
        /// </summary>
        public bool Equals([NotNullWhen(true)] StringName? other)
        {
            if (other is null)
                return false;
            return NativeValue.DangerousSelfRef == other.NativeValue.DangerousSelfRef;
        }

        /// <summary>
        /// Returns whether <paramref name="left"/> refers to the same name as the native <paramref name="right"/>; a <see langword="null"/> <paramref name="left"/> equals an empty native name.
        /// </summary>
        public static bool operator ==(StringName? left, in GodotStringName right)
        {
            if (left is null)
                return right.IsEmpty;
            return left.Equals(right);
        }

        /// <summary>
        /// Returns the opposite of <c>==</c>.
        /// </summary>
        public static bool operator !=(StringName? left, in GodotStringName right)
        {
            return !(left == right);
        }

        /// <summary>
        /// Returns whether the native <paramref name="left"/> refers to the same name as <paramref name="right"/>; an empty native name equals a <see langword="null"/> <paramref name="right"/>.
        /// </summary>
        public static bool operator ==(in GodotStringName left, StringName? right)
        {
            return right == left;
        }

        /// <summary>
        /// Returns the opposite of <c>==</c>.
        /// </summary>
        public static bool operator !=(in GodotStringName left, StringName? right)
        {
            return !(right == left);
        }

        /// <summary>
        /// Returns whether this refers to the same name as the native <paramref name="other"/>.
        /// </summary>
        public bool Equals(in GodotStringName other)
        {
            return NativeValue.DangerousSelfRef == other;
        }

        /// <summary>
        /// Returns whether <paramref name="obj"/> is a <see cref="StringName"/> that refers to the same name.
        /// </summary>
        public override bool Equals([NotNullWhen(true)] object? obj)
        {
            return ReferenceEquals(this, obj) || (obj is StringName other && Equals(other));
        }

        /// <summary>
        /// Returns a hash of the name, equal for equal names.
        /// </summary>
        public override int GetHashCode()
        {
            return NativeValue.DangerousSelfRef.GetHashCode();
        }
    }
}
