using System;
using System.Runtime.CompilerServices;
using Godot.NativeInterop;

namespace Godot;

#nullable enable

/// <summary>
/// A value of any type Godot's Variant can hold: <see langword="null"/>, a number, a string, a math type, an object,
/// a collection and the other types of <see cref="Type"/>. It owns a native Godot Variant; dispose it to release
/// that value early, otherwise it is released when the Variant is garbage collected.
/// </summary>
public partial struct Variant : IDisposable
{
    internal GodotVariant.Movable NativeVar;
    private object? _obj;
    private Disposer? _disposer;

    private sealed class Disposer : IDisposable
    {
        private GodotVariant.Movable _native;

        private WeakReference<IDisposable>? _weakReferenceToSelf;

        public Disposer(in GodotVariant.Movable nativeVar)
        {
            _native = nativeVar;
            _weakReferenceToSelf = DisposablesTracker.RegisterDisposable(this);
        }

        ~Disposer()
        {
            Dispose(false);
        }

        public void Dispose()
        {
            Dispose(true);
            GC.SuppressFinalize(this);
        }

        private void Dispose(bool disposing)
        {
            _native.DangerousSelfRef.Dispose();

            if (_weakReferenceToSelf != null)
            {
                DisposablesTracker.UnregisterDisposable(_weakReferenceToSelf);
            }
        }
    }

    private Variant(in GodotVariant nativeVar)
    {
        NativeVar = (GodotVariant.Movable)nativeVar;
        _obj = null;

        _disposer = nativeVar.Type switch
        {
            Type.Nil or
            Type.Bool or
            Type.Int or
            Type.Float or
            Type.Vector2 or
            Type.Vector2I or
            Type.Rect2 or
            Type.Rect2I or
            Type.Vector3 or
            Type.Vector3I or
            Type.Vector4 or
            Type.Vector4I or
            Type.Plane or
            Type.Quaternion or
            Type.Color or
            Type.Rid => null,
            _ => new Disposer(NativeVar),
        };
    }

    /// <summary>
    /// Creates a <see cref="Variant"/> that takes ownership of <paramref name="nativeValueToOwn"/>: the new
    /// Variant disposes it, so the caller must not dispose or use it afterwards.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    // Explicit name to make it very clear
    public static Variant CreateTakingOwnershipOfDisposableValue(in GodotVariant nativeValueToOwn) =>
        new(nativeValueToOwn);

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a copy of <paramref name="nativeValueToOwn"/>, which stays owned
    /// by the caller.
    /// </summary>
    // Explicit name to make it very clear
    public static Variant CreateCopyingBorrowed(in GodotVariant nativeValueToOwn) =>
        new(NativeFuncs.VariantNewCopy(nativeValueToOwn));

    /// <summary>
    /// Constructs a new <see cref="Godot.NativeInterop.GodotVariant"/> from this instance.
    /// The caller is responsible of disposing the new instance to avoid memory leaks.
    /// </summary>
    public GodotVariant CopyNativeVariant() =>
        NativeFuncs.VariantNewCopy((GodotVariant)NativeVar);

    /// <summary>
    /// Releases the native value this <see cref="Variant"/> holds and leaves it as <see cref="Type.Nil"/>.
    /// </summary>
    public void Dispose()
    {
        _disposer?.Dispose();
        NativeVar = default;
        _obj = null;
    }

    // TODO: Consider renaming Variant.Type to VariantType and this property to Type. VariantType would also avoid ambiguity with System.Type.
    /// <summary>
    /// The type of the value this <see cref="Variant"/> holds.
    /// </summary>
    public Type VariantType => NativeVar.DangerousSelfRef.Type;

    /// <summary>
    /// Returns the text form of the value; the same as <see cref="AsString"/>.
    /// </summary>
    /// <returns>The text form of the value.</returns>
    public override string ToString() => AsString();

