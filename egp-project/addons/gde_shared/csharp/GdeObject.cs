// Shared base for the C# wrappers of the gde_* GDExtensions.
// Godot has no static C# bindings for GDExtension classes (they are reached through engine
// base classes with dynamic calls), so every wrapper owns a native object created through
// ClassDB and forwards typed calls to it.
using Godot;
using System;

namespace Gde
{
    /// <summary>Owns one native GDExtension object and forwards typed calls to it.</summary>
    public abstract class GdeObject : IDisposable
    {
        /// <summary>The native Godot object. Exposed for anything the wrapper does not cover.</summary>
        public GodotObject Native { get; private set; }

        protected GdeObject(string className)
        {
            using Variant instance = ClassDB.Instantiate(className);
            Native = instance.As<GodotObject>();
            if (Native == null)
            {
                throw new InvalidOperationException(
                    $"GDExtension class '{className}' is not available. Is its extension enabled in the project?");
            }
        }

        protected GdeObject(GodotObject native)
        {
            Native = native;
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
            if (Native is IDisposable disposable)
            {
                disposable.Dispose();
            }
            Native = null;
        }
    }
}
