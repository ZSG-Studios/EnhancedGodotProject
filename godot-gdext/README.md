# godot-gdext: GDExtension modules

Every extension in this folder follows one layout and one build setup, so a new module looks and builds like the others.

## Naming

- Folder: `gde-<name>` (for example `gde-glaze`, `gde-box2d`).
- CMake project and library target: `gde-<name>`.
- Entry symbol: `gde_<name>_init`.
- Installed addon: `egodot-project/addons/gde_<name>/`, manifest `bin/gde_<name>.gdextension`.

## Layout

```
gde-<name>/
├── CMakeLists.txt       uses ../cmake/gde.cmake; never configures godot-cpp itself
├── CMakePresets.json    windows / linux, debug and release; copies of the shared presets
├── build_profile.json   only the engine classes the module touches
├── NOTICE.md            third-party licences and commits
├── REFERENCES.md        what was inspected and where it came from
├── src/                 the extension's own C++ (register_types.cpp lives here)
├── tests/               standalone C++ tests, run through ctest
├── csharp/              optional hand-written C# wrappers, shipped into the addon
├── doc_classes/         optional class reference XML
├── <vendor>/            vendored upstream library, unmodified, licence kept
└── build/               CMake output; never committed, safe to delete
```

Not allowed inside a module: upstream demo projects, logos, `.github` workflows, editor dotfiles, SCons files, generated headers other than the committed ones, or any build output outside `build/`. Upstream extras go to `tools/references/upstream-<name>/`.

C#-only extensions (`gde-litenet`) use the same names with `src/` holding the `.csproj` and sources, vendored checkouts beside it, and the addon under `addons/gde_<name>`.

## CMakeLists.txt

```cmake
cmake_minimum_required(VERSION 3.24)
project(gde-<name> LANGUAGES C CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../cmake/gde.cmake)
gde_add_godot_cpp()              # always first: it binds the local godot-cpp and fixes the MSVC runtime

# vendored library, linked statically into the extension
add_subdirectory(<vendor>)

gde_add_extension(<name>)        # target gde-<name>, named for the manifest, output into the project addon
target_sources(gde-<name> PRIVATE ...)          # only if sources live below src/
target_link_libraries(gde-<name> PRIVATE <vendor>::<vendor>)

gde_add_csharp(<name>)           # only if csharp/ exists
enable_testing()
gde_add_tests(<name> tests/test_<name>.cpp)
```

Rules:

- `gde_add_godot_cpp()` is the only way to get godot-cpp. No `FetchContent`, no direct `add_subdirectory` of `godot-cpp`, no pinned upstream tag: every module binds the same local `../../godot-cpp`, whose `gdextension/extension_api-4-8.json` is regenerated from the built editor. A module built against any other godot-cpp asks the engine for methods that no longer exist.
- Never create godot-cpp types (`String`, `Variant`, `Array`, ...) as static globals. Their constructors call into the engine before the extension is initialised and the DLL fails to load (Windows error 1114).
- The MSVC runtime is decided by `gde_add_godot_cpp()`; a vendored library that sets its own must match (see `gde-opus`).
- A class missing from `build_profile.json` drops every method that mentions it; the names are the engine's (`OS`, `Texture2D`), not derived from header file names.

## Building

```
tools\build-gde.bat <name> [windows-debug|windows-release]   one module
tools\build-gdext.bat [all|<name>...] [debug|release]         several
```

Both set up the Visual Studio environment and the CMake and Ninja bundled with it. A build drops the DLL and manifest straight into `egodot-project/addons/gde_<name>/`.

## Shared C# helpers

`csharp/GdeObject.cs` is the base class for the C# wrappers. Godot generates no static C# bindings for GDExtension classes, so each wrapper owns a native object created through `ClassDB` and forwards typed calls to it. `gde_add_csharp(<name>)` copies it and the module's `csharp/*.cs` into the project.

`csharp/GdeGenerated.cs` (namespace `Gde.Generated`) holds a dynamic-call wrapper for every GDExtension class the editor has registered. `tools\gen-csharp-bindings.bat` writes it: it dumps the extension API with the project loaded and runs `tools\gde-csgen` on the dump. Run it after adding or changing a GDExtension, then rebuild the C# project.

## Modules

| Module | Wraps | Kind |
|---|---|---|
| `gde-glaze` | Glaze (JSON) | C++ GDExtension |
| `gde-fastnoise2` | FastNoise2 | C++ GDExtension (clang-cl) |
| `gde-opus` | libopus | C++ GDExtension |
| `gde-gpui` | gpui-kit-cpp | C++ GDExtension |
| `gde-limboai` | LimboAI v1.8.1 | C++ GDExtension |
| `gde-box2d` | Box2D v3.2.0 (godot-box2d) | C++ GDExtension, 2D physics server, with snapshot and restore for rollback |
| `gde-box3d` | Box3D (on a godot-box2d base) | C++ GDExtension, 3D physics server, with the Box3D-native API behind `Box3DNative` |
| `gde-litenet` | LiteNetLib + LiteEntitySystem | C# |
| `gde-boxln-compat` | Box2D bodies on LiteEntitySystem: prediction and rollback | C# (ships sources only) |

## Testing

`tools\run-test.bat tests/<scene>.tscn` builds the game project's C# in full, runs one scene under `egodot-project` headless as the project's main scene, and restores `project.godot`. The exit code is the scene's: the test scenes quit with their number of failed checks.
