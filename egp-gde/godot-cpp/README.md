# godot-cpp

> [!NOTE]
>
> For GDNative (Godot 3.x), switch to the [`3.x`](https://github.com/godotengine/godot-cpp/tree/3.x)
> or the [`3.6`](https://github.com/godotengine/godot-cpp/tree/3.6) branch.

This repository contains the  *C++ bindings* for the [**Godot Engine**](https://github.com/godotengine/godot)'s GDExtensions API.

- [**Versioning**](#versioning)
- [**Compatibility**](#compatibility)
- [**Contributing**](#contributing)
- [**Getting started**](#getting-started)
- [**Examples and templates**](#examples-and-templates)

## Versioning

EGP-CPP is the C++ GDExtension binding fork used by [EnhancedGodotProject](https://github.com/ZSG-Studios/EnhancedGodotProject) 0.1 for Windows x64 and Linux x86_64. Bindings are generated from the matching EGP engine API, so EGP-GDE addons and your own native extensions compile against exactly the engine they load into.

This EGP fork retains upstream C++ bindings and generic generators. Its first-party build entrypoint is the integration workspace `xmake.lua`; the legacy first-party CMake/SCons backends have been retired. Vendor source and product metadata remain unchanged.

## Compatibility

Use the matching EGP 4.8 engine API and precision. A matching version string alone is not a provenance receipt. From the workspace root:

```sh
xmake f -p linux -a x86_64 -m debug --egp_generated_root="$PWD/.egp-data/tests/cpp/.egp-data" --egp_editor=/absolute/verified/editor
xmake build -j32 egp-cpp
xmake build -j32 egp-cpp-tutorial
xmake build -j32 egp-cpp-tests
```

`egp-cpp` builds the addon profile union. `egp-cpp-tutorial` produces a separate Sprite2D-capable archive; `egp-cpp-tests` compiles/links the existing extension fixtures and does not run their GDScript suite. Explicit profile consumers require a verified editor/API and do not implicitly build an engine or SDK. An existing matching dump may be selected with `--egp_api=/absolute/extension_api.json`.

All generated headers, archives and receipts stay beneath the selected `.egp-data` root. Windows x64 uses its compiler/SDK and MT CRT; Windows and Linux acceptance remain separate. macOS/Android/iOS/web/visionOS/x86_32 legacy profiles are unsupported. See [GDE xmake contract](../xmake/README.md) for inherited include/define/archive contracts and class exclusions.

## Contributing

EGP-CPP contributions follow the EnhancedGodotProject [contributing guide](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/CONTRIBUTING.md) and [AI policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/AI-POLICY.md):
- AI tools may write code and open pull requests.
- Every AI-assisted commit must be useful and disclosed.
- A human maintainer reviews every line before merge.

This fork tracks godot-cpp `master` under EGP's [upstream sync policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/UPSTREAM-SYNC.md). Keep edits to upstream files minimal. Fixes that also apply to godot-cpp are best proposed upstream through the [godot-cpp section of the Contributing docs](https://contributing.godotengine.org/en/latest/development/other/godot-cpp.html).

## Getting started

You need the same C++ pre-requisites installed that are required for the `godot` repository. Follow the [official build instructions for your target platform](https://docs.godotengine.org/en/latest/engine_details/development/compiling/index.html).

Building your extension will create a shared library. To use this in your Godot project you'll need a `.gdextension`
file, for example:

```ini
[configuration]

entry_symbol = "example_library_init"
compatibility_minimum = "4.1"

[libraries]

macos.debug = "res://bin/libgdexample.macos.debug.framework"
macos.release = "res://bin/libgdexample.macos.release.framework"
windows.debug.x86_64 = "res://bin/libgdexample.windows.debug.x86_64.dll"
windows.release.x86_64 = "res://bin/libgdexample.windows.release.x86_64.dll"
linux.debug.x86_64 = "res://bin/libgdexample.linux.debug.x86_64.so"
linux.release.x86_64 = "res://bin/libgdexample.linux.release.x86_64.so"
# Repeat for other architectures to support arm64, rv64, etc.
```

See the [example.gdextension](https://github.com/godotengine/godot-cpp-template/blob/main/demo/bin/example.gdextension)
used in the template project for a complete example.

The `entry_symbol` is the name of the function that initializes your library, for example:

```cpp
extern "C" {

// Initialization.

GDExtensionBool GDE_EXPORT example_library_init(GDExtensionInterfaceGetProcAddress p_get_proc_address, GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
	godot::GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);

	init_obj.register_initializer(initialize_example_module);
	init_obj.register_terminator(uninitialize_example_module);
	init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);

	return init_obj.init();
}
}
```

The `initialize_example_module()` should register the classes in ClassDB, similar to a Godot module:

```cpp
using namespace godot;
void initialize_example_module(ModuleInitializationLevel p_level) {
	if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
		return;
	}
	GDREGISTER_CLASS(Example);
}
```

Any node and resource you register will be available in the corresponding `Create...` dialog.
Any class will be available to scripting as well.

## Examples and templates

See the [godot-cpp-template](https://github.com/godotengine/godot-cpp-template) project for a
generic reusable template.

Or checkout the code for the [Summator example](https://github.com/paddy-exe/GDExtensionSummator)
as shown in the [official documentation](https://docs.godotengine.org/en/latest/tutorials/scripting/cpp/gdextension_cpp_example.html).
