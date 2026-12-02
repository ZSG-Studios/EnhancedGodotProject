# Godot addon test fixtures

These scenes live under the main C# Godot project, `egp-project`. Open
`egp-project/project.godot` in the matching EGP Mono editor. In the
FileSystem dock, open a gameplay test scene and use **Run Current Scene**
(F6) to view its local result. LimboAI, Opus and FastNoise2 display sample
graphs. The regular GPUI test opens a native child only when its on-screen
open control is used.

## Headless matrix

The shared matrix already registers the following scenes. Run it from the
workspace root with the matching addon DLLs and C# wrappers installed in
`egp-project/addons`.

| Cases | Godot scene folder |
| --- | --- |
| `limboai`, `opus`, `glaze`, `fastnoise2`, `gpui` | `res://tests/gameplay_libraries/` |
| `limbo-contracts`, `opus-contracts` | `res://tests/addon_contracts/` |
| `glaze-codec`, `glaze-query` | `res://tests/glaze/` |

```powershell
.\egp-tools\run-test-matrix.ps1 -Case limboai,limbo-contracts,opus,opus-contracts,glaze,glaze-codec,glaze-query,fastnoise2,gpui
```

The default run starts local, listen-server and dedicated-server cases with
LiteNet clients in the network modes. Use `-Mode local` for a headless
single-process pass. With all five addons installed, expect 27 passes and
zero skips. Base intentionally skips Glaze, FastNoise2 and GPUI cases.
Use `-RequireAddonCoverage` with the full matrix to verify that every
installed addon manifest maps to a case. Use a separate project copy when
switching addon DLL configurations. The scoped [contract manifest](matrix.json) and
[Glaze manifest](../glaze/matrix.json) are available for focused runs using
`-ManifestPath`.

## Opt-in Godot contexts

Run the following separately from the clean headless matrix. Set up the
executable, project and log paths from the workspace root.

```powershell
$engine = (Resolve-Path .\egp-engine\bin\godot.windows.editor.x86_64.mono.console.exe).Path
$testProject = (Resolve-Path .\egp-project).Path
$logs = (New-Item -ItemType Directory -Force .\.egp-data\logs\addon-fixtures).FullName
```

| Fixture | Context and result |
| --- | --- |
| `res://tests/gameplay_libraries/test_limboai_debugger.tscn` | Headless local scene with the Debug LimboAI addon. Exercises a live tree and debugger control. |
| `res://tests/addon_contracts/limbo_editor/plugin.cfg` | Actual headless editor in an isolated Debug project. Exercises editor-only resource and branch signals. |
| `res://tests/addon_contracts/test_opus_errors.tscn` | Headless local scene. Emits expected native errors and reports the assertion result. |
| `res://tests/gameplay_libraries/test_gpui_desktop.tscn` | Interactive Windows display. Automatically opens and closes a native child window. |
| `res://tests/glaze/benchmark_glaze.tscn` | Headless local benchmark. Prints timing and payload sizes and exits. |

```powershell
& $engine --headless --path $testProject --log-file (Join-Path $logs 'limbo-debugger.log') res://tests/gameplay_libraries/test_limboai_debugger.tscn -- --egp-run=limboai-debugger --require-editor-tools
& $engine --headless --path $testProject --log-file (Join-Path $logs 'glaze-benchmark.log') res://tests/glaze/benchmark_glaze.tscn
```

Run this desktop command only when you want the visible window check.

```powershell
& $engine --path $testProject --resolution 800x480 --log-file (Join-Path $logs 'gpui-desktop.log') res://tests/gameplay_libraries/test_gpui_desktop.tscn -- --egp-run=gpui-desktop
```

## LimboAI

| Native ClassDB members | Behavior asserted | Fixture |
| --- | --- | --- |
| `Blackboard.set_parent`, `get_parent`, `top`, `set_var`, `get_var`, `has_var`, `erase_var`, `clear` | Child scopes resolve parent values, shadow them, and fall back after local removal. | `limbo-contracts` |
| `Blackboard.populate_from_dict`, `get_vars_as_dict`, `list_vars` | Dictionary import and export and local variable enumeration. | `limbo-contracts` |
| `Blackboard.link_var`, `bind_var_to_property`, `unbind_var` | Linked values follow both directions. A bound Godot property can be read and written, and unbinding detaches future writes. | `limbo-contracts` |
| `BlackboardPlan.prefetch_nodepath_vars`, `set_base_plan`, `get_base_plan`, `is_derived`, `sync_with_base_plan`, `create_blackboard`, `populate_blackboard` | A serialized plan loads from a resource, a derived plan inherits defaults, a NodePath resolves to a real node, and overwrite controls whether existing values survive. | `limbo-contracts` |
| `BehaviorTree.description`, `blackboard_plan`, `root_task`, `plan_changed`, `Resource.changed`, `clone`, `copy_other`, `instantiate` | Property round trips and change counts, clone and copy ownership, and instance construction. | `limbo-contracts` |
| `BTInstance.is_instance_valid`, `get_agent`, `get_owner_node`, `get_blackboard`, `get_root_task`, `get_source_bt_path`, `update`, `updated`, `get_last_status` | Identity, cloned task, and manual execution from RUNNING to SUCCESS. | `limbo-contracts` |
| `BehaviorTree.plan_changed`, `branch_changed`, `BTTask._enabled`, `is_enabled`, `set_custom_name`, `get_custom_name`, `Resource.changed` | A live editor forwards changes from the active plan, disconnects the previous plan, and emits the changed branch on disable and re-enable. | Editor plugin |

