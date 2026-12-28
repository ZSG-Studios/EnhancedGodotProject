using System;
using System.Runtime.InteropServices;
using Godot.Collections;
using Array = System.Array;

#nullable enable

namespace Godot.NativeInterop
{
    /// <summary>
    /// Converts strings, callables, signals and packed arrays between their managed and native forms.
    /// </summary>
    public static class Marshaling
    {
        /// <summary>
        /// The offset, in bytes, from the start of a native copy-on-write allocation (String and packed arrays) to its reference count. Set by <see cref="Initialize"/>.
        /// </summary>
        public static ulong RefCountOffset { get; set; }
        /// <summary>
        /// The offset, in bytes, from the start of a native copy-on-write allocation to its capacity. Set by <see cref="Initialize"/>.
        /// </summary>
        public static ulong CapacityOffset { get; set; } = RefCountOffset + (ulong)IntPtr.Size;
        /// <summary>
        /// The offset, in bytes, from the start of a native copy-on-write allocation to its element count. Set by <see cref="Initialize"/>.
        /// </summary>
        public static ulong SizeOffset { get; set; } = CapacityOffset + (ulong)IntPtr.Size;
        /// <summary>
        /// The offset, in bytes, from the start of a native copy-on-write allocation to its data. Set by <see cref="Initialize"/>.
        /// </summary>
        public static ulong DataOffset { get; set; } = SizeOffset + (ulong)IntPtr.Size;

        /// <summary>
        /// Reads the layout of native copy-on-write buffers from the engine into the offset properties. Called once at startup.
        /// </summary>
        public static void Initialize()
        {
            NativeFuncs.InitializeMarshalingInformation(out ulong refCountOffset, out ulong capacityOffset, out ulong sizeOffset, out ulong dataOffset);
            RefCountOffset = refCountOffset;
            CapacityOffset = capacityOffset;
            SizeOffset = sizeOffset;
            DataOffset = dataOffset;
        }