    /// <summary>
    /// The value as a boxed .NET object of the matching C# type (for example <see langword="long"/> for
    /// <see cref="Type.Int"/>, <see cref="Collections.Array"/> for <see cref="Type.Array"/>), or
    /// <see langword="null"/> for <see cref="Type.Nil"/>. It is converted once and then cached.
    /// </summary>
    public object? Obj =>
        _obj ??= NativeVar.DangerousSelfRef.Type switch
        {
            Type.Bool => AsBool(),
            Type.Int => AsInt64(),
            Type.Float => AsDouble(),
            Type.String => AsString(),
            Type.Vector2 => AsVector2(),
            Type.Vector2I => AsVector2I(),
            Type.Rect2 => AsRect2(),
            Type.Rect2I => AsRect2I(),
            Type.Vector3 => AsVector3(),
            Type.Vector3I => AsVector3I(),
            Type.Transform2D => AsTransform2D(),
            Type.Vector4 => AsVector4(),
            Type.Vector4I => AsVector4I(),
            Type.Plane => AsPlane(),
            Type.Quaternion => AsQuaternion(),
            Type.Aabb => AsAabb(),
            Type.Basis => AsBasis(),
            Type.Transform3D => AsTransform3D(),
            Type.Projection => AsProjection(),
            Type.Color => AsColor(),
            Type.StringName => AsStringName(),
            Type.NodePath => AsNodePath(),
            Type.Rid => AsRid(),
            Type.Object => AsGodotObject(),
            Type.Callable => AsCallable(),
            Type.Signal => AsSignal(),
            Type.Dictionary => AsGodotDictionary(),
            Type.Array => AsGodotArray(),
            Type.PackedByteArray => AsByteArray(),
            Type.PackedInt32Array => AsInt32Array(),
            Type.PackedInt64Array => AsInt64Array(),
            Type.PackedFloat32Array => AsFloat32Array(),
            Type.PackedFloat64Array => AsFloat64Array(),
            Type.PackedStringArray => AsStringArray(),
            Type.PackedVector2Array => AsVector2Array(),
            Type.PackedVector3Array => AsVector3Array(),
            Type.PackedVector4Array => AsVector4Array(),
            Type.PackedColorArray => AsColorArray(),
            Type.Nil => null,
            Type.Max or _ =>
                throw new InvalidOperationException($"Invalid Variant type: {NativeVar.DangerousSelfRef.Type}"),
        };

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    /// <typeparam name="T">A type Variant can hold.</typeparam>
    /// <param name="from">The value to hold.</param>
    /// <returns>The new Variant.</returns>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant From<[MustBeVariant] T>(in T from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFrom(from));