For the editor-only fixture, point `$editorProject` at an isolated copy with
the Debug LimboAI DLL and a built C# assembly. Add the fixture to the copy's
`[editor_plugins]` section in `project.godot`.

```ini
[editor_plugins]
enabled=PackedStringArray("res://tests/addon_contracts/limbo_editor/plugin.cfg")
```

The opt-in argument runs the assertions, prints `EGP_LIMBO_EDITOR_RESULT`,
and exits the headless editor.

```powershell
& $engine --headless --editor --path $editorProject --quit-after 900 --log-file (Join-Path $logs 'limbo-editor-contract.log') -- --egp-limbo-editor-contract
```

## Opus

| Native ClassDB members | Behavior asserted | Fixture |
| --- | --- | --- |
| `OpusEncoderStream.setup`, `sample_rate`, `channels`, `frame_size` | Repeated setup configures PCM frames. Audio mode covers nine supported durations from 2.5 through 120 ms, with a separate restricted low-delay mono packet. | `opus-contracts` |
| `OpusEncoderStream.bitrate`, `bandwidth`, `complexity`, `vbr`, `inband_fec`, `packet_loss_percent`, `signal` | Unconfigured reads return the documented defaults without engine errors. Configured controls round trip through their setters and getters. The narrowband override also changes the encoded packet header. | `opus-contracts` |
| `OpusEncoderStream.encode_float`, `OpusDecoderStream.setup`, `decode_float`, `sample_rate`, `channels`, `last_packet_duration` | Stereo round trips preserve frame sizes, decoder metadata and finite PCM. | `opus-contracts` |
| `OpusCodec.packet_samples`, `packet_bandwidth`, `packet_channels`, `error_string` | Raw packet TOC channel bit, reported bandwidth, duration at two output rates, and documented error values. | `opus-contracts` |
| `OpusEncoderStream.setup`, `encode_float`, `OpusDecoderStream.setup`, `decode_float`, `decode_fec`, `decode_lost` | Wrong PCM length, empty or incomplete packet, nonpositive recovery duration, invalid setup and successful reinitialization. | `opus-errors` |

The local error scene deliberately triggers native error logs. Run it
outside the strict matrix and verify a passing `EGP_TEST_RESULT` and eight
Opus diagnostics. The existing gameplay test continues to verify successful
FEC and loss concealment. The addon exposes raw packet metadata. Ogg Opus
container I/O, `OpusHead` and `OpusTags` have no public addon binding.

```powershell
& $engine --headless --path $testProject --log-file (Join-Path $logs 'opus-errors.log') res://tests/addon_contracts/test_opus_errors.tscn -- --egp-run=opus-errors
```

## Optional addon audit

| Addon | Exercised Godot members | Additional coverage and boundaries |
| --- | --- | --- |
| Glaze | `GlazeJSON.stringify`, `parse`, `parse_utf8`, `validate`, `get_last_error`, `select_pointer`, `select_jmespath`, `apply_patch`, `apply_merge_patch`, `encode_jsonb`, `decode_jsonb`. `GlazeBEVE.encode`, `decode`, `encode_packed`, `decode_packed`, `get_last_error`. | `glaze`, `glaze-codec` and `glaze-query` test Godot calls. Native typed legacy BEVE, templates, reflection and native formats are tracked in the module's [coverage ledger](../../../egp-gde/gde-glaze/API_COVERAGE.md). |
| FastNoise2 | `FastNoise2Generator.create_basic`, `load_node_tree`, `get_noise_2d`, `get_noise_3d`, `get_noise_4d`, `sample_grid_2d`, `sample_grid_3d`, `sample_tileable_2d`, `sample_positions_2d`, `sample_positions_3d`, `get_output_min`, `get_output_max`, `get_simd_level`. | The Godot `fastnoise2` case checks all four basic node types, seed repeatability, sample shapes, invalid input and built-in terrain. Native tests also exercise SIMD selection and node metadata serialization. |
| GPUI | `GpuiView.open`, `close`, `notify`, `is_open`, `gpui_ready`. | The headless case exercises host lifecycle and rejection of windows. The Windows desktop fixture exercises successful open, repaint request, resize, hide/show and cleanup. The native GPUI executable tests custom adapter rendering and resize. `set_view` and `get_view` are C++ only. Linux and macOS native window hosting is unavailable in this EGP build. |
