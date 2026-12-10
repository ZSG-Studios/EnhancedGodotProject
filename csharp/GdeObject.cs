// Shared base for the C# wrappers of the gde_* GDExtensions.
// Godot has no static C# bindings for GDExtension classes (they are reached through engine
// base classes with dynamic calls). ClassDB-created objects are owned; existing objects
// are borrowed, so disposing a view cannot invalidate another managed alias.
#nullable enable

using Godot;
using System;

namespace Gde
{
    /// <summary>Forwards typed calls to an owned or borrowed native GDExtension object.</summary>
    /// <remarks>Parenting an owned Node retains wrapper ownership. Dispose on its engine thread
    /// queues native deletion; allow the scene tree to drain before checking destruction.</remarks>
    public abstract class GdeObject : IDisposable
    {
        private GodotObject? native;

        /// <summary>The native Godot object. Exposed for anything the wrapper does not cover.</summary>
        /// <exception cref="ObjectDisposedException">The wrapper has been disposed.</exception>
        public GodotObject Native => native ?? throw new ObjectDisposedException(GetType().FullName);

        private readonly bool ownsNative;

        protected GdeObject(string className)
        {
            using Variant instance = ClassDB.Instantiate(className);
            native = instance.As<GodotObject>();
            ownsNative = true;
            if (native == null)
            {
                throw new InvalidOperationException(
                    $"GDExtension class '{className}' is not available. Is its extension enabled in the project?");
            }
        }

        /// <summary>Borrows an existing object; disposing this wrapper leaves it alive.</summary>
        protected GdeObject(GodotObject native)
        {
            this.native = native ?? throw new ArgumentNullException(nameof(native));
        }

        protected Variant Call(string method, params Variant[] args) => Native.Call(method, args);

        protected T Get<[MustBeVariant] T>(string property) => Native.Get(property).As<T>();

        protected void Set(string property, Variant value) => Native.Set(property, value);

        /// <summary>Wires a C# callback to a signal on the native object.</summary>
        public void Connect(string signal, Action action) =>
            Native.Connect(signal, Callable.From(action));

        /// <summary>Converts a native Error code into an exception with the engine's name for it.</summary>
        protected static void ThrowIfError(Variant result, string method)
        {
            Error error = (Error)result.AsInt32();
            if (error != Error.Ok)
            {
                throw new InvalidOperationException($"{method} failed: {error}");
            }
        }

        public bool IsDisposed { get; private set; }

        public void Dispose()
        {
            if (IsDisposed)
            {
                return;
            }
            IsDisposed = true;
            if (ownsNative && native != null && GodotObject.IsInstanceValid(native))
            {
                if (native is Node node)
                {
                    // Keep the binding alive until Godot deletes the native Node.
                    // This is safe during callbacks and also covers unattached Nodes.
                    if (!node.IsQueuedForDeletion())
                    {
                        node.QueueFree();
                    }
                }
                else
                {
                    native.Dispose();
                }
            }
            native = null;
        }
    }
}
