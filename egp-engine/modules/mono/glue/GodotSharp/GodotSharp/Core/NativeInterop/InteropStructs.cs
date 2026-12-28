using System;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;

namespace Godot.NativeInterop
{
    // NOTES:
    // ref structs cannot implement interfaces, but they still work in `using` directives if they declare Dispose()

    /// <summary>
    /// Conversions between <see langword="bool"/> and <see cref="GodotBool"/>.
    /// </summary>
    public static class GodotBoolExtensions
    {
        /// <summary>
        /// Converts a <see langword="bool"/> to a <see cref="GodotBool"/>.
        /// </summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static unsafe GodotBool ToGodotBool(this bool @bool)
        {
            return *(GodotBool*)&@bool;
        }

        /// <summary>
        /// Converts a <see cref="GodotBool"/> to a <see langword="bool"/>.
        /// </summary>
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        public static unsafe bool ToBool(this GodotBool godotBool)
        {
            return *(bool*)&godotBool;
        }
    }

    // Apparently a struct with a byte is not blittable? It crashes when calling a UnmanagedCallersOnly function ptr.
    /// <summary>
    /// A one-byte boolean with the layout of the engine's <c>bool</c>, for interop.
    /// </summary>
    public enum GodotBool : byte
    {
        /// <summary>
        /// True (1).
        /// </summary>
        True = 1,
        /// <summary>
        /// False (0).
        /// </summary>
        False = 0
    }

    /// <summary>
    /// The memory layout of the engine's native Ref, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotRef
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotRef* GetUnsafeAddress()
            => (GodotRef*)Unsafe.AsPointer(ref Unsafe.AsRef(in _reference));

        private IntPtr _reference;

        /// <summary>
        /// Releases the native Ref if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public void Dispose()
        {
            if (_reference == IntPtr.Zero)
                return;
            NativeFuncs.RefDestroy(ref this);
            _reference = IntPtr.Zero;
        }