        internal static Variant.Type ConvertManagedTypeToVariantType(Type type, out bool nilIsVariant)
        {
            nilIsVariant = false;

            switch (Type.GetTypeCode(type))
            {
                case TypeCode.Boolean:
                    return Variant.Type.Bool;
                case TypeCode.Char:
                    return Variant.Type.Int;
                case TypeCode.SByte:
                    return Variant.Type.Int;
                case TypeCode.Int16:
                    return Variant.Type.Int;
                case TypeCode.Int32:
                    return Variant.Type.Int;
                case TypeCode.Int64:
                    return Variant.Type.Int;
                case TypeCode.Byte:
                    return Variant.Type.Int;
                case TypeCode.UInt16:
                    return Variant.Type.Int;
                case TypeCode.UInt32:
                    return Variant.Type.Int;
                case TypeCode.UInt64:
                    return Variant.Type.Int;
                case TypeCode.Single:
                    return Variant.Type.Float;
                case TypeCode.Double:
                    return Variant.Type.Float;
                case TypeCode.String:
                    return Variant.Type.String;
                default:
                {
                    if (type == typeof(Vector2))
                        return Variant.Type.Vector2;

                    if (type == typeof(Vector2I))
                        return Variant.Type.Vector2I;

                    if (type == typeof(Rect2))
                        return Variant.Type.Rect2;

                    if (type == typeof(Rect2I))
                        return Variant.Type.Rect2I;

                    if (type == typeof(Transform2D))
                        return Variant.Type.Transform2D;

                    if (type == typeof(Vector3))
                        return Variant.Type.Vector3;

                    if (type == typeof(Vector3I))
                        return Variant.Type.Vector3I;

                    if (type == typeof(Vector4))
                        return Variant.Type.Vector4;

                    if (type == typeof(Vector4I))
                        return Variant.Type.Vector4I;

                    if (type == typeof(Basis))
                        return Variant.Type.Basis;

                    if (type == typeof(Quaternion))
                        return Variant.Type.Quaternion;

                    if (type == typeof(Transform3D))
                        return Variant.Type.Transform3D;

                    if (type == typeof(Projection))
                        return Variant.Type.Projection;

                    if (type == typeof(Aabb))
                        return Variant.Type.Aabb;

                    if (type == typeof(Color))
                        return Variant.Type.Color;

                    if (type == typeof(Plane))
                        return Variant.Type.Plane;

                    if (type == typeof(Callable))
                        return Variant.Type.Callable;

                    if (type == typeof(Signal))
                        return Variant.Type.Signal;

                    if (type.IsEnum)
                        return Variant.Type.Int;

                    if (type.IsArray || type.IsSZArray)
                    {
                        if (type == typeof(byte[]))
                            return Variant.Type.PackedByteArray;

                        if (type == typeof(int[]))
                            return Variant.Type.PackedInt32Array;

                        if (type == typeof(long[]))
                            return Variant.Type.PackedInt64Array;

                        if (type == typeof(float[]))
                            return Variant.Type.PackedFloat32Array;

                        if (type == typeof(double[]))
                            return Variant.Type.PackedFloat64Array;

                        if (type == typeof(string[]))
                            return Variant.Type.PackedStringArray;

                        if (type == typeof(Vector2[]))
                            return Variant.Type.PackedVector2Array;

                        if (type == typeof(Vector3[]))
                            return Variant.Type.PackedVector3Array;

                        if (type == typeof(Vector4[]))
                            return Variant.Type.PackedVector4Array;

                        if (type == typeof(Color[]))
                            return Variant.Type.PackedColorArray;

                        if (type == typeof(StringName[]))
                            return Variant.Type.Array;

                        if (type == typeof(NodePath[]))
                            return Variant.Type.Array;

                        if (type == typeof(Rid[]))
                            return Variant.Type.Array;

                        if (typeof(GodotObject[]).IsAssignableFrom(type))
                            return Variant.Type.Array;
                    }
                    else if (type.IsGenericType)
                    {
                        if (typeof(GodotObject).IsAssignableFrom(type))
                            return Variant.Type.Object;

                        // We use `IsAssignableFrom` with our helper interfaces to detect generic Godot collections
                        // because `GetGenericTypeDefinition` is not supported in NativeAOT reflection-free mode.

                        if (typeof(IGenericGodotDictionary).IsAssignableFrom(type))
                            return Variant.Type.Dictionary;

                        if (typeof(IGenericGodotArray).IsAssignableFrom(type))
                            return Variant.Type.Array;
                    }
                    else if (type == typeof(Variant))
                    {
                        nilIsVariant = true;
                        return Variant.Type.Nil;
                    }
                    else
                    {
                        if (typeof(GodotObject).IsAssignableFrom(type))
                            return Variant.Type.Object;

                        if (typeof(StringName) == type)
                            return Variant.Type.StringName;

                        if (typeof(NodePath) == type)
                            return Variant.Type.NodePath;

                        if (typeof(Rid) == type)
                            return Variant.Type.Rid;

                        if (typeof(Collections.Dictionary) == type)
                            return Variant.Type.Dictionary;

                        if (typeof(Collections.Array) == type)
                            return Variant.Type.Array;
                    }

                    break;
                }
            }

            // Unknown
            return Variant.Type.Nil;
        }

        internal static void GetTypedCollectionParameterInfo<T>(
            out Variant.Type variantType,
            out GodotStringName className,
            out GodotRef script)
        {
            variantType = ConvertManagedTypeToVariantType(typeof(T), out _);

            if (variantType != Variant.Type.Object)
            {
                className = default;
                script = default;
                return;
            }

            GodotRef scriptRef = default;

            if (!GodotObject.IsNativeClass(typeof(T)))
            {
                unsafe
                {
                    Godot.Bridge.ScriptManagerBridge.GetOrLoadOrCreateScriptForType(typeof(T), &scriptRef);
                }

                // Don't call GodotObject.InternalGetClassNativeBaseName here!
                // godot_dictionary_set_typed and godot_array_set_typed will call CSharpScript::get_instance_base_type
                // when a script is passed, because this is better for performance than using reflection to find the
                // native base type.
                className = default;
            }
            else
            {
                StringName? nativeBaseName = GodotObject.InternalGetClassNativeBaseName(typeof(T));
                className = nativeBaseName != null ? (GodotStringName)nativeBaseName.NativeValue : default;
            }

            script = scriptRef;
        }

