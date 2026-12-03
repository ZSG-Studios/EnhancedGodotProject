# Workspace modules

Development takes place on `master`. The root records exact checked-out commits as Git submodules. The [GDE source repository](https://github.com/ZSG-Studios/EGP-GDE) owns its native and managed vendor source links.

| Workspace path | Repository | Branch | Pin |
| --- | --- | --- | --- |
| `egp-engine` | [EGP-Engine](https://github.com/ZSG-Studios/EGP-Engine/tree/master) | `master` | `64659649c6cb6c48d828199752a258cb8991b74a` |
| `egp-gde` | [EGP-GDE](https://github.com/ZSG-Studios/EGP-GDE/tree/master) | `master` | `6fdcdb93247e0bd87aeb18ede6ccd1a78268b4c3` |
| `egp-gde/godot-cpp` | [EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP/tree/master) | `master` | `327ba4aadfd28837d46d7524e8e69283b9af0c62` |
| `egp-docs` | [EGP-Docs](https://github.com/ZSG-Studios/EGP-Docs/tree/master) | `master` | `3357d049a7bd77740fca92534b1eecedb86dfb98` |
| `egp-website` | [EGP-Website](https://github.com/ZSG-Studios/EGP-Website/tree/master) | `master` | `f3355ede33b4d92000c6c8d812125775f9fae475` |

Run `git submodule update --init --recursive -- egp-engine egp-gde` to initialize the engine, GDE source, and GDE vendor submodules. The documentation and website are optional reference submodules available with `egp-tools/bootstrap-public.ps1 -IncludeReference`.

## GDE source and upstream vendors

Each EGP extension owns its build and game-facing integration. For example, `egp-gde/gde-box2d` is an EGP CMake project and its `box2d` directory is a direct upstream Git submodule. Box3D and LimboAI follow the same layout. The shared `egp-gde/godot-cpp` links to [EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP), a fork of [godotengine/godot-cpp](https://github.com/godotengine/godot-cpp). The matching EGP editor generates the engine API outside the submodule checkout. FastNoise2 selects FastSIMD through its own pinned CMake dependency. LiteNet assemblies come from versioned NuGet packages, and the source submodules supply matching notices.

EGP-GDE replaces the earlier Box2D and Box3D wrapper, native Box3D, and LimboAI comparison forks in the active workspace. Those historical branches remain available independently. The [dependency inventory](DEPENDENCIES.md) records the earlier comparison bases. The GPUI module and its modified vendor distribution are omitted from the public checkout pending redistribution review. The `all` selector includes GPUI in a local workspace with both inputs installed.

The BoxLN simulation fixture lives in the [validation overlay](egp-validation/project-overlay/tests/boxln_support). Use a fresh addon destination for validation if an older install still contains the fixture in its BoxLN addon.