        /// <summary>
        /// The native pointer of the referenced object, or <see cref="IntPtr.Zero"/>.
        /// </summary>
        public readonly IntPtr Reference
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _reference;
        }

        /// <summary>
        /// Whether the Ref holds no object.
        /// </summary>
        public readonly bool IsNull
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _reference == IntPtr.Zero;
        }
    }

    /// <summary>
    /// The error codes of a native Variant call (<c>Callable::CallError::Error</c>).
    /// </summary>
    public enum GodotVariantCallErrorCode
    {
        /// <summary>
        /// The call succeeded.
        /// </summary>
        CallOk = 0,
        /// <summary>
        /// The method does not exist.
        /// </summary>
        CallErrorInvalidMethod,
        /// <summary>
        /// An argument has the wrong type; see Argument and Expected.
        /// </summary>
        CallErrorInvalidArgument,
        /// <summary>
        /// More arguments were passed than the method takes; Expected holds the maximum.
        /// </summary>
        CallErrorTooManyArguments,
        /// <summary>
        /// Fewer arguments were passed than the method needs; Expected holds the minimum.
        /// </summary>
        CallErrorTooFewArguments,
        /// <summary>
        /// The call was made on a null instance.
        /// </summary>
        CallErrorInstanceIsNull,
        /// <summary>
        /// A non-const method was called on a read-only instance.
        /// </summary>
        CallErrorMethodNotConst,
    }

    /// <summary>
    /// The result of a native Variant call (<c>Callable::CallError</c>): an error code and, for argument errors, which argument and the expected type.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotVariantCallError
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotVariantCallError* GetUnsafeAddress()
            => (GodotVariantCallError*)Unsafe.AsPointer(ref Unsafe.AsRef(in error));

        private GodotVariantCallErrorCode error;
        private int argument;
        private int expected;

        /// <summary>
        /// The error code.
        /// </summary>
        public GodotVariantCallErrorCode Error
        {
            readonly get => error;
            set => error = value;
        }

        /// <summary>
        /// For <see cref="GodotVariantCallErrorCode.CallErrorInvalidArgument"/>, the index of the wrong argument.
        /// </summary>
        public int Argument
        {
            readonly get => argument;
            set => argument = value;
        }

        /// <summary>
        /// For an invalid argument, the expected type. For an argument-count error, native calls store the expected number of arguments here.
        /// </summary>
        public Godot.Variant.Type Expected
        {
            readonly get => (Godot.Variant.Type)expected;
            set => expected = (int)value;
        }

        /// <summary>
        /// Creates the error for a call that got <paramref name="provided"/> arguments instead of <paramref name="expected"/>: too few or too many arguments.
        /// </summary>
        public static GodotVariantCallError CreateInvalidArgumentCountError(int expected, int provided)
        {
            return new GodotVariantCallError
            {
                error = provided < expected
                    ? GodotVariantCallErrorCode.CallErrorTooFewArguments
                    : GodotVariantCallErrorCode.CallErrorTooManyArguments
            };
        }
    }

    /// <summary>
    /// The information about a C# script type that the engine reads when it loads the script.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotCSharpTypeInfo
    {
        private GodotString _className;
        private GodotStringName _nativeBaseName;
        private GodotString _iconPath;
        private GodotBool _isTool;
        private GodotBool _isGlobalClass;
        private GodotBool _isAbstract;
        private GodotBool _isConstructedGenericType;
        private GodotBool _isGenericTypeDefinition;

        /// <summary>
        /// The name of the class, as the script reports it.
        /// </summary>
        public GodotString ClassName
        {
            readonly get => _className;
            set => _className = value;
        }

        /// <summary>
        /// The name of the engine class the script extends.
        /// </summary>
        public GodotStringName NativeBaseName
        {
            readonly get => _nativeBaseName;
            set => _nativeBaseName = value;
        }

        /// <summary>
        /// The path of the icon set with <c>[Icon]</c>, or empty.
        /// </summary>
        public GodotString IconPath
        {
            readonly get => _iconPath;
            set => _iconPath = value;
        }

        /// <summary>
        /// Whether the class has <c>[Tool]</c> and runs in the editor.
        /// </summary>
        public GodotBool IsTool
        {
            readonly get => _isTool;
            set => _isTool = value;
        }

        /// <summary>
        /// Whether the class has <c>[GlobalClass]</c> and is registered by name.
        /// </summary>
        public GodotBool IsGlobalClass
        {
            readonly get => _isGlobalClass;
            set => _isGlobalClass = value;
        }

        /// <summary>
        /// Whether the class is abstract.
        /// </summary>
        public GodotBool IsAbstract
        {
            readonly get => _isAbstract;
            set => _isAbstract = value;
        }

        /// <summary>
        /// Whether the type is a constructed generic type.
        /// </summary>
        public GodotBool IsConstructedGenericType
        {
            readonly get => _isConstructedGenericType;
            set => _isConstructedGenericType = value;
        }

        /// <summary>
        /// Whether the type is a generic type definition.
        /// </summary>
        public GodotBool IsGenericTypeDefinition
        {
            readonly get => _isGenericTypeDefinition;
            set => _isGenericTypeDefinition = value;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native Variant, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential, Pack = 8)]
    public ref struct GodotVariant
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotVariant* GetUnsafeAddress()
            => (GodotVariant*)Unsafe.AsPointer(ref Unsafe.AsRef(in _typeField));

        // Variant.Type is generated as an enum of type long, so we can't use for the field as it must only take 32-bits.
        // The native enum actually has no fixed underlying type, so it is only at least 6 bits long.
        private int _typeField;

        // There's padding here

        private GodotVariantData _data;

        [StructLayout(LayoutKind.Explicit)]
        private unsafe ref struct GodotVariantData
        {
            [FieldOffset(0)] public GodotBool _bool;
            [FieldOffset(0)] public long _int;
            [FieldOffset(0)] public double _float;
            [FieldOffset(0)] public Transform2D* _transform2d;
            [FieldOffset(0)] public Aabb* _aabb;
            [FieldOffset(0)] public Basis* _basis;
            [FieldOffset(0)] public Transform3D* _transform3d;
            [FieldOffset(0)] public Projection* _projection;
            [FieldOffset(0)] private GodotVariantDataMem _mem;

            // The following fields are not in the C++ union, but this is how they're stored in _mem.
            [FieldOffset(0)] public GodotStringName _m_string_name;
            [FieldOffset(0)] public GodotString _m_string;
            [FieldOffset(0)] public Vector4 _m_vector4;
            [FieldOffset(0)] public Vector4I _m_vector4i;
            [FieldOffset(0)] public Vector3 _m_vector3;
            [FieldOffset(0)] public Vector3I _m_vector3i;
            [FieldOffset(0)] public Vector2 _m_vector2;
            [FieldOffset(0)] public Vector2I _m_vector2i;
            [FieldOffset(0)] public Rect2 _m_rect2;
            [FieldOffset(0)] public Rect2I _m_rect2i;
            [FieldOffset(0)] public Plane _m_plane;
            [FieldOffset(0)] public Quaternion _m_quaternion;
            [FieldOffset(0)] public Color _m_color;
            [FieldOffset(0)] public GodotNodePath _m_node_path;
            [FieldOffset(0)] public Rid _m_rid;
            [FieldOffset(0)] public GodotVariantObjData _m_obj_data;
            [FieldOffset(0)] public GodotCallable _m_callable;
            [FieldOffset(0)] public GodotSignal _m_signal;
            [FieldOffset(0)] public GodotDictionary _m_dictionary;
            [FieldOffset(0)] public GodotArray _m_array;

            [StructLayout(LayoutKind.Sequential)]
            public struct GodotVariantObjData
            {
                public ulong id;
                public IntPtr obj;
            }

            [StructLayout(LayoutKind.Sequential)]
            public struct GodotVariantDataMem
            {
                private real_t _mem0;
                private real_t _mem1;
                private real_t _mem2;
                private real_t _mem3;
            }
        }

        /// <summary>
        /// The type of the stored value; it selects which of the other members is valid.
        /// </summary>
        public Variant.Type Type
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => (Variant.Type)_typeField;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _typeField = (int)value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Bool"/>.
        /// </summary>
        public GodotBool Bool
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._bool;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._bool = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Int"/>.
        /// </summary>
        public long IntValue
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._int;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._int = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Float"/>.
        /// </summary>
        public double FloatValue
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._float;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._float = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Transform2D"/>, as a pointer to the heap-allocated value.
        /// </summary>
        public readonly unsafe Transform2D* Transform2D
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data._transform2d;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Aabb"/>, as a pointer to the heap-allocated value.
        /// </summary>
        public readonly unsafe Aabb* Aabb
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data._aabb;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Basis"/>, as a pointer to the heap-allocated value.
        /// </summary>
        public readonly unsafe Basis* Basis
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data._basis;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Transform3D"/>, as a pointer to the heap-allocated value.
        /// </summary>
        public readonly unsafe Transform3D* Transform3D
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data._transform3d;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Projection"/>, as a pointer to the heap-allocated value.
        /// </summary>
        public readonly unsafe Projection* Projection
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data._projection;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.StringName"/>.
        /// </summary>
        public GodotStringName StringName
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_string_name;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_string_name = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.String"/>.
        /// </summary>
        public GodotString StringValue
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_string;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_string = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Vector4"/>.
        /// </summary>
        public Vector4 Vector4
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_vector4;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_vector4 = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Vector4I"/>.
        /// </summary>
        public Vector4I Vector4I
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_vector4i;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_vector4i = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Vector3"/>.
        /// </summary>
        public Vector3 Vector3
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_vector3;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_vector3 = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Vector3I"/>.
        /// </summary>
        public Vector3I Vector3I
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_vector3i;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_vector3i = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Vector2"/>.
        /// </summary>
        public Vector2 Vector2
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_vector2;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_vector2 = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Vector2I"/>.
        /// </summary>
        public Vector2I Vector2I
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_vector2i;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_vector2i = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Rect2"/>.
        /// </summary>
        public Rect2 Rect2
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_rect2;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_rect2 = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Rect2I"/>.
        /// </summary>
        public Rect2I Rect2I
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_rect2i;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_rect2i = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Plane"/>.
        /// </summary>
        public Plane Plane
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_plane;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_plane = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Quaternion"/>.
        /// </summary>
        public Quaternion Quaternion
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_quaternion;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_quaternion = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Color"/>.
        /// </summary>
        public Color Color
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_color;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_color = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.NodePath"/>.
        /// </summary>
        public GodotNodePath NodePath
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_node_path;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_node_path = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Rid"/>.
        /// </summary>
        public Rid Rid
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_rid;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_rid = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Callable"/>.
        /// </summary>
        public GodotCallable Callable
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_callable;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_callable = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Signal"/>.
        /// </summary>
        public GodotSignal Signal
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_signal;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_signal = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Dictionary"/>.
        /// </summary>
        public GodotDictionary Dictionary
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_dictionary;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_dictionary = value;
        }

        /// <summary>
        /// The stored value if the type is <see cref="Variant.Type.Array"/>.
        /// </summary>
        public GodotArray Array
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            readonly get => _data._m_array;
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            set => _data._m_array = value;
        }

        /// <summary>
        /// The native pointer of the stored object, if the type is <see cref="Variant.Type.Object"/>.
        /// </summary>
        public readonly IntPtr ObjectPointer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data._m_obj_data.obj;
        }

        /// <summary>
        /// The instance ID of the stored object, if the type is <see cref="Variant.Type.Object"/>.
        /// </summary>
        public readonly ulong ObjectId
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data._m_obj_data.id;
        }

        /// <summary>
        /// Releases the native Variant if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public void Dispose()
        {
            switch (Type)
            {
                case Variant.Type.Nil:
                case Variant.Type.Bool:
                case Variant.Type.Int:
                case Variant.Type.Float:
                case Variant.Type.Vector2:
                case Variant.Type.Vector2I:
                case Variant.Type.Rect2:
                case Variant.Type.Rect2I:
                case Variant.Type.Vector3:
                case Variant.Type.Vector3I:
                case Variant.Type.Vector4:
                case Variant.Type.Vector4I:
                case Variant.Type.Plane:
                case Variant.Type.Quaternion:
                case Variant.Type.Color:
                case Variant.Type.Rid:
                    return;
            }

            NativeFuncs.VariantDestroy(ref this);
            Type = Variant.Type.Nil;
        }

        [StructLayout(LayoutKind.Explicit)]
        internal struct Movable
        {
            // Variant.Type is generated as an enum of type long, so we can't use for the field as it must only take 32-bits.
            [FieldOffset(0)] private int _typeField;

            // There's padding here

            [FieldOffset(8)] private GodotVariantData.GodotVariantDataMem _data;

            public static unsafe explicit operator Movable(in GodotVariant value)
                => *(Movable*)CustomUnsafe.AsPointer(ref CustomUnsafe.AsRef(value));

            public static unsafe explicit operator GodotVariant(Movable value)
                => *(GodotVariant*)Unsafe.AsPointer(ref value);

            public unsafe ref GodotVariant DangerousSelfRef =>
                ref CustomUnsafe.AsRef((GodotVariant*)Unsafe.AsPointer(ref this));
        }
    }

    /// <summary>
    /// The memory layout of the engine's native String, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotString
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotString* GetUnsafeAddress()
            => (GodotString*)Unsafe.AsPointer(ref Unsafe.AsRef(in _ptr));

        private IntPtr _ptr;

        /// <summary>
        /// Releases the native String if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public void Dispose()
        {
            if (_ptr == IntPtr.Zero)
                return;
            NativeFuncs.StringDestroy(ref this);
            _ptr = IntPtr.Zero;
        }

        /// <summary>
        /// A pointer to the UTF-32 characters of this String, or <see cref="IntPtr.Zero"/> when it is empty.
        /// </summary>
        public readonly IntPtr Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        // Size including the null termination character
        /// <summary>
        /// The length of the native character buffer, including the terminating null character; 0 for an empty String.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != IntPtr.Zero ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native StringName, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotStringName
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotStringName* GetUnsafeAddress()
            => (GodotStringName*)Unsafe.AsPointer(ref Unsafe.AsRef(in _data));

        private IntPtr _data;

        /// <summary>
        /// Releases the native StringName if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public void Dispose()
        {
            if (_data == IntPtr.Zero)
                return;
            NativeFuncs.StringNameDestroy(ref this);
            _data = IntPtr.Zero;
        }

        /// <summary>
        /// Whether native memory is allocated for this StringName.
        /// </summary>
        public readonly bool IsAllocated
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data != IntPtr.Zero;
        }

        /// <summary>
        /// Whether this StringName is empty.
        /// </summary>
        public readonly bool IsEmpty
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            // This is all that's needed to check if it's empty. Equivalent to `== StringName()` in C++.
            get => _data == IntPtr.Zero;
        }

        /// <summary>
        /// Returns whether two StringNames refer to the same name.
        /// </summary>
        public static bool operator ==(GodotStringName left, GodotStringName right)
        {
            return left._data == right._data;
        }

        /// <summary>
        /// Returns whether two StringNames refer to different names.
        /// </summary>
        public static bool operator !=(GodotStringName left, GodotStringName right)
        {
            return !(left == right);
        }

        /// <summary>
        /// Returns whether <paramref name="other"/> refers to the same name.
        /// </summary>
        public bool Equals(GodotStringName other)
        {
            return _data == other._data;
        }

        /// <summary>
        /// Returns whether <paramref name="obj"/> is a managed <see cref="StringName"/> that refers to the same name.
        /// </summary>
        public override bool Equals(object obj)
        {
            return obj is StringName s && s.Equals(this);
        }

        /// <summary>
        /// Returns a hash of the native name pointer.
        /// </summary>
        public override int GetHashCode()
        {
            return _data.GetHashCode();
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct Movable
        {
            private IntPtr _data;

            public static unsafe explicit operator Movable(in GodotStringName value)
                => *(Movable*)CustomUnsafe.AsPointer(ref CustomUnsafe.AsRef(value));

            public static unsafe explicit operator GodotStringName(Movable value)
                => *(GodotStringName*)Unsafe.AsPointer(ref value);

            public unsafe ref GodotStringName DangerousSelfRef =>
                ref CustomUnsafe.AsRef((GodotStringName*)Unsafe.AsPointer(ref this));
        }
    }

    /// <summary>
    /// The memory layout of the engine's native NodePath, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotNodePath
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotNodePath* GetUnsafeAddress()
            => (GodotNodePath*)Unsafe.AsPointer(ref Unsafe.AsRef(in _data));

        private IntPtr _data;

        /// <summary>
        /// Releases the native NodePath if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public void Dispose()
        {
            if (_data == IntPtr.Zero)
                return;
            NativeFuncs.NodePathDestroy(ref this);
            _data = IntPtr.Zero;
        }

        /// <summary>
        /// Whether native memory is allocated for this NodePath.
        /// </summary>
        public readonly bool IsAllocated
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _data != IntPtr.Zero;
        }

        /// <summary>
        /// Whether this NodePath is empty.
        /// </summary>
        public readonly bool IsEmpty
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            // This is all that's needed to check if it's empty. It's what the `is_empty()` C++ method does.
            get => _data == IntPtr.Zero;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct Movable
        {
            private IntPtr _data;

            public static unsafe explicit operator Movable(in GodotNodePath value)
                => *(Movable*)CustomUnsafe.AsPointer(ref CustomUnsafe.AsRef(value));

            public static unsafe explicit operator GodotNodePath(Movable value)
                => *(GodotNodePath*)Unsafe.AsPointer(ref value);

            public unsafe ref GodotNodePath DangerousSelfRef =>
                ref CustomUnsafe.AsRef((GodotNodePath*)Unsafe.AsPointer(ref this));
        }
    }

    /// <summary>
    /// The memory layout of the engine's native Signal, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Explicit)]
    public ref struct GodotSignal
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotSignal* GetUnsafeAddress()
            => (GodotSignal*)Unsafe.AsPointer(ref Unsafe.AsRef(in _getUnsafeAddressHelper));

        [FieldOffset(0)] private byte _getUnsafeAddressHelper;

        [FieldOffset(0)] private GodotStringName _name;

        // There's padding here on 32-bit

        [FieldOffset(8)] private ulong _objectId;

        /// <summary>
        /// Creates a Signal that refers to the signal <paramref name="name"/> of the object with instance ID <paramref name="objectId"/>.
        /// </summary>
        public GodotSignal(GodotStringName name, ulong objectId) : this()
        {
            _name = name;
            _objectId = objectId;
        }

        /// <summary>
        /// The name of the signal.
        /// </summary>
        public GodotStringName Name
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _name;
        }

        /// <summary>
        /// The instance ID of the object that owns the signal.
        /// </summary>
        public ulong ObjectId
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _objectId;
        }

        /// <summary>
        /// Releases the native Signal if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public void Dispose()
        {
            if (!_name.IsAllocated)
                return;
            NativeFuncs.SignalDestroy(ref this);
            _name = default;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native Callable, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Explicit)]
    public ref struct GodotCallable
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotCallable* GetUnsafeAddress()
            => (GodotCallable*)Unsafe.AsPointer(ref Unsafe.AsRef(in _getUnsafeAddressHelper));

        [FieldOffset(0)] private byte _getUnsafeAddressHelper;

        [FieldOffset(0)] private GodotStringName _method;

        // There's padding here on 32-bit

        [FieldOffset(8)] private ulong _objectId;
        [FieldOffset(8)] private IntPtr _custom;

        /// <summary>
        /// Creates a Callable that refers to the method <paramref name="method"/> of the object with instance ID <paramref name="objectId"/>.
        /// </summary>
        public GodotCallable(GodotStringName method, ulong objectId) : this()
        {
            _method = method;
            _objectId = objectId;
        }

        /// <summary>
        /// Releases the native Callable if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public void Dispose()
        {
            // _custom needs freeing as well
            if (!_method.IsAllocated && _custom == IntPtr.Zero)
                return;
            NativeFuncs.CallableDestroy(ref this);
            _method = default;
            _custom = IntPtr.Zero;
        }
    }

    // A correctly constructed value needs to call the native default constructor to allocate `_p`.
    // Don't pass a C# default constructed `GodotArray` to native code, unless it's going to
    // be re-assigned a new value (the copy constructor checks if `_p` is null so that's fine).
    /// <summary>
    /// The memory layout of the engine's native Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Explicit)]
    public ref struct GodotArray
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotArray* GetUnsafeAddress()
            => (GodotArray*)Unsafe.AsPointer(ref Unsafe.AsRef(in _getUnsafeAddressHelper));

        [FieldOffset(0)] private byte _getUnsafeAddressHelper;

        [FieldOffset(0)] private unsafe ArrayPrivate* _p;

        [StructLayout(LayoutKind.Sequential)]
        private struct ArrayPrivate
        {
            private uint _safeRefCount;

            public VariantVector _arrayVector;

            private unsafe GodotVariant* _readOnly;

            // There are more fields here, but we don't care as we never store this in C#

            public readonly int Size
            {
                [MethodImpl(MethodImplOptions.AggressiveInlining)]
                get => _arrayVector.Size;
            }
            public readonly unsafe bool IsReadOnly
            {
                [MethodImpl(MethodImplOptions.AggressiveInlining)]
                get => _readOnly != null;
            }
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct VariantVector
        {
            private IntPtr _writeProxy;
            public unsafe GodotVariant* _ptr;
            public readonly unsafe int Size
            {
                [MethodImpl(MethodImplOptions.AggressiveInlining)]
                get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
            }
        }

        /// <summary>
        /// A pointer to the first element of this Array.
        /// </summary>
        public readonly unsafe GodotVariant* Elements
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _p->_arrayVector._ptr;
        }

        /// <summary>
        /// Whether native memory is allocated for this Array.
        /// </summary>
        public readonly unsafe bool IsAllocated
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _p != null;
        }

        /// <summary>
        /// The number of elements in this Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _p != null ? _p->Size : 0;
        }

        /// <summary>
        /// Whether this Array is read-only.
        /// </summary>
        public readonly unsafe bool IsReadOnly
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _p != null && _p->IsReadOnly;
        }

        /// <summary>
        /// Releases the native Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_p == null)
                return;
            NativeFuncs.ArrayDestroy(ref this);
            _p = null;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct Movable
        {
            private unsafe ArrayPrivate* _p;

            public static unsafe explicit operator Movable(in GodotArray value)
                => *(Movable*)CustomUnsafe.AsPointer(ref CustomUnsafe.AsRef(value));

            public static unsafe explicit operator GodotArray(Movable value)
                => *(GodotArray*)Unsafe.AsPointer(ref value);

            public unsafe ref GodotArray DangerousSelfRef =>
                ref CustomUnsafe.AsRef((GodotArray*)Unsafe.AsPointer(ref this));
        }
    }

    // IMPORTANT:
    // A correctly constructed value needs to call the native default constructor to allocate `_p`.
    // Don't pass a C# default constructed `GodotDictionary` to native code, unless it's going to
    // be re-assigned a new value (the copy constructor checks if `_p` is null so that's fine).
    /// <summary>
    /// The memory layout of the engine's native Dictionary, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Explicit)]
    public ref struct GodotDictionary
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotDictionary* GetUnsafeAddress()
            => (GodotDictionary*)Unsafe.AsPointer(ref Unsafe.AsRef(in _getUnsafeAddressHelper));

        [FieldOffset(0)] private byte _getUnsafeAddressHelper;

        [FieldOffset(0)] private unsafe DictionaryPrivate* _p;

        [StructLayout(LayoutKind.Sequential)]
        private struct DictionaryPrivate
        {
            private uint _safeRefCount;

            private unsafe GodotVariant* _readOnly;

            // There are more fields here, but we don't care as we never store this in C#

            public readonly unsafe bool IsReadOnly
            {
                [MethodImpl(MethodImplOptions.AggressiveInlining)]
                get => _readOnly != null;
            }
        }

        /// <summary>
        /// Whether native memory is allocated for this Dictionary.
        /// </summary>
        public readonly unsafe bool IsAllocated
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _p != null;
        }

        /// <summary>
        /// Whether this Dictionary is read-only.
        /// </summary>
        public readonly unsafe bool IsReadOnly
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _p != null && _p->IsReadOnly;
        }

        /// <summary>
        /// Releases the native Dictionary if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_p == null)
                return;
            NativeFuncs.DictionaryDestroy(ref this);
            _p = null;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct Movable
        {
            private unsafe DictionaryPrivate* _p;

            public static unsafe explicit operator Movable(in GodotDictionary value)
                => *(Movable*)CustomUnsafe.AsPointer(ref CustomUnsafe.AsRef(value));

            public static unsafe explicit operator GodotDictionary(Movable value)
                => *(GodotDictionary*)Unsafe.AsPointer(ref value);

            public unsafe ref GodotDictionary DangerousSelfRef =>
                ref CustomUnsafe.AsRef((GodotDictionary*)Unsafe.AsPointer(ref this));
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedByteArray, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedByteArray
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedByteArray* GetUnsafeAddress()
            => (GodotPackedByteArray*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe byte* _ptr;

        /// <summary>
        /// Releases the native PackedByteArray if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedByteArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedByteArray, or null when it is empty.
        /// </summary>
        public readonly unsafe byte* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedByteArray.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedInt32Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedInt32Array
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedInt32Array* GetUnsafeAddress()
            => (GodotPackedInt32Array*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe int* _ptr;

        /// <summary>
        /// Releases the native PackedInt32Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedInt32ArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedInt32Array, or null when it is empty.
        /// </summary>
        public readonly unsafe int* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedInt32Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedInt64Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedInt64Array
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedInt64Array* GetUnsafeAddress()
            => (GodotPackedInt64Array*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe long* _ptr;

        /// <summary>
        /// Releases the native PackedInt64Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedInt64ArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedInt64Array, or null when it is empty.
        /// </summary>
        public readonly unsafe long* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedInt64Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedFloat32Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedFloat32Array
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedFloat32Array* GetUnsafeAddress()
            => (GodotPackedFloat32Array*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe float* _ptr;

        /// <summary>
        /// Releases the native PackedFloat32Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedFloat32ArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedFloat32Array, or null when it is empty.
        /// </summary>
        public readonly unsafe float* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedFloat32Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedFloat64Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedFloat64Array
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedFloat64Array* GetUnsafeAddress()
            => (GodotPackedFloat64Array*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe double* _ptr;

        /// <summary>
        /// Releases the native PackedFloat64Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedFloat64ArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedFloat64Array, or null when it is empty.
        /// </summary>
        public readonly unsafe double* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedFloat64Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedStringArray, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedStringArray
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedStringArray* GetUnsafeAddress()
            => (GodotPackedStringArray*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe GodotString* _ptr;

        /// <summary>
        /// Releases the native PackedStringArray if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedStringArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedStringArray, or null when it is empty.
        /// </summary>
        public readonly unsafe GodotString* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedStringArray.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedVector2Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedVector2Array
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedVector2Array* GetUnsafeAddress()
            => (GodotPackedVector2Array*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe Vector2* _ptr;

        /// <summary>
        /// Releases the native PackedVector2Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedVector2ArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedVector2Array, or null when it is empty.
        /// </summary>
        public readonly unsafe Vector2* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedVector2Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedVector3Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedVector3Array
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedVector3Array* GetUnsafeAddress()
            => (GodotPackedVector3Array*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe Vector3* _ptr;

        /// <summary>
        /// Releases the native PackedVector3Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedVector3ArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedVector3Array, or null when it is empty.
        /// </summary>
        public readonly unsafe Vector3* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedVector3Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedVector4Array, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedVector4Array
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedVector4Array* GetUnsafeAddress()
            => (GodotPackedVector4Array*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe Vector4* _ptr;

        /// <summary>
        /// Releases the native PackedVector4Array if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedVector4ArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedVector4Array, or null when it is empty.
        /// </summary>
        public readonly unsafe Vector4* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedVector4Array.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The memory layout of the engine's native PackedColorArray, for interop. The caller must dispose values it owns.
    /// </summary>
    [StructLayout(LayoutKind.Sequential)]
    public ref struct GodotPackedColorArray
    {
        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal readonly unsafe GodotPackedColorArray* GetUnsafeAddress()
            => (GodotPackedColorArray*)Unsafe.AsPointer(ref Unsafe.AsRef(in _writeProxy));

        private IntPtr _writeProxy;
        private unsafe Color* _ptr;

        /// <summary>
        /// Releases the native PackedColorArray if one is held and clears this value; calling it again does nothing.
        /// </summary>
        public unsafe void Dispose()
        {
            if (_ptr == null)
                return;
            NativeFuncs.PackedColorArrayDestroy(ref this);
            _ptr = null;
        }

        /// <summary>
        /// A pointer to the first element of this PackedColorArray, or null when it is empty.
        /// </summary>
        public readonly unsafe Color* Buffer
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr;
        }

        /// <summary>
        /// The number of elements in this PackedColorArray.
        /// </summary>
        public readonly unsafe int Size
        {
            [MethodImpl(MethodImplOptions.AggressiveInlining)]
            get => _ptr != null ? (int)(*(ulong*)((byte*)_ptr - Marshaling.DataOffset + Marshaling.SizeOffset)) : 0;
        }
    }

    /// <summary>
    /// The kind of error reported to the engine's error handlers (<c>ErrorHandlerType</c>).
    /// </summary>
    public enum GodotErrorHandlerType
    {
        /// <summary>
        /// An engine error.
        /// </summary>
        ErrHandlerError = 0,
        /// <summary>
        /// An engine warning.
        /// </summary>
        ErrHandlerWarning,
        /// <summary>
        /// A script error.
        /// </summary>
        ErrHandlerScript,
        /// <summary>
        /// A shader error.
        /// </summary>
        ErrHandlerShader,
    }
}
