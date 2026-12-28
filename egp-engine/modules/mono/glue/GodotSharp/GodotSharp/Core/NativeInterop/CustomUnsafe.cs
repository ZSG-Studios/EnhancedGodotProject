using System.Runtime.CompilerServices;

namespace Godot.NativeInterop;

// Ref structs are not allowed as generic type parameters, so we can't use Unsafe.AsPointer<T>/AsRef<T>.
// As a workaround we create our own overloads for our structs with some tricks under the hood.

/// <summary>
/// Non-generic pointer and reference conversions for each native interop struct, the counterparts of
/// <see cref="Unsafe.AsPointer{T}"/> and <see cref="Unsafe.AsRef{T}(void*)"/> for these types.
/// </summary>
public static class CustomUnsafe
{
    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotRef* AsPointer(ref GodotRef value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotRef* ReadOnlyRefAsPointer(in GodotRef value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotRef AsRef(GodotRef* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotRef AsRef(in GodotRef source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotVariantCallError* AsPointer(ref GodotVariantCallError value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotVariantCallError* ReadOnlyRefAsPointer(in GodotVariantCallError value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotVariantCallError AsRef(GodotVariantCallError* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotVariantCallError AsRef(in GodotVariantCallError source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotVariant* AsPointer(ref GodotVariant value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotVariant* ReadOnlyRefAsPointer(in GodotVariant value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotVariant AsRef(GodotVariant* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotVariant AsRef(in GodotVariant source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotString* AsPointer(ref GodotString value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotString* ReadOnlyRefAsPointer(in GodotString value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotString AsRef(GodotString* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotString AsRef(in GodotString source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotStringName* AsPointer(ref GodotStringName value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotStringName* ReadOnlyRefAsPointer(in GodotStringName value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotStringName AsRef(GodotStringName* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotStringName AsRef(in GodotStringName source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotNodePath* AsPointer(ref GodotNodePath value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotNodePath* ReadOnlyRefAsPointer(in GodotNodePath value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotNodePath AsRef(GodotNodePath* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotNodePath AsRef(in GodotNodePath source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotSignal* AsPointer(ref GodotSignal value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotSignal* ReadOnlyRefAsPointer(in GodotSignal value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotSignal AsRef(GodotSignal* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotSignal AsRef(in GodotSignal source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotCallable* AsPointer(ref GodotCallable value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotCallable* ReadOnlyRefAsPointer(in GodotCallable value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotCallable AsRef(GodotCallable* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotCallable AsRef(in GodotCallable source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotArray* AsPointer(ref GodotArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotArray* ReadOnlyRefAsPointer(in GodotArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotArray AsRef(GodotArray* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotArray AsRef(in GodotArray source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotDictionary* AsPointer(ref GodotDictionary value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotDictionary* ReadOnlyRefAsPointer(in GodotDictionary value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotDictionary AsRef(GodotDictionary* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotDictionary AsRef(in GodotDictionary source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedByteArray* AsPointer(ref GodotPackedByteArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedByteArray* ReadOnlyRefAsPointer(in GodotPackedByteArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedByteArray AsRef(GodotPackedByteArray* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedByteArray AsRef(in GodotPackedByteArray source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedInt32Array* AsPointer(ref GodotPackedInt32Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedInt32Array* ReadOnlyRefAsPointer(in GodotPackedInt32Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedInt32Array AsRef(GodotPackedInt32Array* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedInt32Array AsRef(in GodotPackedInt32Array source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedInt64Array* AsPointer(ref GodotPackedInt64Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedInt64Array* ReadOnlyRefAsPointer(in GodotPackedInt64Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedInt64Array AsRef(GodotPackedInt64Array* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedInt64Array AsRef(in GodotPackedInt64Array source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedFloat32Array* AsPointer(ref GodotPackedFloat32Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedFloat32Array* ReadOnlyRefAsPointer(in GodotPackedFloat32Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedFloat32Array AsRef(GodotPackedFloat32Array* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedFloat32Array AsRef(in GodotPackedFloat32Array source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedFloat64Array* AsPointer(ref GodotPackedFloat64Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedFloat64Array* ReadOnlyRefAsPointer(in GodotPackedFloat64Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedFloat64Array AsRef(GodotPackedFloat64Array* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedFloat64Array AsRef(in GodotPackedFloat64Array source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedStringArray* AsPointer(ref GodotPackedStringArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedStringArray* ReadOnlyRefAsPointer(in GodotPackedStringArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedStringArray AsRef(GodotPackedStringArray* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedStringArray AsRef(in GodotPackedStringArray source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedVector2Array* AsPointer(ref GodotPackedVector2Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedVector2Array* ReadOnlyRefAsPointer(in GodotPackedVector2Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedVector2Array AsRef(GodotPackedVector2Array* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedVector2Array AsRef(in GodotPackedVector2Array source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedVector3Array* AsPointer(ref GodotPackedVector3Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedVector3Array* ReadOnlyRefAsPointer(in GodotPackedVector3Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedVector3Array AsRef(GodotPackedVector3Array* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedVector3Array AsRef(in GodotPackedVector3Array source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedVector4Array* AsPointer(ref GodotPackedVector4Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedVector4Array* ReadOnlyRefAsPointer(in GodotPackedVector4Array value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedVector4Array AsRef(GodotPackedVector4Array* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedVector4Array AsRef(in GodotPackedVector4Array source)
        => ref *ReadOnlyRefAsPointer(in source);

    /// <summary>
    /// Returns a pointer to <paramref name="value"/>. The pointer is valid only while the value stays where it is (a local or pinned storage).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedColorArray* AsPointer(ref GodotPackedColorArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a pointer to the read-only <paramref name="value"/>. The pointer is valid only while the value stays where it is; the value must not be written through it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe GodotPackedColorArray* ReadOnlyRefAsPointer(in GodotPackedColorArray value)
        => value.GetUnsafeAddress();

    /// <summary>
    /// Returns a reference to the value <paramref name="source"/> points to.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedColorArray AsRef(GodotPackedColorArray* source)
        => ref *source;

    /// <summary>
    /// Returns a writable reference to the read-only <paramref name="source"/>; the caller must not write through it unless the storage is writable.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static unsafe ref GodotPackedColorArray AsRef(in GodotPackedColorArray source)
        => ref *ReadOnlyRefAsPointer(in source);
}
