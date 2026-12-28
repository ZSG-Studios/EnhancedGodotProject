using System;
using System.Runtime.InteropServices;
using Godot.NativeInterop;

namespace Godot
{
    /// <summary>
    /// Awaits the next emission of a signal; the result is the signal's arguments.
    /// </summary>
    public class SignalAwaiter : IAwaiter<Variant[]>, IAwaitable<Variant[]>
    {
        private bool _completed;
        private Variant[] _result;
        private Action _continuation;

        /// <summary>
        /// Connects to the signal <paramref name="signal"/> of <paramref name="source"/> for one emission. The connection is bound to <paramref name="target"/>, so it is dropped if <paramref name="target"/> is freed.
        /// </summary>
        public SignalAwaiter(GodotObject source, StringName signal, GodotObject target)
        {
            var awaiterGcHandle = CustomGCHandle.AllocStrong(this);
            using GodotStringName signalSrc = NativeFuncs.StringNameNewCopy(
                (GodotStringName)(signal?.NativeValue ?? default));
            NativeFuncs.InternalSignalAwaiterConnect(GodotObject.GetPtr(source), in signalSrc,
                GodotObject.GetPtr(target), GCHandle.ToIntPtr(awaiterGcHandle));
        }

        /// <summary>
        /// Whether the signal has been emitted.
        /// </summary>
        public bool IsCompleted => _completed;

        /// <summary>
        /// Sets <paramref name="continuation"/> to run when the signal is emitted.
        /// </summary>
        public void OnCompleted(Action continuation)
        {
            _continuation = continuation;
        }

        /// <summary>
        /// Returns the arguments of the signal emission.
        /// </summary>
        public Variant[] GetResult() => _result;

        /// <summary>
        /// Returns this awaiter, so it can be awaited directly.
        /// </summary>
        public IAwaiter<Variant[]> GetAwaiter() => this;

        [UnmanagedCallersOnly]
        internal static unsafe void SignalCallback(IntPtr awaiterGCHandlePtr, GodotVariant** args, int argCount,
            GodotBool* outAwaiterIsNull)
        {
            try
            {
                var awaiter = (SignalAwaiter)GCHandle.FromIntPtr(awaiterGCHandlePtr).Target;

                if (awaiter == null)
                {
                    *outAwaiterIsNull = GodotBool.True;
                    return;
                }

                *outAwaiterIsNull = GodotBool.False;

                awaiter._completed = true;

                if (argCount > 0)
                {
                    Variant[] signalArgs = new Variant[argCount];

                    for (int i = 0; i < argCount; i++)
                        signalArgs[i] = Variant.CreateCopyingBorrowed(*args[i]);

                    awaiter._result = signalArgs;
                }
                else
                {
                    awaiter._result = [];
                }

                awaiter._continuation?.Invoke();
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
                *outAwaiterIsNull = GodotBool.False;
            }
        }
    }
}
