using System;
using System.Runtime.InteropServices;
using Godot.NativeInterop;

namespace Godot.Bridge
{
    internal static class CSharpInstanceBridge
    {
        [UnmanagedCallersOnly]
        internal static unsafe GodotBool Call(IntPtr godotObjectGCHandle, GodotStringName* method,
            GodotVariant** args, int argCount, GodotVariantCallError* refCallError, GodotVariant* outRet)
        {
            try
            {
                var godotObject = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                {
                    *outRet = default;
                    (*refCallError).Error = GodotVariantCallErrorCode.CallErrorInstanceIsNull;
                    return GodotBool.False;
                }

                bool methodInvoked = godotObject.InvokeGodotClassMethod(CustomUnsafe.AsRef(method),
                    new NativeVariantPtrArgs(args, argCount), out GodotVariant retValue);

                if (!methodInvoked)
                {
                    *outRet = default;
                    // This is important, as it tells Object::call that no method was called.
                    // Otherwise, it would prevent Object::call from calling native methods.
                    (*refCallError).Error = GodotVariantCallErrorCode.CallErrorInvalidMethod;
                    return GodotBool.False;
                }

                *outRet = retValue;
                return GodotBool.True;
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                *outRet = default;
                return GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe GodotBool Set(IntPtr godotObjectGCHandle, GodotStringName* name, GodotVariant* value)
        {
            try
            {
                var godotObject = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                    throw new InvalidOperationException("Godot Object instance is null.");

                if (godotObject.SetGodotClassPropertyValue(CustomUnsafe.AsRef(name), CustomUnsafe.AsRef(value)))
                {
                    return GodotBool.True;
                }

                if (!godotObject.HasGodotClassMethod(GodotObject.MethodName._Set.NativeValue.DangerousSelfRef))
                {
                    return GodotBool.False;
                }

                var nameManaged = StringName.CreateTakingOwnershipOfDisposableValue(
                    NativeFuncs.StringNameNewCopy(CustomUnsafe.AsRef(name)));

                Variant valueManaged = Variant.CreateCopyingBorrowed(*value);

                return godotObject._Set(nameManaged, valueManaged).ToGodotBool();
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                return GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe GodotBool Get(IntPtr godotObjectGCHandle, GodotStringName* name,
            GodotVariant* outRet)
        {
            try
            {
                var godotObject = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                    throw new InvalidOperationException("Godot Object instance is null.");

                // Properties
                if (godotObject.GetGodotClassPropertyValue(CustomUnsafe.AsRef(name), out GodotVariant outRetValue))
                {
                    *outRet = outRetValue;
                    return GodotBool.True;
                }

                // Signals
                if (godotObject.HasGodotClassSignal(CustomUnsafe.AsRef(name)))
                {
                    GodotSignal signal = new GodotSignal(NativeFuncs.StringNameNewCopy(*name),
                        godotObject.GetInstanceId());
                    *outRet = VariantUtils.CreateFromSignalTakingOwnershipOfDisposableValue(signal);
                    return GodotBool.True;
                }

                // Methods
                if (godotObject.HasGodotClassMethod(CustomUnsafe.AsRef(name)))
                {
                    GodotCallable method = new GodotCallable(NativeFuncs.StringNameNewCopy(*name),
                        godotObject.GetInstanceId());
                    *outRet = VariantUtils.CreateFromCallableTakingOwnershipOfDisposableValue(method);
                    return GodotBool.True;
                }

                if (!godotObject.HasGodotClassMethod(GodotObject.MethodName._Get.NativeValue.DangerousSelfRef))
                {
                    return GodotBool.False;
                }

                var nameManaged = StringName.CreateTakingOwnershipOfDisposableValue(
                    NativeFuncs.StringNameNewCopy(CustomUnsafe.AsRef(name)));

                Variant ret = godotObject._Get(nameManaged);

                if (ret.VariantType == Variant.Type.Nil)
                {
                    *outRet = default;
                    return GodotBool.False;
                }

                *outRet = ret.CopyNativeVariant();
                return GodotBool.True;
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                *outRet = default;
                return GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe GodotBool CallViaTrampoline(
            MethodTrampolineDelegate methodTrampoline,
            IntPtr godotObjectGCHandle, GodotVariant** args, int argCount,
            GodotVariantCallError* refCallError, GodotVariant* outRet)
        {
            try
            {
                object godotObject = GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                {
                    *outRet = default;
                    (*refCallError).Error = GodotVariantCallErrorCode.CallErrorInstanceIsNull;
                    return GodotBool.False;
                }

                *outRet = methodTrampoline(godotObject, new NativeVariantPtrArgs(args, argCount), ref *refCallError);
                return GodotBool.True;
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                *outRet = default;
                return GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe GodotBool SetViaTrampoline(
            PropertySetterTrampolineDelegate setterTrampoline,
            IntPtr godotObjectGCHandle, GodotVariant* value)
        {
            try
            {
                object godotObject = GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                    throw new InvalidOperationException("Godot Object instance is null.");

                setterTrampoline(godotObject, *value);
                return GodotBool.True;
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                return GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe GodotBool GetViaTrampoline(
            PropertyGetterTrampolineDelegate getterTrampoline,
            IntPtr godotObjectGCHandle, GodotVariant* outRet)
        {
            try
            {
                object godotObject = GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                    throw new InvalidOperationException("Godot Object instance is null.");

                *outRet = getterTrampoline(godotObject);
                return GodotBool.True;
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                *outRet = default;
                return GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static void CallDispose(IntPtr godotObjectGCHandle, GodotBool okIfNull)
        {
            try
            {
                var godotObject = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (okIfNull.ToBool())
                    godotObject?.Dispose();
                else
                    godotObject!.Dispose();
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe void CallToString(IntPtr godotObjectGCHandle, GodotString* outRes, GodotBool* outValid)
        {
            try
            {
                var self = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (self == null)
                {
                    *outRes = default;
                    *outValid = GodotBool.False;
                    return;
                }

                var resultStr = self.ToString();

                if (resultStr == null)
                {
                    *outRes = default;
                    *outValid = GodotBool.False;
                    return;
                }

                *outRes = Marshaling.ConvertStringToNative(resultStr);
                *outValid = GodotBool.True;
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                *outRes = default;
                *outValid = GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe GodotBool HasMethodUnknownParams(IntPtr godotObjectGCHandle, GodotStringName* method)
        {
            try
            {
                var godotObject = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                    return GodotBool.False;

                return godotObject.HasGodotClassMethod(CustomUnsafe.AsRef(method)).ToGodotBool();
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                return GodotBool.False;
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe void SerializeState(
            IntPtr godotObjectGCHandle,
            GodotDictionary* propertiesState,
            GodotDictionary* signalEventsState
        )
        {
            try
            {
                var godotObject = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                    return;

                // Call OnBeforeSerialize

                if (godotObject is ISerializationListener serializationListener)
                    serializationListener.OnBeforeSerialize();

                // Save instance state

                using var info = GodotSerializationInfo.CreateCopyingBorrowed(
                    *propertiesState, *signalEventsState);

                godotObject.SaveGodotObjectData(info);
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
            }
        }

        [UnmanagedCallersOnly]
        internal static unsafe void DeserializeState(
            IntPtr godotObjectGCHandle,
            GodotDictionary* propertiesState,
            GodotDictionary* signalEventsState
        )
        {
            try
            {
                var godotObject = (GodotObject)GCHandle.FromIntPtr(godotObjectGCHandle).Target;

                if (godotObject == null)
                    return;

                // Restore instance state

                using var info = GodotSerializationInfo.CreateCopyingBorrowed(
                    *propertiesState, *signalEventsState);

                godotObject.RestoreGodotObjectData(info);

                // Call OnAfterDeserialize

                if (godotObject is ISerializationListener serializationListener)
                    serializationListener.OnAfterDeserialize();
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
            }
        }
    }
}
