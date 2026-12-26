# Jolt default physics check

The fixture omits both physics-engine settings. It verifies that DEFAULT selects the built-in
Jolt singletons in 2D and 3D, that a body holds its shape in each server, and that the initial
import and repeated headless starts report no fallback or engine error.

```text
python -B egp-validation/jolt-default-physics/run.py --editor <editor> --feed <bundle nupkg folder> \
    --dotnet <dotnet> --output <new folder> --host <host.json>
```

`test_run.py` tests the verdict without an editor.
