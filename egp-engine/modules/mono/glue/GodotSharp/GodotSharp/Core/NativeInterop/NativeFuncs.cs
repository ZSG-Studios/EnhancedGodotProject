using System;
using System.Diagnostics;
using System.Runtime.CompilerServices;
using Godot.SourceGenerators.Internal;


namespace Godot.NativeInterop
{
    /*
     * IMPORTANT:
     * The order of the methods defined in NativeFuncs must match the order
     * in the array defined at the bottom of 'glue/runtime_interop.cpp'.
     */

    /// <summary>
    /// Calls into the engine's native glue (<c>modules/mono/glue/runtime_interop.cpp</c>). Generated bindings
    /// and source-generated code use these; they take and return native interop structs, whose ownership the
    /// caller must respect.
    /// </summary>
    [GenerateUnmanagedCallbacks(typeof(UnmanagedCallbacks))]
    [StackTraceHidden]
    public static unsafe partial class NativeFuncs
    {
        private static bool initialized;

        /// <summary>
        /// Stores the table of native functions the engine passes at startup. Called once by the engine; a second
        /// call, or a table whose size does not match, throws.
        /// </summary>
        public static void Initialize(IntPtr unmanagedCallbacks, int unmanagedCallbacksSize)
        {
            if (initialized)
                throw new InvalidOperationException("Already initialized.");
            initialized = true;

            if (unmanagedCallbacksSize != sizeof(UnmanagedCallbacks))
                throw new ArgumentException("Unmanaged callbacks size mismatch.", nameof(unmanagedCallbacksSize));

            _unmanagedCallbacks = Unsafe.AsRef<UnmanagedCallbacks>((void*)unmanagedCallbacks);
        }

        private partial struct UnmanagedCallbacks
        {
        }

        // Custom functions

        internal static partial GodotBool DotnetModuleIsInitialized();

        internal static partial void InitializeMarshalingInformation(out ulong refCountOffset, out ulong capacityOffset, out ulong sizeOffset, out ulong dataOffset);

        /// <summary>
        /// Returns the native MethodBind of method <paramref name="methodname"/> in class <paramref name="classname"/>, or <see cref="IntPtr.Zero"/> if there is none.
        /// </summary>
        public static partial IntPtr MethodBindGetMethod(in GodotStringName classname,
            in GodotStringName methodname);

        /// <summary>
        /// Returns the native MethodBind of method <paramref name="methodname"/> in class <paramref name="classname"/> whose hash is <paramref name="hash"/>, including compatibility methods, or <see cref="IntPtr.Zero"/> if there is none.
        /// </summary>
        public static partial IntPtr MethodBindGetMethodWithCompatibility(
            in GodotStringName classname, in GodotStringName methodname, ulong hash);

        /// <summary>
        /// Returns the native constructor of class <paramref name="classname"/>, or <see langword="null"/> if the class cannot be instantiated.
        /// </summary>
        public static partial delegate* unmanaged<GodotBool, IntPtr> GetClassConstructor(
            in GodotStringName classname);

        /// <summary>
        /// Returns the native pointer of the engine singleton named <paramref name="name"/>, or <see cref="IntPtr.Zero"/> if there is none.
        /// </summary>
        public static partial IntPtr EngineGetSingleton(in GodotString name);


        internal static partial Error StackInfoVectorResize(
            ref DebuggingUtils.GodotStackInfoVector stackInfoVector, int size);

        internal static partial void StackInfoVectorDestroy(
            ref DebuggingUtils.GodotStackInfoVector stackInfoVector);

        internal static partial void InternalEditorFileSystemUpdateFiles(in GodotPackedStringArray scriptPaths);

        internal static partial void InternalScriptDebuggerSendError(in GodotString func,
            in GodotString file, int line, in GodotString err, in GodotString descr,
            GodotErrorHandlerType type, in DebuggingUtils.GodotStackInfoVector stackInfoVector);

        internal static partial GodotBool InternalScriptDebuggerIsActive();

        internal static partial IntPtr InternalObjectGetAssociatedGchandle(IntPtr ptr);

        internal static partial void InternalObjectDisposed(IntPtr ptr, IntPtr gcHandleToFree);

        internal static partial void InternalRefcountedDisposed(IntPtr ptr, IntPtr gcHandleToFree,
            GodotBool isFinalizer);

        internal static partial Error InternalSignalAwaiterConnect(IntPtr source,
            in GodotStringName signal,
            IntPtr target, IntPtr awaiterHandlePtr);

        internal static partial void InternalTieNativeManagedToUnmanaged(IntPtr gcHandleIntPtr,
            IntPtr unmanaged, in GodotStringName nativeName, GodotBool refCounted);

        internal static partial void InternalTieUserManagedToUnmanaged(IntPtr gcHandleIntPtr,
            IntPtr unmanaged, GodotRef* scriptPtr, GodotBool refCounted);

        internal static partial void InternalTieManagedToUnmanagedWithPreSetup(
            IntPtr gcHandleIntPtr, IntPtr unmanaged);

