# gde-glaze

GDExtension `gde_glaze` wrapping [Glaze](https://github.com/stephenberry/glaze) (JSON + compile-time reflection, header-only, C++23).

- Class `GlazeJSON` (RefCounted): `stringify(Variant, prettify=false) -> String`, `parse(String) -> Variant`, `validate(String) -> Error`, `get_last_error() -> String`.
- The library headers are exposed to other C++ modules through the CMake target `gde::glaze` (struct (de)serialization with `glz::write_json` / `glz::read_json`).

## Build

```
tools\build-gdext.bat glaze debug      (or: release)
```

Output: `egodot-project\addons\gde_glaze\bin\windows\gde-glaze.windows.template_debug.x86_64.dll` plus the generated `gde_glaze.gdextension` beside it. The extension is not enabled in `project.godot`; add `res://addons/gde_glaze/bin/gde_glaze.gdextension` under `[editor_plugins]` once the editor builds.

Test: `build\windows-debug\gde-glaze-test.exe` (also registered with ctest).

## Notes

- Numbers: integers keep the full 64-bit range (`glz::generic_u64`); on parse, whole numbers become `int`, others `float`.
- Dictionaries become JSON objects (keys via their string form), Arrays and packed/vector/rect types become arrays, any other Variant is written as its text form.
- Glaze's reflection is compile-time only; C# code cannot reflect its own types through it. Use this class for Variant <-> JSON, or C++ for struct serialization.
- Only the module sources compile as C++23; godot-cpp stays C++17.

Files: `glaze/` is the unmodified upstream clone (MIT), see `NOTICE.md`.