    /// <summary>
    /// Converts this <see cref="Variant"/> to <typeparamref name="T"/>, as the matching <c>As*</c> method does.
    /// </summary>
    /// <typeparam name="T">A type Variant can hold.</typeparam>
    /// <returns>The converted value.</returns>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public T As<[MustBeVariant] T>() =>
        VariantUtils.ConvertTo<T>(NativeVar.DangerousSelfRef);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see langword="bool"/>. A value of another type is converted by Godot's Variant rules: it is <see langword="true"/> when the value is not the default value of its type.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public bool AsBool() =>
        VariantUtils.ConvertToBool((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>char</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>char</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public char AsChar() =>
        (char)VariantUtils.ConvertToUInt16((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>sbyte</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>sbyte</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public sbyte AsSByte() =>
        VariantUtils.ConvertToInt8((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>short</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>short</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public short AsInt16() =>
        VariantUtils.ConvertToInt16((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>int</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>int</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public int AsInt32() =>
        VariantUtils.ConvertToInt32((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>long</c>. A value of another type is converted by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public long AsInt64() =>
        VariantUtils.ConvertToInt64((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>byte</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>byte</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public byte AsByte() =>
        VariantUtils.ConvertToUInt8((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>ushort</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>ushort</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public ushort AsUInt16() =>
        VariantUtils.ConvertToUInt16((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>uint</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>uint</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public uint AsUInt32() =>
        VariantUtils.ConvertToUInt32((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>ulong</c>. A value of another type is converted to a 64-bit integer by Godot's Variant rules (a <see langword="float"/> is truncated, a <see langword="bool"/> becomes 0 or 1, a value with no conversion gives 0), then converted to <c>ulong</c>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public ulong AsUInt64() =>
        VariantUtils.ConvertToUInt64((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>float</c>. A value of another type is converted by Godot's Variant rules (an integer or <see langword="bool"/> becomes its numeric value, a value with no conversion gives 0).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public float AsSingle() =>
        VariantUtils.ConvertToFloat32((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <c>double</c>. A value of another type is converted by Godot's Variant rules (an integer or <see langword="bool"/> becomes its numeric value, a value with no conversion gives 0).
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public double AsDouble() =>
        VariantUtils.ConvertToFloat64((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see langword="string"/>. A <see cref="Type.Nil"/> value gives an empty string; a value of another type gives its text form, as Godot's <c>str()</c> does.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public string AsString() =>
        VariantUtils.ConvertToString((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Vector2"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Vector2"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector2 AsVector2() =>
        VariantUtils.ConvertToVector2((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Vector2I"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Vector2I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector2I AsVector2I() =>
        VariantUtils.ConvertToVector2I((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Rect2"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Rect2"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Rect2 AsRect2() =>
        VariantUtils.ConvertToRect2((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Rect2I"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Rect2I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Rect2I AsRect2I() =>
        VariantUtils.ConvertToRect2I((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Transform2D"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Transform2D"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Transform2D AsTransform2D() =>
        VariantUtils.ConvertToTransform2D((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Vector3"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Vector3"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector3 AsVector3() =>
        VariantUtils.ConvertToVector3((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Vector3I"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Vector3I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector3I AsVector3I() =>
        VariantUtils.ConvertToVector3I((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Basis"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Basis"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Basis AsBasis() =>
        VariantUtils.ConvertToBasis((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Quaternion"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Quaternion"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Quaternion AsQuaternion() =>
        VariantUtils.ConvertToQuaternion((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Transform3D"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Transform3D"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Transform3D AsTransform3D() =>
        VariantUtils.ConvertToTransform3D((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Vector4"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Vector4"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector4 AsVector4() =>
        VariantUtils.ConvertToVector4((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Vector4I"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Vector4I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector4I AsVector4I() =>
        VariantUtils.ConvertToVector4I((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Projection"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Projection"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Projection AsProjection() =>
        VariantUtils.ConvertToProjection((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Aabb"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Aabb"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Aabb AsAabb() =>
        VariantUtils.ConvertToAabb((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Color"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Color"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Color AsColor() =>
        VariantUtils.ConvertToColor((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Plane"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Plane"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Plane AsPlane() =>
        VariantUtils.ConvertToPlane((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Callable"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Callable"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Callable AsCallable() =>
        VariantUtils.ConvertToCallable((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Signal"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Signal"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Signal AsSignal() =>
        VariantUtils.ConvertToSignal((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>byte[]</c>, copying the elements of a <c>PackedByteArray</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public byte[] AsByteArray() =>
        VariantUtils.ConvertAsPackedByteArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>int[]</c>, copying the elements of a <c>PackedInt32Array</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public int[] AsInt32Array() =>
        VariantUtils.ConvertAsPackedInt32ArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>long[]</c>, copying the elements of a <c>PackedInt64Array</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public long[] AsInt64Array() =>
        VariantUtils.ConvertAsPackedInt64ArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>float[]</c>, copying the elements of a <c>PackedFloat32Array</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public float[] AsFloat32Array() =>
        VariantUtils.ConvertAsPackedFloat32ArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>double[]</c>, copying the elements of a <c>PackedFloat64Array</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public double[] AsFloat64Array() =>
        VariantUtils.ConvertAsPackedFloat64ArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>string[]</c>, copying the elements of a <c>PackedStringArray</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public string[] AsStringArray() =>
        VariantUtils.ConvertAsPackedStringArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>Vector2[]</c>, copying the elements of a <c>PackedVector2Array</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector2[] AsVector2Array() =>
        VariantUtils.ConvertAsPackedVector2ArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>Vector3[]</c>, copying the elements of a <c>PackedVector3Array</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector3[] AsVector3Array() =>
        VariantUtils.ConvertAsPackedVector3ArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>Vector4[]</c>, copying the elements of a <c>PackedVector4Array</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Vector4[] AsVector4Array() =>
        VariantUtils.ConvertAsPackedVector4ArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to a new <c>Color[]</c>, copying the elements of a <c>PackedColorArray</c>. Another array type is converted by Godot's Variant rules; a value with no conversion gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Color[] AsColorArray() =>
        VariantUtils.ConvertAsPackedColorArrayToSystemArray((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/>, which holds a Godot <see cref="Collections.Array"/> of objects, to a new array of <typeparamref name="T"/>. A packed array is converted through an array of its elements; any other value that is not an array gives an empty array.
    /// </summary>
    /// <typeparam name="T">The type of the array elements.</typeparam>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public T[] AsGodotObjectArray<T>()
        where T : GodotObject =>
        VariantUtils.ConvertToSystemArrayOfGodotObject<T>((GodotVariant)NativeVar);

    /// <summary>
    /// Returns the Godot dictionary this <see cref="Variant"/> holds, as <see cref="Collections.Dictionary{TKey, TValue}"/>. Godot dictionaries are shared by reference: the result and the Variant refer to the same dictionary. A value that is not a dictionary gives a new empty dictionary.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Collections.Dictionary<TKey, TValue> AsGodotDictionary<[MustBeVariant] TKey, [MustBeVariant] TValue>() =>
        VariantUtils.ConvertToDictionary<TKey, TValue>((GodotVariant)NativeVar);

    /// <summary>
    /// Returns the Godot array this <see cref="Variant"/> holds, as <see cref="Collections.Array{T}"/>. Godot arrays are shared by reference: the result and the Variant refer to the same array. A packed array gives a new array with its elements; any other value that is not an array gives a new empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Collections.Array<T> AsGodotArray<[MustBeVariant] T>() =>
        VariantUtils.ConvertToArray<T>((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/>, which holds a Godot <see cref="Collections.Array"/>, to a new <c>StringName[]</c> with a copy of its elements. A packed array is converted through an array of its elements; any other value that is not an array gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public StringName[] AsSystemArrayOfStringName() =>
        VariantUtils.ConvertToSystemArrayOfStringName((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/>, which holds a Godot <see cref="Collections.Array"/>, to a new <c>NodePath[]</c> with a copy of its elements. A packed array is converted through an array of its elements; any other value that is not an array gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public NodePath[] AsSystemArrayOfNodePath() =>
        VariantUtils.ConvertToSystemArrayOfNodePath((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/>, which holds a Godot <see cref="Collections.Array"/>, to a new <c>Rid[]</c> with a copy of its elements. A packed array is converted through an array of its elements; any other value that is not an array gives an empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Rid[] AsSystemArrayOfRid() =>
        VariantUtils.ConvertToSystemArrayOfRid((GodotVariant)NativeVar);

    /// <summary>
    /// Returns the <see cref="GodotObject"/> this <see cref="Variant"/> holds, or <see langword="null"/> if it holds no object or a freed one.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public GodotObject AsGodotObject() =>
        VariantUtils.ConvertToGodotObject((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="StringName"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="StringName"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public StringName AsStringName() =>
        VariantUtils.ConvertToStringName((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="NodePath"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="NodePath"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public NodePath AsNodePath() =>
        VariantUtils.ConvertToNodePath((GodotVariant)NativeVar);

    /// <summary>
    /// Converts this <see cref="Variant"/> to <see cref="Rid"/>. A value of another type is converted by Godot's Variant rules where a conversion exists; otherwise the result is the default value of <see cref="Rid"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Rid AsRid() =>
        VariantUtils.ConvertToRid((GodotVariant)NativeVar);

    /// <summary>
    /// Returns the Godot dictionary this <see cref="Variant"/> holds, as <see cref="Collections.Dictionary"/>. Godot dictionaries are shared by reference: the result and the Variant refer to the same dictionary. A value that is not a dictionary gives a new empty dictionary.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Collections.Dictionary AsGodotDictionary() =>
        VariantUtils.ConvertToDictionary((GodotVariant)NativeVar);

    /// <summary>
    /// Returns the Godot array this <see cref="Variant"/> holds, as <see cref="Collections.Array"/>. Godot arrays are shared by reference: the result and the Variant refer to the same array. A packed array gives a new array with its elements; any other value that is not an array gives a new empty array.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public Collections.Array AsGodotArray() =>
        VariantUtils.ConvertToArray((GodotVariant)NativeVar);

    // Explicit conversion operators to supported types

    /// <summary>
    /// Converts <paramref name="from"/> to <see langword="bool"/>; the same as <see cref="AsBool"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator bool(Variant from) => from.AsBool();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>char</c>; the same as <see cref="AsChar"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator char(Variant from) => from.AsChar();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>sbyte</c>; the same as <see cref="AsSByte"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator sbyte(Variant from) => from.AsSByte();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>short</c>; the same as <see cref="AsInt16"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator short(Variant from) => from.AsInt16();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>int</c>; the same as <see cref="AsInt32"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator int(Variant from) => from.AsInt32();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>long</c>; the same as <see cref="AsInt64"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator long(Variant from) => from.AsInt64();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>byte</c>; the same as <see cref="AsByte"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator byte(Variant from) => from.AsByte();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>ushort</c>; the same as <see cref="AsUInt16"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator ushort(Variant from) => from.AsUInt16();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>uint</c>; the same as <see cref="AsUInt32"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator uint(Variant from) => from.AsUInt32();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>ulong</c>; the same as <see cref="AsUInt64"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator ulong(Variant from) => from.AsUInt64();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>float</c>; the same as <see cref="AsSingle"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator float(Variant from) => from.AsSingle();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>double</c>; the same as <see cref="AsDouble"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator double(Variant from) => from.AsDouble();

    /// <summary>
    /// Converts <paramref name="from"/> to <see langword="string"/>; the same as <see cref="AsString"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator string(Variant from) => from.AsString();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Vector2"/>; the same as <see cref="AsVector2"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector2(Variant from) => from.AsVector2();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Vector2I"/>; the same as <see cref="AsVector2I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector2I(Variant from) => from.AsVector2I();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Rect2"/>; the same as <see cref="AsRect2"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Rect2(Variant from) => from.AsRect2();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Rect2I"/>; the same as <see cref="AsRect2I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Rect2I(Variant from) => from.AsRect2I();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Transform2D"/>; the same as <see cref="AsTransform2D"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Transform2D(Variant from) => from.AsTransform2D();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Vector3"/>; the same as <see cref="AsVector3"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector3(Variant from) => from.AsVector3();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Vector3I"/>; the same as <see cref="AsVector3I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector3I(Variant from) => from.AsVector3I();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Basis"/>; the same as <see cref="AsBasis"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Basis(Variant from) => from.AsBasis();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Quaternion"/>; the same as <see cref="AsQuaternion"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Quaternion(Variant from) => from.AsQuaternion();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Transform3D"/>; the same as <see cref="AsTransform3D"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Transform3D(Variant from) => from.AsTransform3D();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Vector4"/>; the same as <see cref="AsVector4"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector4(Variant from) => from.AsVector4();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Vector4I"/>; the same as <see cref="AsVector4I"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector4I(Variant from) => from.AsVector4I();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Projection"/>; the same as <see cref="AsProjection"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Projection(Variant from) => from.AsProjection();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Aabb"/>; the same as <see cref="AsAabb"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Aabb(Variant from) => from.AsAabb();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Color"/>; the same as <see cref="AsColor"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Color(Variant from) => from.AsColor();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Plane"/>; the same as <see cref="AsPlane"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Plane(Variant from) => from.AsPlane();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Callable"/>; the same as <see cref="AsCallable"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Callable(Variant from) => from.AsCallable();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Signal"/>; the same as <see cref="AsSignal"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Signal(Variant from) => from.AsSignal();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>byte[]</c>; the same as <see cref="AsByteArray"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator byte[](Variant from) => from.AsByteArray();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>int[]</c>; the same as <see cref="AsInt32Array"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator int[](Variant from) => from.AsInt32Array();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>long[]</c>; the same as <see cref="AsInt64Array"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator long[](Variant from) => from.AsInt64Array();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>float[]</c>; the same as <see cref="AsFloat32Array"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator float[](Variant from) => from.AsFloat32Array();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>double[]</c>; the same as <see cref="AsFloat64Array"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator double[](Variant from) => from.AsFloat64Array();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>string[]</c>; the same as <see cref="AsStringArray"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator string[](Variant from) => from.AsStringArray();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>Vector2[]</c>; the same as <see cref="AsVector2Array"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector2[](Variant from) => from.AsVector2Array();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>Vector3[]</c>; the same as <see cref="AsVector3Array"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector3[](Variant from) => from.AsVector3Array();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>Vector4[]</c>; the same as <see cref="AsVector4Array"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Vector4[](Variant from) => from.AsVector4Array();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>Color[]</c>; the same as <see cref="AsColorArray"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Color[](Variant from) => from.AsColorArray();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>StringName[]</c>; the same as <see cref="AsSystemArrayOfStringName"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator StringName[](Variant from) => from.AsSystemArrayOfStringName();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>NodePath[]</c>; the same as <see cref="AsSystemArrayOfNodePath"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator NodePath[](Variant from) => from.AsSystemArrayOfNodePath();

    /// <summary>
    /// Converts <paramref name="from"/> to <c>Rid[]</c>; the same as <see cref="AsSystemArrayOfRid"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Rid[](Variant from) => from.AsSystemArrayOfRid();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="GodotObject"/>; the same as <see cref="AsGodotObject"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator GodotObject(Variant from) => from.AsGodotObject();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="StringName"/>; the same as <see cref="AsStringName"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator StringName(Variant from) => from.AsStringName();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="NodePath"/>; the same as <see cref="AsNodePath"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator NodePath(Variant from) => from.AsNodePath();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Rid"/>; the same as <see cref="AsRid"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Rid(Variant from) => from.AsRid();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Collections.Dictionary"/>; the same as <see cref="AsGodotDictionary()"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Collections.Dictionary(Variant from) => from.AsGodotDictionary();

    /// <summary>
    /// Converts <paramref name="from"/> to <see cref="Collections.Array"/>; the same as <see cref="AsGodotArray()"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static explicit operator Collections.Array(Variant from) => from.AsGodotArray();

    // While we provide implicit conversion operators, normal methods are still needed for
    // casts that are not done implicitly (e.g.: raw array to Span, enum to integer, etc).

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(bool from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(char from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(sbyte from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(short from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(int from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(long from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(byte from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(ushort from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(uint from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(ulong from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Float"/> holding <paramref name="from"/> as a 64-bit floating-point number.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(float from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> of type <see cref="Type.Float"/> holding <paramref name="from"/> as a 64-bit floating-point number.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(double from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(string from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Vector2 from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Vector2I from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Rect2 from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Rect2I from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Transform2D from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Vector3 from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Vector3I from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Basis from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Quaternion from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Transform3D from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Vector4 from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Vector4I from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Projection from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Aabb from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Color from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Plane from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Callable from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Signal from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedByteArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<byte> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedInt32Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<int> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedInt64Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<long> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedFloat32Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<float> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedFloat64Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<double> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedStringArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<string> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedVector2Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<Vector2> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedVector3Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<Vector3> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedVector4Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<Vector4> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a <c>PackedColorArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<Color> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(GodotObject[] from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>. The Variant refers to the same dictionary; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom<[MustBeVariant] TKey, [MustBeVariant] TValue>(Collections.Dictionary<TKey, TValue> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromDictionary(from));

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>. The Variant refers to the same array; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom<[MustBeVariant] T>(Collections.Array<T> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromArray(from));

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<StringName> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<NodePath> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Span<Rid> from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>. The Variant refers to the same object; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(GodotObject from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(StringName from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(NodePath from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Rid from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>. The Variant refers to the same dictionary; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Collections.Dictionary from) => from;

    /// <summary>
    /// Creates a <see cref="Variant"/> holding <paramref name="from"/>. The Variant refers to the same array; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static Variant CreateFrom(Collections.Array from) => from;

    // Implicit conversion operators

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(bool from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromBool(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(char from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(sbyte from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(short from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(int from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(long from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(byte from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(ushort from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(uint from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Int"/> holding <paramref name="from"/> as a 64-bit integer.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(ulong from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromInt(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Float"/> holding <paramref name="from"/> as a 64-bit floating-point number.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(float from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromFloat(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant of type <see cref="Type.Float"/> holding <paramref name="from"/> as a 64-bit floating-point number.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(double from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromFloat(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(string from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromString(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector2 from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromVector2(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector2I from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromVector2I(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Rect2 from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromRect2(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Rect2I from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromRect2I(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Transform2D from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromTransform2D(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector3 from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromVector3(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector3I from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromVector3I(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Basis from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromBasis(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Quaternion from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromQuaternion(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Transform3D from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromTransform3D(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector4 from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromVector4(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector4I from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromVector4I(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Projection from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromProjection(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Aabb from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromAabb(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Color from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromColor(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Plane from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPlane(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Callable from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromCallable(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Signal from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromSignal(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedByteArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(byte[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedInt32Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(int[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedInt64Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(long[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedFloat32Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(float[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedFloat64Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(double[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedStringArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(string[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedVector2Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector2[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedVector3Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector3[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedVector4Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Vector4[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedColorArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Color[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(GodotObject[] from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromSystemArrayOfGodotObject(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(StringName[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(NodePath[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Rid[] from) =>
        (Variant)from.AsSpan();

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedByteArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<byte> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedByteArray(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedInt32Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<int> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedInt32Array(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedInt64Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<long> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedInt64Array(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedFloat32Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<float> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedFloat32Array(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedFloat64Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<double> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedFloat64Array(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedStringArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<string> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedStringArray(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedVector2Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<Vector2> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedVector2Array(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedVector3Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<Vector3> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedVector3Array(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedVector4Array</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<Vector4> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedVector4Array(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a <c>PackedColorArray</c> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<Color> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromPackedColorArray(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<StringName> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromSystemArrayOfStringName(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<NodePath> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromSystemArrayOfNodePath(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding a Godot <see cref="Collections.Array"/> with a copy of the elements of <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Span<Rid> from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromSystemArrayOfRid(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>. The Variant refers to the same object; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(GodotObject from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromGodotObject(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(StringName from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromStringName(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(NodePath from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromNodePath(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Rid from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromRid(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>. The Variant refers to the same dictionary; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Collections.Dictionary from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromDictionary(from));

    /// <summary>
    /// Implicitly converts <paramref name="from"/> to a <see cref="Variant"/>. The result is a Variant holding <paramref name="from"/>. The Variant refers to the same array; it does not copy it.
    /// </summary>
    [MethodImpl(MethodImplOptions.AggressiveInlining)]
    public static implicit operator Variant(Collections.Array from) =>
        CreateTakingOwnershipOfDisposableValue(VariantUtils.CreateFromArray(from));
}
