using System;
using System.Collections.Generic;
using System.Threading;
using Godot;

// Quit-crash check for engine commit f7843dc ("Keep C# instance bindings valid through engine quit").
// Leaves many RefCounted wrappers alive, dropped, natively referenced or disposed, then quits.
// Mode comes from the user argument after "--": collect | nocollect | dispose | latenative | latethread.
public partial class QuitCrashCheck : Node
{
    private const int Count = 4000;
    private const int LateObjects = 2000;

    // Kept alive until quit: the engine's shutdown pass disposes these.
    private static readonly List<RefCounted> Held = new();
    private static readonly Godot.Collections.Array NativeHeld = new();
    private static Godot.Collections.Dictionary _dictionary = new();

    public override void _Ready()
    {
        if (!Engine.HasSingleton("JoltPhysicsServer2D") || !Engine.HasSingleton("JoltPhysicsServer3D"))
        {
            GD.PrintErr("Jolt Physics must be active in both dimensions for the quit check.");
            GetTree().Quit(1);
            return;
        }

        string mode = "collect";
        foreach (string arg in OS.GetCmdlineUserArgs())
        {
            mode = arg;
        }

        for (int i = 0; i < Count; i++)
        {
            Held.Add(new RandomNumberGenerator());

            // Referenced only from native: the wrapper becomes garbage while the object lives on.
            var image = Image.CreateEmpty(2, 2, false, Image.Format.Rgba8);
            NativeHeld.Add(image);

            // Referenced from nowhere after this iteration: only the finalizer can release it.
            _ = new RandomNumberGenerator();

            var gradient = new Gradient();
            _dictionary[i] = gradient;
            if (mode == "dispose")
            {
                // Managed side released first, native reference remains in the dictionary.
                gradient.Dispose();
            }
        }

        if (mode != "nocollect")
        {
            GC.Collect();
            GC.WaitForPendingFinalizers();
            GC.Collect();
        }

        if (mode == "dispose")
        {
            // Double Dispose of the value types fixed by engine commit 641fa34.
            var name = new StringName("egp_quit_check");
            var path = new NodePath("A/B");
            var dictionary = new Godot.Collections.Dictionary();
            name.Dispose();
            name.Dispose();
            path.Dispose();
            path.Dispose();
            dictionary.Dispose();
            dictionary.Dispose();
        }

        if (mode == "latethread")
        {
            // A managed background thread that keeps asking for instance bindings while the engine quits:
            // each `new Gradient()` ties a new binding, each `Duplicate()` asks for the binding of an object
            // that came back from native. The thread notices the shutdown pass (it disposes `sentinel`), goes
            // on for a bounded number of objects so that it overlaps the release of the bindings, then stops,
            // so that it does not call into an engine that has been torn down further.
            var sentinel = new RandomNumberGenerator();
            Held.Add(sentinel);
            var started = new ManualResetEventSlim(false);
            var thread = new Thread(() =>
            {
                int afterShutdown = 0;
                while (afterShutdown < LateObjects)
                {
                    try
                    {
                        var gradient = new Gradient();
                        _ = gradient.Duplicate();
                    }
                    catch (Exception)
                    {
                        // A refused request at quit may surface as an exception in managed code; that is allowed.
                    }
                    started.Set();
                    if (!GodotObject.IsInstanceValid(sentinel))
                    {
                        afterShutdown++;
                    }
                }
            })
            { IsBackground = true, Name = "egp-quit-check-late" };
            thread.Start();
            started.Wait();
        }

        if (mode == "latenative")
        {
            // The closest shape to the original failure: the native side (ProjectSettings, freed after the C#
            // language) keeps each object alive past quit, while its wrapper is garbage whose finalizer has
            // not run yet. The collection is started but not waited for, so finalizers race the shutdown.
            for (int i = 0; i < Count; i++)
            {
                ProjectSettings.SetSetting($"egp_quit_check/object_{i}", new Gradient());
            }
            GC.Collect();
        }

        GD.Print($"EGP_QUIT_CHECK_READY mode={mode} held={Held.Count} native={NativeHeld.Count} dict={_dictionary.Count}");
        GetTree().Quit(0);
    }
}
