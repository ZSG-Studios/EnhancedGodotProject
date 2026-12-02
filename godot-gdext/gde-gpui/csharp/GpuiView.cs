// C# wrapper for the gde_gpui GDExtension (GpuiView).
using Godot;
using System;

namespace Gde
{
    /// <summary>A Control node that shows a GPUI (gpui-kit-cpp) native view inside the Godot window.</summary>
    /// <remarks>
    /// Views themselves are written in C++ and attached on the C++ side; from C# you place the node, open it and
    /// listen for <see cref="GpuiReady"/>. Dispose() frees the node. Embedding is implemented on Windows; other platforms return an error from <see cref="Open"/>.
    /// </remarks>
    public sealed class GpuiView : GdeObject
    {
        private const string ClassName = "GpuiView";

        public GpuiView() : base(ClassName) { }

        /// <summary>The node to add to the scene tree (it is a <see cref="Control"/>).</summary>
        public Node NativeNode => (Node)Native;

        /// <summary>Adds the view under <paramref name="parent"/>. Must be in the tree before <see cref="Open"/>.</summary>
        public void AddTo(Node parent) => parent.AddChild(NativeNode);

        /// <summary>Creates the native GPUI window parented to the Godot window.</summary>
        /// <exception cref="InvalidOperationException">The native view could not be created.</exception>
        public void Open(string title = "GPUI") => ThrowIfError(Call("open", title), "open");

        /// <summary>Destroys the native view. The node stays in the tree and can be opened again.</summary>
        public void Close() => Call("close");

        /// <summary>Asks the view to render a new frame.</summary>
        public void Notify() => Call("notify");

        public bool IsOpen => Call("is_open").AsBool();

        /// <summary>Raised once the native view is ready to render.</summary>
        public event Action GpuiReady
        {
            add => Connect("gpui_ready", value);
            remove => Native.Disconnect("gpui_ready", Callable.From(value));
        }
    }
}
