# Shared Vulkan core smoke fixture

One managed scene and one GLSL compute body are shared by Linux and Windows. Uses public RenderingDevice API, Forward+ and native Vulkan WSI. No addons, GDScript, Mobile fallback or platform shader variants. This is fixture source, **not a compile or GPU acceptance result**.

## Checks

* Both SPIR-V shader creation and driver-bytecode shader creation: four unsigned integer operations, untouched head/tail canaries, original upload readback and explicit buffer-copy readback. Independent Python recomputes all words, rather than trusting scene assertions.
* Main native window: magenta/cyan halves, opaque four-pixel white border, resize to 512×320 with blue/yellow halves, restore to 384×256. Python checks every RGBA8 pixel, extent and alpha. Changing colors prevents stale readback from passing restoration/resize.
* Genuine Forward+ 3D: white QuadMesh, orthographic camera, black environment with ambient/reflection disabled, OmniLight3D OFF/ON/OFF. Nine independent interior RGB probes must brighten and restore; four background probes remain black. This is 3D lighting, not a 2D proxy.
* Free dependent local-device RIDs and the local devices, release owned scene nodes/resources after deferred deletion, quit normally. Scene cleanup is separate from actual process exit/native Vulkan destruction, which the external run owner must prove.

## Producer prerequisites and commands

The producer supplies a **named frozen candidate** and matching native editor, generated API/glue, GodotSharp/Godot.NET.Sdk 4.8.0-rc package feed, physical package hashes and source/config receipt. This fixture targets net10.0, as the versioned EGP managed fixtures do. Baseline API signature reference is `egp-project/extension_api.json`; actual build-time authority is the frozen editor-generated API. Reconcile any changed signatures before compiling.

Stage the fixture into an isolated mutable consumer directory under `.egp-data`; do not generate `.godot`, `bin` or `obj` inside these source files. Example after a fresh SDK producer handoff:

```sh
# Linux build owner only; variables must identify this fresh cohort.
dotnet restore "$STAGED_FIXTURE/VulkanCoreSmoke.csproj" --source "$FRESH_SDK_FEED" --source https://api.nuget.org/v3/index.json
dotnet build "$STAGED_FIXTURE/VulkanCoreSmoke.csproj" --no-restore -c Debug
```

Windows equivalents run **only on dev-server**, including imports, headless CPU tests and guard compilation. Transfer immutable editor/managed assembly/SDK/guard outputs to dev-laptop-win; that laptop performs only GPU consumers. macOS is unsupported; its fixture overrides and platform acceptance requirements are removed.

The guarded runner's inner engine arguments are:

```text
--path <isolated-staged-fixture> --rendering-driver vulkan --rendering-method forward_plus --audio-driver Dummy
```

Run this prepared project in **non-editor game mode**: omit `--editor`, `--import`, `--project-manager`, `--debug-server`, `--remote-debug` and `--embedded`. An editor-capable binary can run the game without creating EditorNode or the DAP/managed IDE editor-plugin listeners. Recovery mode alone does not qualify editor startup as listener-free. **`EGP_DISABLE_DEBUG_SERVERS` has no implementation in this fresh engine and provides no control.**

Set absolute `EGP_VULKAN_SMOKE_OUTPUT` to a new empty evidence directory, separate from the runner log directory. Set `DOTNET_EnableDiagnostics=0` and `COMPlus_EnableDiagnostics=0` to disable .NET diagnostics. `project.godot` requests NoFocus before startup and the scene verifies the actual native flag. No keyboard, mouse or focus automation is needed.

For Linux, the concrete existing-tool route and source boundaries are recorded in the internal [Linux consumer control report](../../.egp-data/coordination/reports/SlangNRI-Coordinator/linux-vulkan-consumer-route.md). It selects `--display-driver x11` with local Unix-domain display transport; current X11 source honors initial NoFocus, whereas Wayland NoFocus has not been established. Existing `bwrap --unshare-net` plus descendant `strace` denial of bind/listen/accept/accept4 can prevent IP access and listeners while retaining necessary Unix display IPC. No custom guard binary is inherently required. Host namespace/ptrace/display behavior still needs one actual owned qualification; installed tools alone are not a pass. Attempted forbidden listeners fail qualification even when denied. Do not use the headless blanket socket-denial filter for a native display.

Use a platform-qualified controlled runner that records source/artifact identity, socket/NoFocus control evidence and bounded termination. The external receipt calls this control boundary `guard`; it may comprise existing tools rather than a new binary. Normal process exit, native validation and positive Vulkan teardown remain final acceptance evidence, separate from first bounded consumer execution. Windows still consumes server-built matching artifacts/helpers on the GPU laptop; this Linux recipe does not qualify Windows controls.

Run the independent oracle after normal process termination:

```sh
python3 egp-validation/vulkan-core/validate.py "$EGP_VULKAN_SMOKE_OUTPUT" --run-receipt "$RUN_RECEIPT"
```

## External run receipt contract

`schema` is `egp-vulkan-core-run-1`. Fields required by `validate.py`:

```json
{
  "schema": "egp-vulkan-core-run-1",
  "pid": 123,
  "exitCode": 0,
  "timedOut": false,
  "killed": false,
  "guard": {"qualified": true, "noFocus": true, "forbiddenSocketCount": 0},
  "nativeValidation": {"enabled": true, "errorCount": 0},
  "sourceManifestSha256": "SHA256 of this fixture source-manifest.json",
  "artifacts": [
    {"role": "editor", "path": "/absolute/physical/editor", "sha256": "..."},
    {"role": "sdk", "path": "/absolute/physical/matching-sdk.nupkg", "sha256": "..."},
    {"role": "guard", "path": "/absolute/physical/qualified-guard", "sha256": "..."}
  ],
  "logFile": "runtime.log",
  "logSha256": "...",
  "teardownFile": "native-vulkan-trace.log",
  "teardownSha256": "...",
  "teardownPid": 123
}
```

All named evidence logs reside in the output directory; physical artifacts must remain accessible on the oracle host. The external owner records genuine guard qualification/source and validation-layer configuration in the run report; booleans are not generated by this scene. Use an actual PID-bound native Vulkan call trace containing `vkDestroyDevice(` and `vkDestroyInstance(` through normal exit. If the qualified runner cannot supply positive native teardown evidence, that gate remains open; do not substitute scene markers or invented trace lines. The oracle is deliberately a strict gate, not a process launcher or a provenance authority.

No fresh matching SDK/guard was supplied during authoring. Linux/Windows compile, GPU pixels, validation layers, native cleanup and packaged acceptance remain TODO. Full consumer SDK/native-addon checks are separate from this core fixture.