        internal static partial IntPtr InternalUnmanagedGetScriptInstanceManaged(IntPtr unmanaged,
            out GodotBool hasCsScriptInstance);

        internal static partial IntPtr InternalUnmanagedGetInstanceBindingManaged(IntPtr unmanaged);

        internal static partial IntPtr InternalUnmanagedInstanceBindingCreateManaged(IntPtr unmanaged,
            IntPtr oldGCHandlePtr);

        internal static partial void InternalNewCsharpScript(GodotRef* dest);

        internal static partial GodotBool InternalScriptLoad(in GodotString path, GodotRef* dest);

        internal static partial void InternalReloadRegisteredScript(IntPtr scriptPtr);

        internal static partial void ArrayFilterGodotObjectsByNative(scoped in GodotStringName nativeName,
            scoped in GodotArray input, out GodotArray output);

        internal static partial void ArrayFilterGodotObjectsByNonNative(scoped in GodotArray input,
            out GodotArray output);

        /// <summary>
        /// Creates a native Ref that holds the RefCounted object <paramref name="refCountedPtr"/>, adding a reference.
        /// </summary>
        public static partial void RefNewFromRefCountedPtr(out GodotRef dest,
            IntPtr refCountedPtr);

        /// <summary>
        /// Releases a native Ref and the memory it owns.
        /// </summary>
        public static partial void RefDestroy(ref GodotRef instance);

        /// <summary>
        /// Creates a native StringName from a native String. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void StringNameNewFromString(out GodotStringName dest,
            scoped in GodotString name);