        // String

        /// <summary>
        /// Creates a native String from <paramref name="managedString"/>; <see langword="null"/> gives an empty String. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotString ConvertStringToNative(string? managedString)
        {
            if (managedString == null)
                return new GodotString();

            fixed (char* methodChars = managedString)
            {
                NativeFuncs.StringNewWithUtf16Chars(out GodotString dest, methodChars);
                return dest;
            }
        }

        /// <summary>
        /// Converts the native String <paramref name="nativeString"/> to a .NET string; an empty String gives <see cref="string.Empty"/>.
        /// </summary>
        public static unsafe string ConvertStringToManaged(in GodotString nativeString)
        {
            if (nativeString.Buffer == IntPtr.Zero)
                return string.Empty;

            const int SizeOfChar32 = 4;
            byte* bytes = (byte*)nativeString.Buffer;
            int size = nativeString.Size;
            if (size == 0)
                return string.Empty;
            size -= 1; // zero at the end
            int sizeInBytes = size * SizeOfChar32;
            return System.Text.Encoding.UTF32.GetString(bytes, sizeInBytes);
        }

        // Callable

        /// <summary>
        /// Creates a native Callable for <paramref name="managedCallable"/>. A delegate-based Callable keeps its delegate alive through a strong GC handle until the native Callable is released. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotCallable ConvertCallableToNative(scoped in Callable managedCallable)
        {
            if (managedCallable.Delegate != null)
            {
                var gcHandle = CustomGCHandle.AllocStrong(managedCallable.Delegate);

                IntPtr objectPtr = managedCallable.Target != null ?
                    GodotObject.GetPtr(managedCallable.Target) :
                    IntPtr.Zero;

                unsafe
                {
                    NativeFuncs.CallableNewWithDelegate(
                        GCHandle.ToIntPtr(gcHandle), (IntPtr)managedCallable.Trampoline,
                        objectPtr, out GodotCallable callable);

                    return callable;
                }
            }
            else
            {
                GodotStringName method;

                if (managedCallable.Method != null && !managedCallable.Method.IsEmpty)
                {
                    var src = (GodotStringName)managedCallable.Method.NativeValue;
                    method = NativeFuncs.StringNameNewCopy(src);
                }
                else
                {
                    method = default;
                }

                return new GodotCallable(method /* Takes ownership of disposable */,
                    managedCallable.Target?.GetInstanceId() ?? 0);
            }
        }

        /// <summary>
        /// Converts the native Callable <paramref name="nativeCallable"/> to a managed <see cref="Callable"/>: its delegate if it wraps one, otherwise its target object and method name; a callable that can be represented as neither (such as a custom native callable) gives an empty <see cref="Callable"/>.
        /// </summary>
        public static Callable ConvertCallableToManaged(in GodotCallable nativeCallable)
        {
            if (NativeFuncs.CallableGetDataForMarshalling(nativeCallable,
                    out IntPtr delegateGCHandle, out IntPtr trampoline,
                    out IntPtr godotObject, out GodotStringName name).ToBool())
            {
                if (delegateGCHandle != IntPtr.Zero)
                {
                    unsafe
                    {
                        return Callable.CreateWithUnsafeTrampoline(
                            (Delegate?)GCHandle.FromIntPtr(delegateGCHandle).Target,
                            (delegate* managed<object, NativeVariantPtrArgs, out GodotVariant, void>)trampoline);
                    }
                }

                return new Callable(
                    InteropUtils.UnmanagedGetManaged(godotObject),
                    StringName.CreateTakingOwnershipOfDisposableValue(name));
            }

            // Some other unsupported callable
            return new Callable();
        }

        // Signal

