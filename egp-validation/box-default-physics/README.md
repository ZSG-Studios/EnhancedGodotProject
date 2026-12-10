# Box default physics check

A C# project that leaves `physics/2d/physics_engine` and `physics/3d/physics_engine` at `DEFAULT`
gets the Box2D and Box3D addons from the built addon prefix, the way a user adds them. The check
proves that `DEFAULT` still means the built-in Jolt Physics servers with the addons loaded: the
`JoltPhysicsServer2D` and `JoltPhysicsServer3D` engine singletons exist (they register at a higher
priority than the addons), a body holds the shape added to it on both, and no start prints
"Falling back to dummy PhysicsServer". The first start (the import) is judged by the same rule.

```text
python -B egp-validation/box-default-physics/run.py --editor <editor> --feed <bundle nupkg folder> \
    --dotnet <dotnet> --addon-prefix <built addon prefix> --output <new folder> --host <host.json>
```

`test_run.py` tests the verdict without an editor.