        /// <summary>
        /// Creates a native NodePath from a native String. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void NodePathNewFromString(out GodotNodePath dest,
            scoped in GodotString name);

        /// <summary>
        /// Writes the text of a native StringName to a new native String. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void
            StringNameAsString(out GodotString dest, scoped in GodotStringName name);

        /// <summary>
        /// Writes the text form of a native NodePath to the out parameter.
        /// </summary>
        public static partial void NodePathAsString(out GodotString dest, scoped in GodotNodePath np);

        /// <summary>
        /// Creates a native PackedByteArray with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedByteArray PackedByteArrayNewMemCopy(byte* src,
            int length);

        /// <summary>
        /// Creates a native PackedInt32Array with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedInt32Array PackedInt32ArrayNewMemCopy(int* src,
            int length);

        /// <summary>
        /// Creates a native PackedInt64Array with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedInt64Array PackedInt64ArrayNewMemCopy(long* src,
            int length);

        /// <summary>
        /// Creates a native PackedFloat32Array with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedFloat32Array PackedFloat32ArrayNewMemCopy(float* src,
            int length);

        /// <summary>
        /// Creates a native PackedFloat64Array with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedFloat64Array PackedFloat64ArrayNewMemCopy(double* src,
            int length);

        /// <summary>
        /// Creates a native PackedVector2Array with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedVector2Array PackedVector2ArrayNewMemCopy(Vector2* src,
            int length);

        /// <summary>
        /// Creates a native PackedVector3Array with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedVector3Array PackedVector3ArrayNewMemCopy(Vector3* src,
            int length);

        /// <summary>
        /// Creates a native PackedVector4Array with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedVector4Array PackedVector4ArrayNewMemCopy(Vector4* src,
            int length);

        /// <summary>
        /// Creates a native PackedColorArray with a copy of <paramref name="length"/> elements from <paramref name="src"/>. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedColorArray PackedColorArrayNewMemCopy(Color* src,
            int length);

        /// <summary>
        /// Appends a String to a native PackedStringArray.
        /// </summary>
        public static partial void PackedStringArrayAdd(ref GodotPackedStringArray dest,
            in GodotString element);

        /// <summary>
        /// Creates a native Callable that calls the managed delegate behind <paramref name="delegateHandle"/>.
        /// </summary>
        public static partial void CallableNewWithDelegate(IntPtr delegateHandle, IntPtr trampoline,
            IntPtr godotObject, out GodotCallable nativeCallable);

        internal static partial GodotBool CallableGetDataForMarshalling(scoped in GodotCallable nativeCallable,
            out IntPtr delegateHandle, out IntPtr trampoline, out IntPtr godotObject, out GodotStringName name);

        internal static partial GodotVariant CallableCall(scoped in GodotCallable nativeCallable,
            GodotVariant** args, int argCount, out GodotVariantCallError callError);

        internal static partial void CallableCallDeferred(in GodotCallable nativeCallable,
            GodotVariant** args, int argCount);

        internal static partial Color ColorFromOkHsl(float h, float s, float l, float alpha);

        internal static partial float ColorGetOkHslH(in Color self);

        internal static partial float ColorGetOkHslS(in Color self);

        internal static partial float ColorGetOkHslL(in Color self);

        // GDNative functions

        // gdnative.h

        /// <summary>
        /// Calls a native MethodBind with pointers to its arguments and return value (ptrcall); no Variant conversion happens.
        /// </summary>
        public static partial void MethodBindPtrcall(IntPtr methodBind, IntPtr instance, void** args,
            void* ret);

        /// <summary>
        /// Calls a native MethodBind with Variant arguments and returns the Variant result; the call error is written to the out parameter. The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotVariant MethodBindCall(IntPtr methodBind, IntPtr instance,
            GodotVariant** args, int argCount, out GodotVariantCallError callError);

        // variant.h

        /// <summary>
        /// Creates a native Variant holding a native StringName. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void
            VariantNewStringName(out GodotVariant dest, scoped in GodotStringName s);

        /// <summary>
        /// Creates a native Variant with a copy of another native Variant's value (collections and objects in it are shared, as in Godot). The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewCopy(out GodotVariant dest, scoped in GodotVariant src);

        /// <summary>
        /// Creates a native Variant holding a copy of a native NodePath. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewNodePath(out GodotVariant dest, scoped in GodotNodePath np);

        /// <summary>
        /// Creates a native Variant holding a reference to a native Object (a RefCounted object gains a reference). The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewObject(out GodotVariant dest, IntPtr godotObject);

        /// <summary>
        /// Creates a native Variant holding a copy of a native Transform2D. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewTransform2d(out GodotVariant dest, scoped in Transform2D t2d);

        /// <summary>
        /// Creates a native Variant holding a copy of a native Basis. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewBasis(out GodotVariant dest, scoped in Basis basis);

        /// <summary>
        /// Creates a native Variant holding a copy of a native Transform3D. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewTransform3d(out GodotVariant dest, scoped in Transform3D trans);

        /// <summary>
        /// Creates a native Variant holding a copy of a native Projection. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewProjection(out GodotVariant dest, scoped in Projection proj);

        /// <summary>
        /// Creates a native Variant holding a copy of a native AABB. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewAabb(out GodotVariant dest, scoped in Aabb aabb);

        /// <summary>
        /// Creates a native Variant that refers to the same dictionary as a native Dictionary; dictionaries are shared by reference, not copied. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewDictionary(out GodotVariant dest,
            scoped in GodotDictionary dict);

        /// <summary>
        /// Creates a native Variant that refers to the same array as a native Array; arrays are shared by reference, not copied. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewArray(out GodotVariant dest, scoped in GodotArray arr);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedByteArray. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedByteArray(out GodotVariant dest,
            scoped in GodotPackedByteArray pba);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedInt32Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedInt32Array(out GodotVariant dest,
            scoped in GodotPackedInt32Array pia);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedInt64Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedInt64Array(out GodotVariant dest,
            scoped in GodotPackedInt64Array pia);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedFloat32Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedFloat32Array(out GodotVariant dest,
            scoped in GodotPackedFloat32Array pra);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedFloat64Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedFloat64Array(out GodotVariant dest,
            scoped in GodotPackedFloat64Array pra);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedStringArray. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedStringArray(out GodotVariant dest,
            scoped in GodotPackedStringArray psa);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedVector2Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedVector2Array(out GodotVariant dest,
            scoped in GodotPackedVector2Array pv2a);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedVector3Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedVector3Array(out GodotVariant dest,
            scoped in GodotPackedVector3Array pv3a);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedVector4Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedVector4Array(out GodotVariant dest,
            scoped in GodotPackedVector4Array pv4a);

        /// <summary>
        /// Creates a native Variant holding a copy of a native PackedColorArray. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void VariantNewPackedColorArray(out GodotVariant dest,
            scoped in GodotPackedColorArray pca);

        /// <summary>
        /// Converts a native Variant to bool by Godot's Variant rules (the stored value if it is a bool, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial GodotBool VariantAsBool(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to int by Godot's Variant rules (the stored value if it is a int, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Int64 VariantAsInt(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to float by Godot's Variant rules (the stored value if it is a float, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial double VariantAsFloat(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to String by Godot's Variant rules (the stored value if it is a String, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotString VariantAsString(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Vector2 by Godot's Variant rules (the stored value if it is a Vector2, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Vector2 VariantAsVector2(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Vector2i by Godot's Variant rules (the stored value if it is a Vector2i, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Vector2I VariantAsVector2i(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Rect2 by Godot's Variant rules (the stored value if it is a Rect2, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Rect2 VariantAsRect2(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Rect2i by Godot's Variant rules (the stored value if it is a Rect2i, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Rect2I VariantAsRect2i(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Vector3 by Godot's Variant rules (the stored value if it is a Vector3, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Vector3 VariantAsVector3(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Vector3i by Godot's Variant rules (the stored value if it is a Vector3i, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Vector3I VariantAsVector3i(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Transform2D by Godot's Variant rules (the stored value if it is a Transform2D, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Transform2D VariantAsTransform2d(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Vector4 by Godot's Variant rules (the stored value if it is a Vector4, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Vector4 VariantAsVector4(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Vector4i by Godot's Variant rules (the stored value if it is a Vector4i, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Vector4I VariantAsVector4i(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Plane by Godot's Variant rules (the stored value if it is a Plane, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Plane VariantAsPlane(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Quaternion by Godot's Variant rules (the stored value if it is a Quaternion, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Quaternion VariantAsQuaternion(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to AABB by Godot's Variant rules (the stored value if it is a AABB, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Aabb VariantAsAabb(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Basis by Godot's Variant rules (the stored value if it is a Basis, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Basis VariantAsBasis(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Transform3D by Godot's Variant rules (the stored value if it is a Transform3D, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Transform3D VariantAsTransform3d(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Projection by Godot's Variant rules (the stored value if it is a Projection, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Projection VariantAsProjection(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Color by Godot's Variant rules (the stored value if it is a Color, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Color VariantAsColor(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to StringName by Godot's Variant rules (the stored value if it is a StringName, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotStringName VariantAsStringName(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to NodePath by Godot's Variant rules (the stored value if it is a NodePath, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotNodePath VariantAsNodePath(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to RID by Godot's Variant rules (the stored value if it is a RID, a converted value where a conversion exists, otherwise the default value).
        /// </summary>
        public static partial Rid VariantAsRid(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Callable by Godot's Variant rules (the stored value if it is a Callable, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotCallable VariantAsCallable(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Signal by Godot's Variant rules (the stored value if it is a Signal, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotSignal VariantAsSignal(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Dictionary by Godot's Variant rules (the stored value if it is a Dictionary, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotDictionary VariantAsDictionary(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to Array by Godot's Variant rules (the stored value if it is a Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotArray VariantAsArray(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedByteArray by Godot's Variant rules (the stored value if it is a PackedByteArray, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedByteArray VariantAsPackedByteArray(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedInt32Array by Godot's Variant rules (the stored value if it is a PackedInt32Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedInt32Array VariantAsPackedInt32Array(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedInt64Array by Godot's Variant rules (the stored value if it is a PackedInt64Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedInt64Array VariantAsPackedInt64Array(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedFloat32Array by Godot's Variant rules (the stored value if it is a PackedFloat32Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedFloat32Array VariantAsPackedFloat32Array(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedFloat64Array by Godot's Variant rules (the stored value if it is a PackedFloat64Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedFloat64Array VariantAsPackedFloat64Array(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedStringArray by Godot's Variant rules (the stored value if it is a PackedStringArray, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedStringArray VariantAsPackedStringArray(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedVector2Array by Godot's Variant rules (the stored value if it is a PackedVector2Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedVector2Array VariantAsPackedVector2Array(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedVector3Array by Godot's Variant rules (the stored value if it is a PackedVector3Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedVector3Array VariantAsPackedVector3Array(scoped in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedVector4Array by Godot's Variant rules (the stored value if it is a PackedVector4Array, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedVector4Array VariantAsPackedVector4Array(
            in GodotVariant self);

        /// <summary>
        /// Converts a native Variant to PackedColorArray by Godot's Variant rules (the stored value if it is a PackedColorArray, a converted value where a conversion exists, otherwise the default value). The caller owns the result and must dispose it.
        /// </summary>
        public static partial GodotPackedColorArray VariantAsPackedColorArray(scoped in GodotVariant self);

        /// <summary>
        /// Returns whether two native Variants are equal by Godot's <c>==</c> operator.
        /// </summary>
        public static partial GodotBool VariantEquals(scoped in GodotVariant a, scoped in GodotVariant b);

        // string.h

        /// <summary>
        /// Creates a native String from the null-terminated UTF-16 characters at <paramref name="contents"/>.
        /// </summary>
        public static partial void StringNewWithUtf16Chars(out GodotString dest, char* contents);

        // string_name.h

        /// <summary>
        /// Creates a native StringName that refers to the same interned name as another. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void StringNameNewCopy(out GodotStringName dest,
            scoped in GodotStringName src);

        // node_path.h

        /// <summary>
        /// Creates a native NodePath that copies another. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void NodePathNewCopy(out GodotNodePath dest, scoped in GodotNodePath src);

        // array.h

        /// <summary>
        /// Creates an empty native Array. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void ArrayNew(out GodotArray dest);

        /// <summary>
        /// Creates a native Array that refers to the same array as another (Godot arrays are shared by reference). The caller owns the result and must dispose it.
        /// </summary>
        public static partial void ArrayNewCopy(out GodotArray dest, scoped in GodotArray src);

        /// <summary>
        /// Returns a writable pointer to the first element of a native Array.
        /// </summary>
        public static partial GodotVariant* ArrayPtrw(ref GodotArray self);

        // dictionary.h

        /// <summary>
        /// Creates an empty native Dictionary. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void DictionaryNew(out GodotDictionary dest);

        /// <summary>
        /// Creates a native Dictionary that refers to the same dictionary as another (Godot dictionaries are shared by reference). The caller owns the result and must dispose it.
        /// </summary>
        public static partial void DictionaryNewCopy(out GodotDictionary dest,
            scoped in GodotDictionary src);

        // destroy functions

        /// <summary>
        /// Releases a native PackedByteArray and the memory it owns.
        /// </summary>
        public static partial void PackedByteArrayDestroy(ref GodotPackedByteArray self);

        /// <summary>
        /// Releases a native PackedInt32Array and the memory it owns.
        /// </summary>
        public static partial void PackedInt32ArrayDestroy(ref GodotPackedInt32Array self);

        /// <summary>
        /// Releases a native PackedInt64Array and the memory it owns.
        /// </summary>
        public static partial void PackedInt64ArrayDestroy(ref GodotPackedInt64Array self);

        /// <summary>
        /// Releases a native PackedFloat32Array and the memory it owns.
        /// </summary>
        public static partial void PackedFloat32ArrayDestroy(ref GodotPackedFloat32Array self);

        /// <summary>
        /// Releases a native PackedFloat64Array and the memory it owns.
        /// </summary>
        public static partial void PackedFloat64ArrayDestroy(ref GodotPackedFloat64Array self);

        /// <summary>
        /// Releases a native PackedStringArray and the memory it owns.
        /// </summary>
        public static partial void PackedStringArrayDestroy(ref GodotPackedStringArray self);

        /// <summary>
        /// Releases a native PackedVector2Array and the memory it owns.
        /// </summary>
        public static partial void PackedVector2ArrayDestroy(ref GodotPackedVector2Array self);

        /// <summary>
        /// Releases a native PackedVector3Array and the memory it owns.
        /// </summary>
        public static partial void PackedVector3ArrayDestroy(ref GodotPackedVector3Array self);

        /// <summary>
        /// Releases a native PackedVector4Array and the memory it owns.
        /// </summary>
        public static partial void PackedVector4ArrayDestroy(ref GodotPackedVector4Array self);

        /// <summary>
        /// Releases a native PackedColorArray and the memory it owns.
        /// </summary>
        public static partial void PackedColorArrayDestroy(ref GodotPackedColorArray self);

        /// <summary>
        /// Releases a native Variant and the memory it owns.
        /// </summary>
        public static partial void VariantDestroy(ref GodotVariant self);

        /// <summary>
        /// Releases a native String and the memory it owns.
        /// </summary>
        public static partial void StringDestroy(ref GodotString self);

        /// <summary>
        /// Releases a native StringName and the memory it owns.
        /// </summary>
        public static partial void StringNameDestroy(ref GodotStringName self);

        /// <summary>
        /// Releases a native NodePath and the memory it owns.
        /// </summary>
        public static partial void NodePathDestroy(ref GodotNodePath self);

        /// <summary>
        /// Releases a native Signal and the memory it owns.
        /// </summary>
        public static partial void SignalDestroy(ref GodotSignal self);

        /// <summary>
        /// Releases a native Callable and the memory it owns.
        /// </summary>
        public static partial void CallableDestroy(ref GodotCallable self);

        /// <summary>
        /// Releases a native Array and the memory it owns.
        /// </summary>
        public static partial void ArrayDestroy(ref GodotArray self);

        /// <summary>
        /// Releases a native Dictionary and the memory it owns.
        /// </summary>
        public static partial void DictionaryDestroy(ref GodotDictionary self);

        // Array

        /// <summary>
        /// Runs Godot's <c>Array.add()</c> on a native Array.
        /// </summary>
        public static partial int ArrayAdd(ref GodotArray self, in GodotVariant item);

        /// <summary>
        /// Appends all elements of a native Array to another.
        /// </summary>
        public static partial int ArrayAddRange(ref GodotArray self, in GodotArray collection);

        /// <summary>
        /// Runs Godot's <c>Array.binary_search()</c> on a native Array.
        /// </summary>
        public static partial int ArrayBinarySearch(ref GodotArray self, int index, int count, in GodotVariant value);

        /// <summary>
        /// Runs Godot's <c>Array.duplicate()</c> on a native Array.
        /// </summary>
        public static partial void ArrayDuplicate(scoped ref GodotArray self, GodotBool deep, out GodotArray dest);

        /// <summary>
        /// Runs Godot's <c>Array.fill()</c> on a native Array.
        /// </summary>
        public static partial void ArrayFill(ref GodotArray self, in GodotVariant value);

        /// <summary>
        /// Runs Godot's <c>Array.index_of()</c> on a native Array.
        /// </summary>
        public static partial int ArrayIndexOf(ref GodotArray self, in GodotVariant item, int index = 0);

        /// <summary>
        /// Runs Godot's <c>Array.insert()</c> on a native Array.
        /// </summary>
        public static partial void ArrayInsert(ref GodotArray self, int index, in GodotVariant item);

        /// <summary>
        /// Runs Godot's <c>Array.last_index_of()</c> on a native Array.
        /// </summary>
        public static partial int ArrayLastIndexOf(ref GodotArray self, in GodotVariant item, int index);

        /// <summary>
        /// Runs Godot's <c>Array.make_read_only()</c> on a native Array.
        /// </summary>
        public static partial void ArrayMakeReadOnly(ref GodotArray self);

        /// <summary>
        /// Makes a native Array typed: its elements must be of the given Variant type, class and script.
        /// </summary>
        public static partial void ArraySetTyped(
            ref GodotArray self,
            uint elemType,
            in GodotStringName elemClassName,
            in GodotRef elemScript);

        /// <summary>
        /// Returns whether a native Array is typed.
        /// </summary>
        public static partial GodotBool ArrayIsTyped(ref GodotArray self);

        /// <summary>
        /// Runs Godot's <c>Array.max()</c> on a native Array.
        /// </summary>
        public static partial void ArrayMax(scoped ref GodotArray self, out GodotVariant value);

        /// <summary>
        /// Runs Godot's <c>Array.min()</c> on a native Array.
        /// </summary>
        public static partial void ArrayMin(scoped ref GodotArray self, out GodotVariant value);

        /// <summary>
        /// Runs Godot's <c>Array.pick_random()</c> on a native Array.
        /// </summary>
        public static partial void ArrayPickRandom(scoped ref GodotArray self, out GodotVariant value);

        /// <summary>
        /// Returns whether two native Arrays have equal elements, comparing nested collections by content.
        /// </summary>
        public static partial GodotBool ArrayRecursiveEqual(ref GodotArray self, in GodotArray other);

        /// <summary>
        /// Runs Godot's <c>Array.remove_at()</c> on a native Array.
        /// </summary>
        public static partial void ArrayRemoveAt(ref GodotArray self, int index);

        /// <summary>
        /// Runs Godot's <c>Array.resize()</c> on a native Array.
        /// </summary>
        public static partial Error ArrayResize(ref GodotArray self, int newSize);

        /// <summary>
        /// Runs Godot's <c>Array.reverse()</c> on a native Array.
        /// </summary>
        public static partial void ArrayReverse(ref GodotArray self);

        /// <summary>
        /// Runs Godot's <c>Array.shuffle()</c> on a native Array.
        /// </summary>
        public static partial void ArrayShuffle(ref GodotArray self);

        /// <summary>
        /// Runs Godot's <c>Array.slice()</c> on a native Array.
        /// </summary>
        public static partial void ArraySlice(scoped ref GodotArray self, int start, int end,
            int step, GodotBool deep, out GodotArray dest);

        /// <summary>
        /// Runs Godot's <c>Array.sort()</c> on a native Array.
        /// </summary>
        public static partial void ArraySort(ref GodotArray self);

        /// <summary>
        /// Runs Godot's <c>Array.to_string()</c> on a native Array.
        /// </summary>
        public static partial void ArrayToString(ref GodotArray self, out GodotString str);

        /// <summary>
        /// Compresses a native PackedByteArray, as Godot's <c>PackedByteArray.compress()</c> does.
        /// </summary>
        public static partial void PackedByteArrayCompress(scoped in GodotPackedByteArray src, int mode, out GodotPackedByteArray dst);

        /// <summary>
        /// Decompresses a native PackedByteArray to a known size, as Godot's <c>PackedByteArray.decompress()</c> does.
        /// </summary>
        public static partial void PackedByteArrayDecompress(scoped in GodotPackedByteArray src, long bufferSize, int mode, out GodotPackedByteArray dst);

        /// <summary>
        /// Decompresses a native PackedByteArray of unknown size, as Godot's <c>PackedByteArray.decompress_dynamic()</c> does.
        /// </summary>
        public static partial void PackedByteArrayDecompressDynamic(scoped in GodotPackedByteArray src, long bufferSize, int mode, out GodotPackedByteArray dst);

        // Dictionary

        /// <summary>
        /// Looks up a key in a native Dictionary; returns whether it exists and writes its value to the out parameter.
        /// </summary>
        public static partial GodotBool DictionaryTryGetValue(scoped ref GodotDictionary self,
            scoped in GodotVariant key,
            out GodotVariant value);

        /// <summary>
        /// Sets the value of a key in a native Dictionary, adding the key if needed.
        /// </summary>
        public static partial void DictionarySetValue(ref GodotDictionary self, in GodotVariant key,
            in GodotVariant value);

        /// <summary>
        /// Runs Godot's <c>Dictionary.keys()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryKeys(scoped ref GodotDictionary self, out GodotArray dest);

        /// <summary>
        /// Runs Godot's <c>Dictionary.values()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryValues(scoped ref GodotDictionary self, out GodotArray dest);

        /// <summary>
        /// Returns the number of entries in a native Dictionary.
        /// </summary>
        public static partial int DictionaryCount(ref GodotDictionary self);

        /// <summary>
        /// Writes the key and value at an index of a native Dictionary's insertion order to the out parameters.
        /// </summary>
        public static partial void DictionaryKeyValuePairAt(scoped ref GodotDictionary self, int index,
            out GodotVariant key, out GodotVariant value);

        /// <summary>
        /// Adds a key and value to a native Dictionary.
        /// </summary>
        public static partial void DictionaryAdd(ref GodotDictionary self, in GodotVariant key,
            in GodotVariant value);

        /// <summary>
        /// Runs Godot's <c>Dictionary.clear()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryClear(ref GodotDictionary self);

        /// <summary>
        /// Runs Godot's <c>Dictionary.contains_key()</c> on a native Dictionary.
        /// </summary>
        public static partial GodotBool DictionaryContainsKey(ref GodotDictionary self,
            in GodotVariant key);

        /// <summary>
        /// Runs Godot's <c>Dictionary.duplicate()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryDuplicate(scoped ref GodotDictionary self, GodotBool deep,
            out GodotDictionary dest);

        /// <summary>
        /// Runs Godot's <c>Dictionary.merge()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryMerge(ref GodotDictionary self, in GodotDictionary dictionary, GodotBool overwrite);

        /// <summary>
        /// Returns whether two native Dictionaries have equal entries, comparing nested collections by content.
        /// </summary>
        public static partial GodotBool DictionaryRecursiveEqual(ref GodotDictionary self, in GodotDictionary other);

        /// <summary>
        /// Runs Godot's <c>Dictionary.remove_key()</c> on a native Dictionary.
        /// </summary>
        public static partial GodotBool DictionaryRemoveKey(ref GodotDictionary self,
            in GodotVariant key);

        /// <summary>
        /// Runs Godot's <c>Dictionary.make_read_only()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryMakeReadOnly(ref GodotDictionary self);

        /// <summary>
        /// Makes a native Dictionary typed: its keys and values must be of the given Variant types, classes and scripts.
        /// </summary>
        public static partial void DictionarySetTyped(
            ref GodotDictionary self,
            uint keyType,
            in GodotStringName keyClassName,
            in GodotRef keyScript,
            uint valueType,
            in GodotStringName valueClassName,
            in GodotRef valueScript);

        /// <summary>
        /// Runs Godot's <c>Dictionary.is_typed_key()</c> on a native Dictionary.
        /// </summary>
        public static partial GodotBool DictionaryIsTypedKey(ref GodotDictionary self);

        /// <summary>
        /// Runs Godot's <c>Dictionary.is_typed_value()</c> on a native Dictionary.
        /// </summary>
        public static partial GodotBool DictionaryIsTypedValue(ref GodotDictionary self);

        /// <summary>
        /// Runs Godot's <c>Dictionary.get_typed_key_builtin()</c> on a native Dictionary.
        /// </summary>
        public static partial uint DictionaryGetTypedKeyBuiltin(ref GodotDictionary self);

        /// <summary>
        /// Runs Godot's <c>Dictionary.get_typed_value_builtin()</c> on a native Dictionary.
        /// </summary>
        public static partial uint DictionaryGetTypedValueBuiltin(ref GodotDictionary self);

        /// <summary>
        /// Runs Godot's <c>Dictionary.get_typed_key_class_name()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryGetTypedKeyClassName(ref GodotDictionary self, out GodotStringName dest);

        /// <summary>
        /// Runs Godot's <c>Dictionary.get_typed_value_class_name()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryGetTypedValueClassName(ref GodotDictionary self, out GodotStringName dest);

        /// <summary>
        /// Runs Godot's <c>Dictionary.get_typed_key_script()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryGetTypedKeyScript(ref GodotDictionary self, out GodotVariant dest);

        /// <summary>
        /// Runs Godot's <c>Dictionary.get_typed_value_script()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryGetTypedValueScript(ref GodotDictionary self, out GodotVariant dest);

        /// <summary>
        /// Runs Godot's <c>Dictionary.to_string()</c> on a native Dictionary.
        /// </summary>
        public static partial void DictionaryToString(scoped ref GodotDictionary self, out GodotString str);

        // StringExtensions

        /// <summary>
        /// Runs Godot's <c>String.simplify_path()</c> on a native String.
        /// </summary>
        public static partial void StringSimplifyPath(scoped in GodotString self,
            out GodotString simplifiedPath);

        /// <summary>
        /// Runs Godot's <c>String.capitalize()</c> on a native String.
        /// </summary>
        public static partial void StringCapitalize(scoped in GodotString self,
            out GodotString capitalized);

        /// <summary>
        /// Runs Godot's <c>String.to_camel_case()</c> on a native String.
        /// </summary>
        public static partial void StringToCamelCase(scoped in GodotString self,
            out GodotString camelCase);

        /// <summary>
        /// Runs Godot's <c>String.to_pascal_case()</c> on a native String.
        /// </summary>
        public static partial void StringToPascalCase(scoped in GodotString self,
            out GodotString pascalCase);

        /// <summary>
        /// Runs Godot's <c>String.to_snake_case()</c> on a native String.
        /// </summary>
        public static partial void StringToSnakeCase(scoped in GodotString self,
            out GodotString snakeCase);

        /// <summary>
        /// Runs Godot's <c>String.to_kebab_case()</c> on a native String.
        /// </summary>
        public static partial void StringToKebabCase(scoped in GodotString self,
            out GodotString kebabCase);

        /// <summary>
        /// Runs Godot's <c>String.casecmp_to()</c>: compares two native Strings by Unicode code point and returns -1, 0 or 1.
        /// </summary>
        public static partial int StringCasecmpTo(scoped in GodotString self, scoped in GodotString to);

        /// <summary>
        /// Runs Godot's <c>String.nocasecmp_to()</c>: compares two native Strings by code point after converting both to
        /// upper case with the engine's case table, and returns -1, 0 or 1.
        /// </summary>
        public static partial int StringNocasecmpTo(scoped in GodotString self, scoped in GodotString to);

        // NodePath

        /// <summary>
        /// Returns a native NodePath with all names turned into subnames, as Godot's <c>NodePath.get_as_property_path()</c> does. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void NodePathGetAsPropertyPath(in GodotNodePath self,
            ref GodotNodePath dest);

        /// <summary>
        /// Runs Godot's <c>NodePath.get_concatenated_names()</c> on a native NodePath.
        /// </summary>
        public static partial void NodePathGetConcatenatedNames(scoped in GodotNodePath self,
            out GodotString names);

        /// <summary>
        /// Runs Godot's <c>NodePath.get_concatenated_subnames()</c> on a native NodePath.
        /// </summary>
        public static partial void NodePathGetConcatenatedSubnames(scoped in GodotNodePath self,
            out GodotString subnames);

        /// <summary>
        /// Runs Godot's <c>NodePath.get_name()</c> on a native NodePath.
        /// </summary>
        public static partial void NodePathGetName(scoped in GodotNodePath self, int idx,
            out GodotString name);

        /// <summary>
        /// Runs Godot's <c>NodePath.get_name_count()</c> on a native NodePath.
        /// </summary>
        public static partial int NodePathGetNameCount(in GodotNodePath self);

        /// <summary>
        /// Runs Godot's <c>NodePath.get_subname()</c> on a native NodePath.
        /// </summary>
        public static partial void NodePathGetSubname(scoped in GodotNodePath self, int idx,
            out GodotString subname);

        /// <summary>
        /// Runs Godot's <c>NodePath.get_subname_count()</c> on a native NodePath.
        /// </summary>
        public static partial int NodePathGetSubnameCount(in GodotNodePath self);

        /// <summary>
        /// Runs Godot's <c>NodePath.slice()</c> on a native NodePath. The caller owns the result and must dispose it.
        /// </summary>
        public static partial void NodePathSlice(scoped in GodotNodePath self, int begin, int end,
            out GodotNodePath result);

        /// <summary>
        /// Runs Godot's <c>NodePath.is_absolute()</c> on a native NodePath.
        /// </summary>
        public static partial GodotBool NodePathIsAbsolute(in GodotNodePath self);

        /// <summary>
        /// Returns whether two native NodePaths are equal.
        /// </summary>
        public static partial GodotBool NodePathEquals(in GodotNodePath self, in GodotNodePath other);

        /// <summary>
        /// Returns the hash of a native NodePath.
        /// </summary>
        public static partial int NodePathHash(in GodotNodePath self);

        // GD, etc

        internal static partial void BytesToVar(scoped in GodotPackedByteArray bytes,
            GodotBool allowObjects,
            out GodotVariant ret);

        internal static partial void Convert(scoped in GodotVariant what, int type,
            out GodotVariant ret);

        internal static partial int Hash(in GodotVariant variant);

        internal static partial IntPtr InstanceFromId(ulong instanceId);

        internal static partial void Print(in GodotString what);

        /// <summary>
        /// Prints <paramref name="what"/> to the output with BBCode formatting, as <c>print_rich()</c> does.
        /// </summary>
        public static partial void PrintRich(in GodotString what);

        internal static partial void Printerr(in GodotString what);

        internal static partial void Printraw(in GodotString what);

        internal static partial void Prints(in GodotString what);

        internal static partial void Printt(in GodotString what);

        internal static partial float Randf();

        internal static partial uint Randi();

        internal static partial void Randomize();

        internal static partial double RandfRange(double from, double to);

        internal static partial double Randfn(double mean, double deviation);

        internal static partial int RandiRange(int from, int to);

        internal static partial uint RandFromSeed(ulong seed, out ulong newSeed);

        internal static partial void Seed(ulong seed);

        internal static partial void Weakref(IntPtr godotObject, out GodotRef weakRef);

        internal static partial void StrToVar(scoped in GodotString str, out GodotVariant ret);

        internal static partial void VarToBytes(scoped in GodotVariant what, GodotBool fullObjects,
            out GodotPackedByteArray bytes);

        internal static partial void VarToStr(scoped in GodotVariant variant, out GodotString ret);

        internal static partial void ErrPrintError(in GodotString function, in GodotString file, int line, in GodotString error, in GodotString message = default, GodotBool editorNotify = GodotBool.False, GodotErrorHandlerType type = GodotErrorHandlerType.ErrHandlerError);

        // Object

        /// <summary>
        /// Returns the text form of a native Object, as Godot's <c>Object.to_string()</c> does.
        /// </summary>
        public static partial void ObjectToString(IntPtr godotObject, out GodotString str);
    }
}