        /// <summary>
        /// Creates a native Signal for <paramref name="managedSignal"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotSignal ConvertSignalToNative(scoped in Signal managedSignal)
        {
            ulong ownerId = managedSignal.Owner.GetInstanceId();
            GodotStringName name;

            if (managedSignal.Name != null && !managedSignal.Name.IsEmpty)
            {
                var src = (GodotStringName)managedSignal.Name.NativeValue;
                name = NativeFuncs.StringNameNewCopy(src);
            }
            else
            {
                name = default;
            }

            return new GodotSignal(name, ownerId);
        }

        /// <summary>
        /// Converts the native Signal <paramref name="signal"/> to a managed <see cref="Signal"/>.
        /// </summary>
        public static Signal ConvertSignalToManaged(in GodotSignal signal)
        {
            var owner = GodotObject.InstanceFromId(signal.ObjectId);
            var name = StringName.CreateTakingOwnershipOfDisposableValue(
                NativeFuncs.StringNameNewCopy(signal.Name));
            return new Signal(owner, name);
        }

        // Array

        internal static T[] ConvertNativeGodotArrayToSystemArrayOfGodotObjectType<T>(in GodotArray nativeArray)
            where T : GodotObject
        {
            var array = Collections.Array.CreateTakingOwnershipOfDisposableValue(
                NativeFuncs.ArrayNewCopy(nativeArray));

            int length = array.Count;
            var ret = new T[length];

            for (int i = 0; i < length; i++)
                ret[i] = (T)array[i].AsGodotObject();

            return ret;
        }

        internal static StringName[] ConvertNativeGodotArrayToSystemArrayOfStringName(in GodotArray nativeArray)
        {
            var array = Collections.Array.CreateTakingOwnershipOfDisposableValue(
                NativeFuncs.ArrayNewCopy(nativeArray));

            int length = array.Count;
            var ret = new StringName[length];

            for (int i = 0; i < length; i++)
                ret[i] = array[i].AsStringName();

            return ret;
        }

        internal static NodePath[] ConvertNativeGodotArrayToSystemArrayOfNodePath(in GodotArray nativeArray)
        {
            var array = Collections.Array.CreateTakingOwnershipOfDisposableValue(
                NativeFuncs.ArrayNewCopy(nativeArray));

            int length = array.Count;
            var ret = new NodePath[length];

            for (int i = 0; i < length; i++)
                ret[i] = array[i].AsNodePath();

            return ret;
        }

        internal static Rid[] ConvertNativeGodotArrayToSystemArrayOfRid(in GodotArray nativeArray)
        {
            var array = Collections.Array.CreateTakingOwnershipOfDisposableValue(
                NativeFuncs.ArrayNewCopy(nativeArray));

            int length = array.Count;
            var ret = new Rid[length];

            for (int i = 0; i < length; i++)
                ret[i] = array[i].AsRid();

            return ret;
        }

        // PackedByteArray

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedByteArray <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe byte[] ConvertNativePackedByteArrayToSystemArray(in GodotPackedByteArray nativeArray)
        {
            byte* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<byte>();
            var array = new byte[size];
            fixed (byte* dest = array)
                Buffer.MemoryCopy(buffer, dest, size, size);
            return array;
        }

