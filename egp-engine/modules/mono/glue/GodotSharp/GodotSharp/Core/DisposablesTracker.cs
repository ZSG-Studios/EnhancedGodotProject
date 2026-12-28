using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
using Godot.NativeInterop;

#nullable enable

namespace Godot
{
    internal static class DisposablesTracker
    {
        [UnmanagedCallersOnly]
        internal static void OnGodotShuttingDown()
        {
            try
            {
                OnGodotShuttingDownImpl();
            }
            catch (Exception e)
            {
                ExceptionUtils.LogException(e);
            }
        }

        private static void OnGodotShuttingDownImpl()
        {
            bool isStdoutVerbose;

            try
            {
                isStdoutVerbose = OS.IsStdOutVerbose();
            }
            catch (ObjectDisposedException)
            {
                // OS singleton already disposed. Maybe OnUnloading was called twice.
                isStdoutVerbose = false;
            }

            if (isStdoutVerbose)
                GD.Print("Unloading: Disposing tracked instances...");

            // Run the finalizers that are already queued while everything they may use is still alive:
            // the loops below also dispose the singletons.
            var waited = new Stopwatch();
            bool finalizersDone = WaitForPendingFinalizers(waited);

            // Dispose Godot Objects first, and only then dispose other disposables
            // like StringName, NodePath, Godot.Collections.Array/Dictionary, etc.
            // The Godot Object Dispose() method may need any of the later instances.

            foreach (WeakReference<GodotObject> item in GodotObjectInstances.Keys)
            {
                if (item.TryGetTarget(out GodotObject? self))
                    self.Dispose();
            }

            foreach (WeakReference<IDisposable> item in OtherInstances.Keys)
            {
                if (item.TryGetTarget(out IDisposable? self))
                    self.Dispose();
            }

            // An instance the garbage collector found unreachable since then is gone from its weak reference,
            // so the loops above skipped it, but its finalizer may not have run yet. .NET runs no finalizers
            // when the process exits, so without this wait its native value is never freed.
            finalizersDone = finalizersDone && WaitForPendingFinalizers(waited);

            if (!finalizersDone)
            {
                GD.PushWarning($"Quitting although .NET finalizers were still running after {FinalizerWaitLimitMs} ms. " +
                    "A finalizer (~ClassName) is blocked, waits for the main thread, or is very slow. " +
                    "Native memory it still holds may be reported as leaked.");
            }

            if (isStdoutVerbose)
                GD.Print("Unloading: Finished disposing tracked instances.");
        }

        // For all the waiting at exit together. Draining a queue of a million finalizers takes well under a
        // second, so only a finalizer that blocks should reach this, and a player does not yet take the quit
        // for a freeze.
        private const int FinalizerWaitLimitMs = 2000;

        // A finalizer of a game or addon can block for good, so the wait happens on a background thread
        // that the quit can walk away from. Returns false when the time ran out.
        private static bool WaitForPendingFinalizers(Stopwatch waited)
        {
            var waiter = new Thread(GC.WaitForPendingFinalizers) { IsBackground = true, Name = "Godot finalizer wait" };
            waited.Start();
            waiter.Start();
            bool done = waiter.Join((int)Math.Max(0, FinalizerWaitLimitMs - waited.ElapsedMilliseconds));
            waited.Stop();
            return done;
        }

        private static ConcurrentDictionary<WeakReference<GodotObject>, byte> GodotObjectInstances { get; } =
            new();

        private static ConcurrentDictionary<WeakReference<IDisposable>, byte> OtherInstances { get; } =
            new();

        public static WeakReference<GodotObject> RegisterGodotObject(GodotObject godotObject)
        {
            var weakReferenceToSelf = new WeakReference<GodotObject>(godotObject);
            GodotObjectInstances.TryAdd(weakReferenceToSelf, 0);
            return weakReferenceToSelf;
        }

        public static WeakReference<IDisposable> RegisterDisposable(IDisposable disposable)
        {
            var weakReferenceToSelf = new WeakReference<IDisposable>(disposable);
            OtherInstances.TryAdd(weakReferenceToSelf, 0);
            return weakReferenceToSelf;
        }

        public static void UnregisterGodotObject(GodotObject godotObject, WeakReference<GodotObject> weakReferenceToSelf)
        {
            if (!GodotObjectInstances.TryRemove(weakReferenceToSelf, out _))
                throw new ArgumentException("Godot Object not registered.", nameof(weakReferenceToSelf));
        }

        public static void UnregisterDisposable(WeakReference<IDisposable> weakReference)
        {
            if (!OtherInstances.TryRemove(weakReference, out _))
                throw new ArgumentException("Disposable not registered.", nameof(weakReference));
        }
    }
}
