# Shared native Vulkan window lifecycle fixture

One Linux/Windows source scene uses the common Vulkan/Forward+ renderer. The folder name identifies native window lifecycle testing; it does not select an OS-specific renderer. No alternate backend, Mac target, addon or network is used. **Authored source and synthetic oracle checks are not compiled or GPU-qualified acceptance.**

The initial native main window is configured NoFocus in project settings before engine creation. After Ready returns, the scene disables subwindow embedding and creates two child Windows with `Visible=false` first, then `ForceNative=true` and `Unfocusable=true`, before attachment/show. Each must have a distinct DisplayServer ID and nonzero distinct native handle, be nonembedded and retain native NoFocus at capture time. All windows remain normal/windowed and neither AlwaysOnTop nor transient-to-focused behavior is requested.

Nine RGBA8 captures cover three independently colored native windows, child-A resize 256×192→320×224→256×192, fresh main/B canaries after resize, then programmatic child-A destruction via QueueFree and deferred native removal. Fresh changed main/B colors must render after that removal. Four-pixel opaque white borders and every interior pixel/alpha are independently checked by Python. Capture frames, native handles/IDs, actual client sizes/positions and the removal-frame ordering are recorded. The scene releases B and main-owned canvas, then quits normally. This covers programmatic native destruction; it does not manufacture a WM_CLOSE input event or claim OS-close-button qualification.

## Failed presents (gate R6-vulkan-present-recovery)

With `EGP_VK_PRESENT_TEST=fail`, EGP's present test layer fails every present with VkResult -5. Each swap chain then prints exactly 3 lines "The swap chain will be recreated." and 1 line "It failed several times in a row: …", then nothing (`PRESENT_FAILURE_RECREATE_LIMIT`). The engine prints one line per present call, and one call carries every window's swap chain, so the scene keeps the swap chains from reporting together: it creates child A only after the main swap chain's stop line, and child B only after A's. A `Logger` the scene adds counts the lines as the engine prints them; each wait ends on the observed stop line, and its 600-frame limit only fails a run that never gets there. The run log must then hold exactly 9 recreation lines and 3 stop lines, in the order (3 recreation, 1 stop) × 3, and no other present line. Before the scene can count, only the boot splash presents: one synchronous `set_boot_image` call in `Main::setup2` presents once (or not at all if the main window cannot be drawn yet), and frames start in `Main::iteration`, after the scene's `_Ready`. So the main swap chain's stop line always comes after the scene starts, and the scene sees 2 or 3 of its recreation lines whatever the machine's speed; the run log's count is exact. Turning off `application/boot_splash/show_image` would not remove that present: the engine then draws its default splash. Without the variable, any present failure line fails the run. `result.json` (`egp-vulkan-lifecycle-2`) records the mode, each swap chain's counts and frame, and the totals.

## Frozen input and staging

Stage this directory into a NEW mutable consumer under the owning project's `.egp-data`, with the named matching editor/SDK/API cohort. Never build/import into fixture source or reuse another owner's live project/cache. SDK package is Godot.NET.Sdk4.8.0-rc, target net11.0. Baseline signature reference `egp-project/extension_api.json` and current engine Window/DisplayServer/Viewport bindings qualify the authored method/property names; the actual producer-generated API/SDK remains authority for compilation. `source-manifest.json` pins all authored inputs. No engine, managed build or runtime has been run for this fixture.

Windows compilation/import/headless CPU preparation runs only on the build host. The Windows GPU host consumes server-built immutable artifacts for GPU runs. Linux uses its matching isolated producer. No new runtime launcher is supplied: use the existing platform-qualified guarded runner and its owned deadline/process cleanup. Main project and both child windows request NoFocus before their creation; source flags alone do not qualify compositor focus behavior.

Guarded inner arguments:

```text
--path <isolated-staged-fixture> --rendering-driver vulkan --rendering-method forward_plus --audio-driver Dummy --gpu-validation
```

Set `EGP_VULKAN_LIFECYCLE_OUTPUT` to an absolute empty evidence directory. Set `DOTNET_EnableDiagnostics=0` and `COMPlus_EnableDiagnostics=0`. Run game mode only: no editor/import/project-manager/debug-server/remote-debug/embedded. Existing network namespace/syscall-denial or Windows socket guard, NoFocus monitoring and native Vulkan validation/API trace remain mandatory external controls. Fixed initial requested client positions are main(32,64), A(448,64), B(448,320); actual positions are recorded. The owning runner must qualify the display/work area and owned rectangles before launch, without inspecting/inputting unrelated windows. The script never moves or closes other applications.

## Numerical and external oracle

```sh
python3 egp-validation/vulkan-windows-lifecycle/validate.py <evidence> --run-receipt <owner-receipt.json>
```

The required external receipt has schema `egp-vulkan-lifecycle-run-1`; use the same identity/exit/guard/native-validation/artifact/log/teardown fields as the core fixture's `egp-vulkan-core-run-1` contract, plus `presentedWindowIds` containing all three actual window IDs. Set `sourceManifestSha256` to this fixture manifest's physical SHA256. Required artifact roles are editor, sdk and guard. Runtime log must contain VULKAN_LIFECYCLE_SCENE_PASS and no errors/crash/leak diagnostics. Owner must provide a real PID-bound API trace through vkDestroyDevice/vkDestroyInstance on natural exit, and map native surfaces/swapchains/presents to window IDs. Merely listing `presentedWindowIds` or recording viewport pixels does not prove that mapping; attach the raw evidence and reviewed mapping in the owner report. The Python gate verifies reported IDs/identities/hashes, not producer provenance or honesty.

The scene/oracle cannot prove compositor placement, absence of drawing outside owned client rectangles, absence of transient focus theft, native present-to-window mapping, OS close-button behavior, device loss recovery, minimize/restore or fullscreen. These remain explicitly separate physical acceptance gates when assigned. Core compute/3D illumination is covered by the separate unchanged core fixture.

Controlled mode variants are deliberately absent: the current Windows source uses activating ShowWindow paths for minimized/maximized/fullscreen transitions, and no matching Linux/Windows nonactivating physical mode contract was established here. Do not add mode flags or treat resize restoration as minimize/fullscreen qualification.

Synthetic self-check only (writes temporary evidence beneath the provided owned report/scratch directory, never launches Godot):

```sh
python3 egp-validation/vulkan-windows-lifecycle/test_oracle.py --scratch <existing-owned-scratch-directory>
```