        /// <summary>
        /// Creates a native PackedByteArray with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedByteArray ConvertSystemArrayToNativePackedByteArray(scoped Span<byte> nativeArray)
        {
            return ConvertSystemArrayToNativePackedByteArray((ReadOnlySpan<byte>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedByteArray with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedByteArray ConvertSystemArrayToNativePackedByteArray(scoped ReadOnlySpan<byte> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedByteArray();
            fixed (byte* src = nativeArray)
                return NativeFuncs.PackedByteArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedInt32Array

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedInt32Array <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe int[] ConvertNativePackedInt32ArrayToSystemArray(GodotPackedInt32Array nativeArray)
        {
            int* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<int>();
            int sizeInBytes = size * sizeof(int);
            var array = new int[size];
            fixed (int* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedInt32Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedInt32Array ConvertSystemArrayToNativePackedInt32Array(scoped Span<int> nativeArray)
        {
            return ConvertSystemArrayToNativePackedInt32Array((ReadOnlySpan<int>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedInt32Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedInt32Array ConvertSystemArrayToNativePackedInt32Array(scoped ReadOnlySpan<int> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedInt32Array();
            fixed (int* src = nativeArray)
                return NativeFuncs.PackedInt32ArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedInt64Array

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedInt64Array <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe long[] ConvertNativePackedInt64ArrayToSystemArray(GodotPackedInt64Array nativeArray)
        {
            long* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<long>();
            int sizeInBytes = size * sizeof(long);
            var array = new long[size];
            fixed (long* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedInt64Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedInt64Array ConvertSystemArrayToNativePackedInt64Array(scoped Span<long> nativeArray)
        {
            return ConvertSystemArrayToNativePackedInt64Array((ReadOnlySpan<long>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedInt64Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedInt64Array ConvertSystemArrayToNativePackedInt64Array(scoped ReadOnlySpan<long> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedInt64Array();
            fixed (long* src = nativeArray)
                return NativeFuncs.PackedInt64ArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedFloat32Array

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedFloat32Array <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe float[] ConvertNativePackedFloat32ArrayToSystemArray(GodotPackedFloat32Array nativeArray)
        {
            float* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<float>();
            int sizeInBytes = size * sizeof(float);
            var array = new float[size];
            fixed (float* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedFloat32Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedFloat32Array ConvertSystemArrayToNativePackedFloat32Array(scoped Span<float> nativeArray)
        {
            return ConvertSystemArrayToNativePackedFloat32Array((ReadOnlySpan<float>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedFloat32Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedFloat32Array ConvertSystemArrayToNativePackedFloat32Array(scoped ReadOnlySpan<float> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedFloat32Array();
            fixed (float* src = nativeArray)
                return NativeFuncs.PackedFloat32ArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedFloat64Array

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedFloat64Array <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe double[] ConvertNativePackedFloat64ArrayToSystemArray(GodotPackedFloat64Array nativeArray)
        {
            double* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<double>();
            int sizeInBytes = size * sizeof(double);
            var array = new double[size];
            fixed (double* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedFloat64Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedFloat64Array ConvertSystemArrayToNativePackedFloat64Array(scoped Span<double> nativeArray)
        {
            return ConvertSystemArrayToNativePackedFloat64Array((ReadOnlySpan<double>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedFloat64Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedFloat64Array ConvertSystemArrayToNativePackedFloat64Array(scoped ReadOnlySpan<double> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedFloat64Array();
            fixed (double* src = nativeArray)
                return NativeFuncs.PackedFloat64ArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedStringArray

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedStringArray <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe string[] ConvertNativePackedStringArrayToSystemArray(GodotPackedStringArray nativeArray)
        {
            GodotString* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<string>();
            var array = new string[size];
            for (int i = 0; i < size; i++)
                array[i] = ConvertStringToManaged(buffer[i]);
            return array;
        }

        /// <summary>
        /// Creates a native PackedStringArray with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedStringArray ConvertSystemArrayToNativePackedStringArray(scoped Span<string> nativeArray)
        {
            return ConvertSystemArrayToNativePackedStringArray((ReadOnlySpan<string>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedStringArray with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedStringArray ConvertSystemArrayToNativePackedStringArray(scoped ReadOnlySpan<string> nativeArray)
        {
            GodotPackedStringArray dest = new GodotPackedStringArray();

            if (nativeArray.IsEmpty)
                return dest;

            /* TODO: Replace PackedStringArrayAdd with a single internal call to
             get the write address. We can't use `dest._ptr` directly for writing due to COW. */

            for (int i = 0; i < nativeArray.Length; i++)
            {
                using GodotString godotStrElem = ConvertStringToNative(nativeArray[i]);
                NativeFuncs.PackedStringArrayAdd(ref dest, godotStrElem);
            }

            return dest;
        }

        // PackedVector2Array

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedVector2Array <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe Vector2[] ConvertNativePackedVector2ArrayToSystemArray(GodotPackedVector2Array nativeArray)
        {
            Vector2* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<Vector2>();
            int sizeInBytes = size * sizeof(Vector2);
            var array = new Vector2[size];
            fixed (Vector2* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedVector2Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedVector2Array ConvertSystemArrayToNativePackedVector2Array(scoped Span<Vector2> nativeArray)
        {
            return ConvertSystemArrayToNativePackedVector2Array((ReadOnlySpan<Vector2>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedVector2Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedVector2Array ConvertSystemArrayToNativePackedVector2Array(scoped ReadOnlySpan<Vector2> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedVector2Array();
            fixed (Vector2* src = nativeArray)
                return NativeFuncs.PackedVector2ArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedVector3Array

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedVector3Array <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe Vector3[] ConvertNativePackedVector3ArrayToSystemArray(GodotPackedVector3Array nativeArray)
        {
            Vector3* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<Vector3>();
            int sizeInBytes = size * sizeof(Vector3);
            var array = new Vector3[size];
            fixed (Vector3* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedVector3Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedVector3Array ConvertSystemArrayToNativePackedVector3Array(scoped Span<Vector3> nativeArray)
        {
            return ConvertSystemArrayToNativePackedVector3Array((ReadOnlySpan<Vector3>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedVector3Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedVector3Array ConvertSystemArrayToNativePackedVector3Array(scoped ReadOnlySpan<Vector3> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedVector3Array();
            fixed (Vector3* src = nativeArray)
                return NativeFuncs.PackedVector3ArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedVector4Array

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedVector4Array <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe Vector4[] ConvertNativePackedVector4ArrayToSystemArray(GodotPackedVector4Array nativeArray)
        {
            Vector4* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<Vector4>();
            int sizeInBytes = size * sizeof(Vector4);
            var array = new Vector4[size];
            fixed (Vector4* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedVector4Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedVector4Array ConvertSystemArrayToNativePackedVector4Array(scoped Span<Vector4> nativeArray)
        {
            return ConvertSystemArrayToNativePackedVector4Array((ReadOnlySpan<Vector4>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedVector4Array with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedVector4Array ConvertSystemArrayToNativePackedVector4Array(scoped ReadOnlySpan<Vector4> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedVector4Array();
            fixed (Vector4* src = nativeArray)
                return NativeFuncs.PackedVector4ArrayNewMemCopy(src, nativeArray.Length);
        }

        // PackedColorArray

        /// <summary>
        /// Returns a new .NET array with a copy of the elements of the native PackedColorArray <paramref name="nativeArray"/>.
        /// </summary>
        public static unsafe Color[] ConvertNativePackedColorArrayToSystemArray(GodotPackedColorArray nativeArray)
        {
            Color* buffer = nativeArray.Buffer;
            int size = nativeArray.Size;
            if (size == 0)
                return Array.Empty<Color>();
            int sizeInBytes = size * sizeof(Color);
            var array = new Color[size];
            fixed (Color* dest = array)
                Buffer.MemoryCopy(buffer, dest, sizeInBytes, sizeInBytes);
            return array;
        }

        /// <summary>
        /// Creates a native PackedColorArray with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static GodotPackedColorArray ConvertSystemArrayToNativePackedColorArray(scoped Span<Color> nativeArray)
        {
            return ConvertSystemArrayToNativePackedColorArray((ReadOnlySpan<Color>)nativeArray);
        }

        /// <summary>
        /// Creates a native PackedColorArray with a copy of the elements of <paramref name="nativeArray"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static unsafe GodotPackedColorArray ConvertSystemArrayToNativePackedColorArray(scoped ReadOnlySpan<Color> nativeArray)
        {
            if (nativeArray.IsEmpty)
                return new GodotPackedColorArray();
            fixed (Color* src = nativeArray)
                return NativeFuncs.PackedColorArrayNewMemCopy(src, nativeArray.Length);
        }
    }
}
