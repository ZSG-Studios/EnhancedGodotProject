using System;
using System.Runtime.CompilerServices;
using Godot;
using Godot.NativeInterop;

namespace GodotTools.Internals
{
    public class EditorProgress : IDisposable
    {
        public string Task { get; }

        public EditorProgress(string task, string label, int amount, bool canCancel = false)
        {
            Task = task;
            using GodotString taskIn = Marshaling.ConvertStringToNative(task);
            using GodotString labelIn = Marshaling.ConvertStringToNative(label);
            Internal.IcallEditorProgressCreate(taskIn, labelIn, amount, canCancel);
        }

        ~EditorProgress()
        {
            // Should never rely on the GC to dispose EditorProgress.
            // It should be disposed immediately when the task finishes.
            GD.PushError("EditorProgress disposed by the Garbage Collector");
            Dispose();
        }

        public void Dispose()
        {
            using GodotString taskIn = Marshaling.ConvertStringToNative(Task);
            Internal.IcallEditorProgressDispose(taskIn);
            GC.SuppressFinalize(this);
        }

        public void Step(string state, int step = -1, bool forceRefresh = true)
        {
            using GodotString taskIn = Marshaling.ConvertStringToNative(Task);
            using GodotString stateIn = Marshaling.ConvertStringToNative(state);
            Internal.IcallEditorProgressStep(taskIn, stateIn, step, forceRefresh);
        }

        public bool TryStep(string state, int step = -1, bool forceRefresh = true)
        {
            using GodotString taskIn = Marshaling.ConvertStringToNative(Task);
            using GodotString stateIn = Marshaling.ConvertStringToNative(state);
            return Internal.IcallEditorProgressStep(taskIn, stateIn, step, forceRefresh);
        }
    }
}
