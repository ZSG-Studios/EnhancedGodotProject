# EGP · Slang shader packs and renderer conversion

Draft 11 · 26 December 2026 · Design, static source inventory and acceptance gates

[Master plan](EGP-Master-Plan.md) · [Runtime specification](EGP-Technical-Specification.md) · [Source audit §9](EGP-Embedded-Source-Audit.md)

**One shader language.** Engine, editor, Sandbox and community shaders are authored directly in Slang and compiled to SPIR-V for native Vulkan. Keep the existing Forward+ renderer and one RenderingDevice. No visual shader authoring, second shader language, WebGPU, Dawn, alternative renderer, upscaling or frame generation. The full set of shader families is required at launch. Device and policy checks still apply to each shader.

**Where Wasm fits.** Wasm gameplay can request materials, update parameters, enqueue approved passes and receive approved small results. The GPU executes validated SPIR-V. A Wasm custom section is a carrier for source data. The WebAssembly specification leaves interpretation of that data to the application. EGP can extract it before instantiation and can reject a package whose shader envelope is invalid even when a Wasm runtime would accept its code. [WebAssembly binary sections](https://webassembly.github.io/spec/core/binary/modules.html)

## 1 · What ships

| Product | Immutable release inputs | Runtime handling |
|---|---|---|
| Engine and editor | Maintained Slang modules, typed layouts, entry points, declared variants and controlled tool versions | EGP may build trusted internal modules ahead of time. Audit their final SPIR-V, reflection, hashes and installed provenance. Keep this route unreachable to publishers. |
| Game, mode or addon containing Wasm and custom shaders | Raw Slang, source dependencies and shader index inside a named Wasm custom section. A signed manifest identifies its carrier and digest. | Verify the whole release, extract source as bounded data without starting the module, validate and cache via the asset path. Activate gameplay separately. |
| Shader-only or other content pack without Wasm | The same source bundle and dependency declarations in a signed asset payload | No empty Wasm wrapper. Apply identical policy, compilation, cache, device and replacement checks. |
| Consumer of reusable shaders | Exact provider release, stable shader ID, parameter schema version and material preset | Resolve through declared public assets. Do not copy source implicitly into another mod or expose a provider’s filesystem. |

Gameplay source and symbols remain optional. Published custom shaders always include readable raw Slang and the dependencies needed to build them. Engine modules resolve by approved version. A third-party source dependency must be supplied in the release or as a declared immutable source-bearing dependency that the complete install includes. Record redistribution rights. No remote includes, editor machine paths, publisher SPIR-V, GPU bytecode, pipeline binaries, driver caches, precompiled Slang modules or compiler plugins. A trusted C++ editor tool may assist with source editing. It cannot register a new shader language, compiler, validator, resource grant or runtime interface. Validate the same raw source with stock tools on a clean installation without the author’s editor extension.

**Example.** A construction addon contains a client Wasm module and a highlight material. Embed the source in the client module, deliver the texture as cooked data and publish the parameter contract. The server receives only the required gameplay contract and server-side components. If all gameplay code is private to the server, publish the shader as a declared source-bearing asset pack. Where client Wasm exists, use its designated module. Never send private server code just to deliver a shader.

### Proposed source envelope

Use exactly one `egp.slang.v1` custom section in each designated carrier. The manifest identifies one authoritative source per shader. A module without shaders has no such section. Insert the section after linking and stripping, before computing artifact hashes and signing. Revalidate the packaged bytes after every toolchain change.

**Shared runtimes.** A mod with its own client Wasm module uses that module. For C# or script addons using a shared Wasm runtime, qualify a mod-owned data-only Wasm carrier for the source section. Bind its digest, the private payload and the pinned runtime separately. Keep the carrier inert, with no imports, executable code or start function. Never modify `dotnet.wasm`, the Luau interpreter or QuickJS for an individual mod. Do not append shader data to a managed assembly. Prove two mods can share the same runtime while only one changes its shader and cache. This carrier is a proposed engine adaptation. The lab has demonstrated the C module case. Shader-only asset packs still need no Wasm wrapper.

| Field group | Contents and validation |
|---|---|
| Framing | Format version, byte length, source count, asset count and table bounds. Enforce per-entry and total byte, depth and count limits before allocation. Check all ranges and reject overlap and trailing ambiguity. |
| Source table | Unique logical source IDs, normalized relative names, UTF-8 bytes, exact lengths and digests. No links, absolute paths, traversal, case collisions or ambient lookup. |
| Asset declaration | Stable package-scoped ID, shader family, stage entry points, permitted variants, capability profile, expected parameter layout and supported devices. |
| Dependency table | Local source IDs, approved engine modules by version, exact imported public module digests and transitive import closure. Detect unresolved, cyclic, undeclared and ambiguous references. |
| Material and pass records | Versioned parameters, defaults and ranges, formats, dimensions, read/write sets, sampling modes, attachment ownership, pass order, dispatch bounds, replacement slot and optional readback schema. |
| Integrity | Digest of the exact source payload in the external manifest plus the digest of the complete final Wasm or asset artifact. Do not embed a self-referential final artifact digest in its own bytes. |

Require exactly one reserved section in each designated module and none in other modules. Reject duplicates, unsupported reserved versions, missing declared data, duplicate asset IDs, undeclared source, invalid UTF-8 and truncated ranges. Do not execute a start function, link gameplay, evaluate build hooks or instantiate a provider while inspecting this data. Allow unrelated legitimate custom sections only within overall Wasm policy and size limits. Verify imports and gameplay shape independently. A shader-only failure can block an affected mod or join even if its gameplay code validates.

## 2 · What creators can express

Expose resource claims through the public EGP schema. The game or mode exports technical capabilities. The server can narrow them. Developer support preferences alone do not prevent an otherwise permitted replacement. Any game-owned effect may have an authorized replacement, including visibility and HUD effects. An effect slot does not grant UI event authority or access to hidden entities. User-configured provider ordering, conflict warnings and unsupported notices apply before activation.

| Family | Intended power | Enforced boundary and representative check |
|---|---|---|
| Spatial and materials | Mesh deformation, lighting inputs, decals, transparency, depth and shadow behavior through declared stages | Validate bounds, vertex layouts, draw amplification, attachment access, instance ownership and shadow variants. Compare the welded gate and drone motion against reference poses. |
| Canvas, game UI and world panels | Textured controls, animated HUD elements, masks, custom game menus and interactive panel effects | Respect clipping, color space, surface ownership and input separation. Test competing HUD effects with a separate UI provider. Only the winning effect draws in that slot. Only the authorized UI provider receives events. |
| Sky and fog | Sky radiance, weather parameters, volumetric effects and approved environment contributions | Limit resolution, volumes, samples, updates and storage. Stable lighting and bounded work during an environment transition. |
| Particles | Simulate and draw approved emitter data, trails, collisions for visual effects and indirect work through bounded engine primitives | Cap emitter capacity, spawn rate, workgroups, memory and draw counts. Particle results cannot change server physics. |
| Post-processing | Approved color, depth, motion, history and compositing passes at declared points in the frame | Inputs are explicit views of permitted game content. Reject undeclared depth or history reads, ordering cycles, cross-view leakage, protected overlays and reconstruction of a reduced-resolution scene. |
| Compute | Typed storage, declared image operations, reductions, bounded dispatch and asynchronous results | Validate the final program, declared workgroup sizes, execution bounds and all reachable buffers. Test cancellation, resource exhaustion and restricted reads. |

All families share the same validated Slang route. Required unsupported features reject the affected release for that device. Never choose a substitute to conceal a failed capability, budget or fidelity check. Native scene and output dimensions remain equal. Internal effect buffers such as shadow maps and bloom levels must not become a lower-resolution main scene or a frame synthesis path.

## 3 · Admission from source to device

1. **Bind the candidate.** Resolve package, shader, dependency versions, device capabilities, effect slots and effective policy. Check all declared variants and the maximum cost of simultaneous packages. Agree on stable assets, source and layout identities, permitted replacements and required capabilities in the shared contract. The headless server can verify this policy without a graphics device or client pipeline. Each graphical client verifies the applicable signed target artifacts and qualifies its own pipelines before admission. Never require different devices to produce identical local cache bytes. See [technical §4](EGP-Technical-Specification.md).
2. **Extract and isolate.** Use a restricted process with only that approved source closure and pinned engine inputs. Resolve imports through a closed virtual source tree. No ambient disk search, credentials, network, arbitrary host files, user configuration, project scripts, subprocesses or device access. Keep any EGP-controlled compiler scratch inside the owning mod folder. Reject an unavailable containment mechanism. Apply the same boundary to editor preview, thumbnails, cook and startup.
3. **Compile direct Slang.** The engine supplies target, profile, entry points, flags, feature definitions and specialization ranges. Request direct SPIR-V output. Pin compiler binaries, standard modules, validator, grammar, renderer headers, reflection library and any optimizer as one qualified set. Eliminate alternate backends and shell fallthrough. Limit compile CPU time, wall time, resident memory, diagnostics, output size, import depth and expanded variants. [Slang compilation options](https://docs.shader-slang.org/en/stable/external/slang/docs/command-line-slangc-reference.html) · [SPIR-V target](https://docs.shader-slang.org/en/stable/external/slang/docs/user-guide/a2-01-spirv-target-specific.html)
4. **Inspect the final program.** Pass sealed compiler output to a separate restricted validator. The broker checks that its receipt names the exact final bytes, target, current policy and approved toolchain. Never accept a compiler’s own success flag as that receipt. Reflect entry points, offsets, strides, descriptors, push constants, image types, specialization constants, workgroup sizes and stage interfaces independently. Compare with the declared layout and Slang reflection. Reject unexpected capabilities, extensions and resources. Revalidate the final output after any transform or specialization affecting policy. [Slang reflection](https://docs.shader-slang.org/en/latest/external/slang/docs/user-guide/09-reflection.html) · [SPIRV-Tools validator limits](https://github.com/KhronosGroup/SPIRV-Tools#validator)
5. **Enforce EGP policy.** Structural validation cannot establish permission or bounded cost. Require statically bounded work or a qualified engine-enforced limit for each reachable path. Reject unbounded loops and resource expansion, unrestricted device addresses, unknown side effects, unsupported pointer modes and undeclared reads or writes. Restrict dynamic indexing to authorized ranges and use the applicable device robustness controls. Verify control flow, resource access and effective pipeline state after specialization. Reject operations for which the required bound cannot be established. [Vulkan robustness](https://docs.vulkan.org/guide/latest/robustness.html)
6. **Build the pass graph.** The host assigns resource views, descriptor layouts, attachments, transitions, barriers and synchronization. Check first use, initialized ranges, aliases, access modes, per-view lifetime, write hazards, history dependencies and total resource reservations. Double-buffer explicit previous-frame reads. No same-frame dependency cycles. Clear transient memory before crossing trust domains. An isolated compiler can return bytes and diagnostics only.
7. **Admit or reject.** EGP validates the exact bytes that will reach its single Vulkan device. Build pipelines only after all checks pass. Account for actual device, pipeline, driver and format compatibility. Create immutable handles bound to the owner, world, policy generation and device generation. Activate the package as a complete candidate only after assets and optional gameplay pass independently.
8. **Draw and observe.** Only the renderer records work. Measure allocation, GPU timestamps, dispatches, pass counts, draw amplification, readback and frame costs by package and aggregate. Check permissions and reservations again at submission. Keep OS and platform recovery controls accessible. A submitted GPU workload cannot be assumed preemptible. Compiler and driver defects remain residual risks even with these controls.

**Revocation and device loss.** A narrower grant blocks queued submissions immediately. Retire outstanding operations using their original ownership and device generations. Discard their results and prevent stale views from entering a later frame or history buffer. Retain allocations until the renderer can establish completion or has safely torn down the lost device. A missing fence on a lost device cannot stall recovery indefinitely. On recreation rebuild only from eligible inputs, recheck budgets and capabilities and issue new handles. Test revocation after recording, after submission and before result delivery. A late completion cannot reach a new owner.

**Trusted surfaces.** Compose exit, disconnect, consent, microphone indicators, conflict notices, unsupported status, moderation and recovery controls after all creator work. Never return an image containing them through a game pass, future history view, screen capture API or readback channel. Keep protected input priority and hit testing independent. Enforce a separate debug/preview boundary in the editor. Rendering permission cannot authorize behavior, and interactive UI permission cannot authorize shader resources.

### S1 toolchain inputs

The current N0 engine and the trial validator use different SPIR-V header revisions. Keep build inputs explicit and isolated. The difference alone cannot establish whether a particular binary is valid for a device. Use the exact sources in [audit §§2, 8–9](EGP-Embedded-Source-Audit.md).

| Component | First trial | Required evidence |
|---|---|---|
| Slang | `v2026.24.2` at `b657bfa7` | Direct SPIR-V only. Record compiler data, feature switches, standard modules, target profile and output digest. |
| SPIRV-Tools | `262bdab4` with the SPIRV-Headers revision `b824a462` specified in [its dependency file](https://github.com/KhronosGroup/SPIRV-Tools/blob/262bdab48146c937467f826699a40da0fdfc0f1a/DEPS) | Use the declared input grammar in a separate build directory. Confirm which headers generated the validator tables. Pass immutable bytecode and bounded values across the boundary. |
| Retained renderer | N0 engine `b29b57a0` records Vulkan-Headers 1.4.372 `b32b336a`, SPIRV-Headers `ce4f29cd` and SPIRV-Reflect `add6af02` | Reflect the exact final module and compare it to the declared layout, compiler reflection and actual device support. Keep C++ types private. Header versions alone cannot set the runtime minimum. |

Run representative passes for every supported family with the selected target environments. Include boundary features, rejected capabilities, optimized and specialized outputs and a stale cache from a different validator. If the validator or independent reflection cannot verify a required feature, reject that input and qualify a revised matched set before promotion. Never skip validation, lower requirements silently or route the shader through a legacy compiler.

## 4 · Wasm operations, readback and caching

The names below describe proposed public operations. All guest adapters share their semantics. A request returns a scoped handle or a structured failure. No operation exposes a Vulkan pointer, arbitrary buffer, descriptor set, raw shader text compilation or unrestricted frame access.

| Operation | Checks at acceptance and completion |
|---|---|
| Resolve shader or preset | Match declared dependency, stable ID, parameter version, policy and device generation. Reject a stale or foreign handle. |
| Create material and set parameters | Validate type, finite value, range, array length, resource ownership and schema version. Batch updates for an explicit frame boundary. |
| Request effect replacement | Bind an exported game-owned slot to the authorized winning provider. Apply notices first. Invalidate obsolete draw state. Leave input routing with the authorized UI provider. |
| Enqueue pass or compute | Bind typed resource views and allowed constants. Bound workgroup products, pass count, indirect work and cumulative budget before recording commands. |
| Request readback | Select only a small range of the caller’s own expressly approved output. Require a declared result type, length, byte ceiling, outstanding limit and aggregate rate budget. |
| Poll, cancel or receive result | Return a typed copy after completion through the broker, with request ID and original generation. Release resources exactly once. Drop stale or cancelled completions. |

**Readback is a disclosure decision.** Track which inputs can contribute to a readable output across passes, aliases, history and control flow. Treat unknown dependencies as restricted. An owned output is ineligible if any contributing source lacks permission to disclose its data. Block copied protected resources, other mods’ private outputs, hidden gameplay state, presentation images, moderation layers, arbitrary depth/history views and uninitialized padding. Enforce both per-request and rolling aggregate limits to prevent reconstructing a forbidden large read with many small requests. Use nonblocking staging and a completion fence, then recheck ownership, policy, range, device and world epoch before returning sanitized typed values. Never wait for readback on a simulation or render-critical thread. No client result can settle authoritative hits, rewards, visibility or ownership.

**Resource budget record.** Before enabling each device class, define upper bounds for total source and compiled bytes, compile concurrency, entry points, permutations, instructions or bounded path cost, sampled resources, writable bytes, shared memory, workgroup dimensions, invocation count, per-frame pass count, readback bytes and in-flight requests. Check the intersection of hardware, platform, game, server, profile and remaining frame reservations. Record the declared, reflected and observed amounts. Reject overflow, unset mandatory budgets and overcommit. A fast average cannot excuse an unbounded contract.

**Failure handling.** Block the affected package or join on a failed source, policy, pipeline, device or budget check. Retain the last eligible working revision with its matching save. Do not roll back acknowledged progress. Follow [technical §5](EGP-Technical-Specification.md) if recovery needs a newer durable generation. During play stop new submissions for a failing effect, expire handles and isolate the affected package. If required, leave the session safely with an actionable diagnostic. A shader failure never selects a hidden fallback. Quarantine repeated device-loss candidates for that device until revalidated. Use safe platform recovery UI without invoking the rejected effect. Report package, shader, variant, digest, device, reason and limit. Redact local paths and private inputs.

### Installed cache

- Keep all rebuildable shader artifacts inside the installed mod’s own `.data/` folder. Never append compiled bytes to Wasm or change a published file. Use a dedicated cache namespace per mod. Keep compiler scratch and incomplete writes inside the same mod folder. `.data/` never enters package hashes, exports, Workshop uploads, durable saves or backups.
- Key SPIR-V by exact release, source closure, engine modules, shader profile, entry point, variant, parameter layout, compiler, validator, grammar and reflection identities, settings, effective policy, target environment, relevant device features and downstream transform identity. Key device-specific pipelines independently by the actual device and driver compatibility information, layout and final module digest. No driver cache sharing across incompatible devices or mods. [Vulkan pipeline caches](https://docs.vulkan.org/spec/latest/chapters/pipelines.html)
- Only EGP can publish an entry. Recheck size, integrity, trusted provenance, declared identity, current rights and final program validation on reuse. Treat an untrusted or missing provenance record as a miss. Never feed externally supplied driver cache bytes to the renderer. If origin cannot be established, rebuild from verified source. Use a private, bounded staged write followed by atomic publication and a generation check. Serialize competing writes by artifact key.
- Profiles may reference a matching artifact in the same mod folder. Separate entries when an input differs. Clearing one profile releases only its references. Mod and global clears invalidate all corresponding references. Defer destruction until all readers and fences have finished. A cache clear during compilation invalidates that writer’s generation. Verify that neither a stale writer nor a new driver can resurrect an obsolete entry.

## 5 · Conversion order and acceptance

Keep isolated engineering baselines only long enough to compare retained functionality. Never expose the old compiler as a released fallback. Graphics checks use the supported Windows and Linux native Vulkan configurations. CPU-only source and cache checks do not qualify the GPU.

### EGP-Wasm signed pack comparison

The Windows x64 Pack7 result in [audit §8](EGP-Embedded-Source-Audit.md) is the starting fixture. Use `v2/packs/README.md`, `packs.ps1` and its recorded release and install manifests. The trusted C module grew from 435 to 2,429 bytes after adding readable vertex, fragment and include sources. A six-file, 6,354-byte release held the signed manifest and detached signature, final module and three cooked static meshes from glTF, GLB and ASCII FBX. No publisher SPIR-V was required. Verify signature, source closure and asset identity before starting the guest.

The lab recorded 30 controls, independent Vulkan 1.2 SPIR-V validation and matching reflection for both stages on cold and in-process cached paths. The two paths yielded identical shader bytes. The installed runtime contained 18 files totaling 44,639,563 bytes before captures. The 300-tick headless run and 100-tick GPU run each had seven owners, 43 bodies and no skips. The GPU run recorded seven contacts and four 1440 × 900 views with projected mesh and lane checks.

Repeat with the current eight-language dashboard, then EGP’s own renderer and restricted workers on both targets. Add process-restart cache checks, per-mod cache ownership, shared runtime carriers, authorized resources and every shader family. The lab’s visual meshes do not prove collision import. Its trusted fixture, development signature, resource-free shaders and in-process cache do not establish general distribution, production isolation, device minimums or the native 1440p performance gate.

### Renderer conversion gates

| Gate | Required work | Evidence to advance |
|---|---|---|
| S0 · Baseline | Record the source graph, exact reference devices and drivers for comparison, native Vulkan baseline, existing materials, templates, variants and representative captures. Use qualification results to select final minimums. Record each producer’s disposition. | Correlate the tracked paths below with generated modules, registered editor routes, real pipeline requests and build recipes. Missing coverage stays open. |
| S1 · Compiler | Qualify direct Slang in a private worker with a closed input tree, the explicit §3 inputs, exact target, reflection and independent validation. | Start with graphics and compute on each platform. Cover every declared family before closing S1. Reject undeclared inputs, over-budget variants, wrong target features, malformed modules and worker failure. |
| S2 · Renderer | Port common layouts, geometry, lighting, shadows, culling, skinning, canvas, sky, fog, particles and post effects. Exclude every upscaler. | Compare stage interfaces, outputs, depth, motion, HDR, transparency, indirect commands, compute buffers, synchronization and native dimensions against pinned references. |
| S3 · Tools and UI | Port lightmapping, supported compression tools, editor previews, gizmos, built-in materials, defaults and EGP UI passes. Replace text tooling with direct Slang diagnostics. | Verify both offline and incremental cooking, changed dependencies, busy inventory, moving panels, all editor surfaces and clean exports. Reject graph assets, legacy shader formats and binary injection. |
| S4 · Community | Admit every supported family through standalone source packs and embedded sections. Exercise typed materials, allowed replacements, dispatch and bounded readback. | Prove extraction before any Wasm start, every supported guest carrier and a standalone asset pack, no private file reads, no cross-mod writes, no protected overlay access and server enforcement. |
| S5 · Integrated parity | Qualify retained producers, generated variants and device classes. Compare equal scenes, native quality, cold and warm pipelines, cost and diagnostics. | Every retained entry has a passing disposition. Clear, corrupt and invalidate caches. Port the cache stress and Linux race checks from [audit §11](EGP-Embedded-Source-Audit.md). Exercise policy change, device recreation, rejection and recovery. Record per-feature tolerance before capture. |
| S6 · Retirement | Remove glslang, GLSL builders and baking routes, visual shader code, old grammar and loaders, FSR, alternate target dependencies and inactive installation paths after S5. | Check source, generated files, link maps, dynamic loads, legacy flags, stale upgrades, clean installed packages and editor startup. Repeat affected parity and maximum-quality performance tests on the final artifact. |

**Per-variant receipt.** Record logical asset and pass, stage, variant keys and specialization values, producer and owning profile, old fixture or intentional removal, new Slang source, input and output digests, dependency closure, layout diff, reference device and driver, numerical or image tolerance, CPU/GPU timings and outcome. Exact comparisons apply to declared integer outputs and ABI layouts. Define justified tolerances for floating-point or image output before comparing. Verify temporal sequences, resize, pause, device loss and cache misses. Do not declare parity based only on compilation, a screenshot or one GPU.

**Minimum rejection matrix.** Exercise a malformed source section, an unknown required stage, an include cycle, a missing source dependency, unsupported device features, invalid layout, unbounded work, conflicting writes, wrong owner, expired grants, indirect copying into readable data, a canceled callback, a hidden-entity request, over-budget combined packs, stale pipeline identity and a cache clear during an in-flight frame. A failed required case blocks promotion. Reproduce using short targeted traces under master §12.

## 6 · Source inventory

Static input E-new is engine `b4965cd94770afcce4220e6ac74649752b58fb24`. R-new is root `476bac5d01a59cafa36aae1d14ed1247bfe541cb`. They were inspected separately. The selected N0 inputs are engine `b29b57a0` and root `f5e32ebb`. The [source audit §2](EGP-Embedded-Source-Audit.md) identifies the gitlink changes needed before qualifying a build.

### Tracked shader files

The E-new tracked tree contains **126 GLSL paths**. Of these, **103** are renderer or tool conversion inputs, **6** are legacy build fixtures to replace and **17** are upscaling inputs to retire. These categories count paths, including shared includes. They do not count actual entry points, runtime pipelines or compiled permutations. R-new has an additional compute fixture. The static scan covered the extensions GLSL, Slang, GDShader, GDShaderInc, HLSL, WGSL, vertex, fragment and compute files. Repeat against each selected source set and generated output. The proposed N0 trees match the 126 tracked engine GLSL paths and the 116 embedded source markers listed below, with the same root `egp-validation/vulkan-core/compute.glsl` fixture. The FSR build references below remain present. Independently recheck generated and vendor sources after integration.

Each row combines its exact directory with the listed filenames. Files in nested directories are listed separately. The 50 ordinary effect files share a directory with the single FSR upscaler but have different dispositions.

**`modules/betsy/`** · 5 paths

Port tool input · 5

- `alpha_stitch.glsl`, `bc1.glsl`, `bc4.glsl`, `bc6h.glsl`, `rgb_to_rgba.glsl`

**`modules/lightmapper_rd/`** · 5 paths

Port tool input · 5

- `lm_area_lights_inc.glsl`, `lm_blendseams.glsl`, `lm_common_inc.glsl`, `lm_compute.glsl`, `lm_raster.glsl`

**`servers/rendering/renderer_rd/shaders/`** · 27 paths

Port retained renderer input · 27

- `area_lights_inc.glsl`, `bicubic_filter_inc.glsl`, `blit.glsl`, `canvas.glsl`, `canvas_occlusion.glsl`, `canvas_sdf.glsl`
- `canvas_uniforms_inc.glsl`, `cluster_data_inc.glsl`, `cluster_debug.glsl`, `cluster_render.glsl`, `cluster_store.glsl`, `decal_data_inc.glsl`
- `giprobe_write.glsl`, `half_inc.glsl`, `light_data_inc.glsl`, `oct_inc.glsl`, `particles.glsl`, `particles_copy.glsl`
- `samplers_inc.glsl`, `scene_data_inc.glsl`, `scene_forward_aa_inc.glsl`, `scene_forward_gi_inc.glsl`, `scene_forward_lights_inc.glsl`, `scene_forward_streaming_inc.glsl`
- `scene_forward_vertex_lights_inc.glsl`, `skeleton.glsl`, `tex_blit.glsl`

**`servers/rendering/renderer_rd/shaders/effects/`** · 51 paths

Port retained renderer input · 50

- `blur_raster.glsl`, `blur_raster_inc.glsl`, `bokeh_dof.glsl`, `bokeh_dof_inc.glsl`, `bokeh_dof_raster.glsl`, `copy.glsl`
- `copy_to_fb.glsl`, `cube_to_dp.glsl`, `cube_to_octmap.glsl`, `luminance_reduce.glsl`, `luminance_reduce_raster.glsl`, `luminance_reduce_raster_inc.glsl`
- `motion_vector_inc.glsl`, `motion_vectors.glsl`, `motion_vectors_store.glsl`, `octmap_downsampler.glsl`, `octmap_downsampler_raster.glsl`, `octmap_filter.glsl`
- `octmap_filter_raster.glsl`, `octmap_roughness.glsl`, `octmap_roughness_inc.glsl`, `octmap_roughness_raster.glsl`, `resolve.glsl`, `resolve_raster.glsl`
- `roughness_limiter.glsl`, `screen_space_contact_shadows.glsl`, `screen_space_reflection.glsl`, `screen_space_reflection_downsample.glsl`, `screen_space_reflection_filter.glsl`, `screen_space_reflection_hiz.glsl`
- `screen_space_reflection_resolve.glsl`, `shadow_frustum.glsl`, `smaa_blending.glsl`, `smaa_edge_detection.glsl`, `smaa_weight_calculation.glsl`, `sort.glsl`
- `specular_merge.glsl`, `ss_effects_downsample.glsl`, `ssao.glsl`, `ssao_blur.glsl`, `ssao_importance_map.glsl`, `ssao_interleave.glsl`
- `ssil.glsl`, `ssil_blur.glsl`, `ssil_importance_map.glsl`, `ssil_interleave.glsl`, `subsurface_scattering.glsl`, `taa_resolve.glsl`
- `tonemap.glsl`, `vrs.glsl`

Retire upscaling · 1

- `fsr_upscale.glsl`

**`servers/rendering/renderer_rd/shaders/effects/fsr2/`** · 8 paths

Retire upscaling · 8

- `fsr2_accumulate_pass.glsl`, `fsr2_autogen_reactive_pass.glsl`, `fsr2_compute_luminance_pyramid_pass.glsl`, `fsr2_depth_clip_pass.glsl`, `fsr2_lock_pass.glsl`, `fsr2_rcas_pass.glsl`
- `fsr2_reconstruct_previous_depth_pass.glsl`, `fsr2_tcr_autogen_pass.glsl`

**`servers/rendering/renderer_rd/shaders/environment/`** · 12 paths

Port retained renderer input · 12

- `gi.glsl`, `sdfgi_debug.glsl`, `sdfgi_debug_probes.glsl`, `sdfgi_direct_light.glsl`, `sdfgi_integrate.glsl`, `sdfgi_preprocess.glsl`
- `sky.glsl`, `volumetric_fog.glsl`, `volumetric_fog_process.glsl`, `voxel_gi.glsl`, `voxel_gi_debug.glsl`, `voxel_gi_sdf.glsl`

**`servers/rendering/renderer_rd/shaders/forward_clustered/`** · 4 paths

Port retained renderer input · 4

- `best_fit_normal.glsl`, `integrate_dfg.glsl`, `scene_forward_clustered.glsl`, `scene_forward_clustered_inc.glsl`

**`tests/python_build/fixtures/glsl/`** · 3 paths

Replace build fixture · 3

- `_included.glsl`, `compute.glsl`, `vertex_fragment.glsl`

**`tests/python_build/fixtures/rd_glsl/`** · 3 paths

Replace build fixture · 3

- `_included.glsl`, `compute.glsl`, `vertex_fragment.glsl`

**`thirdparty/amd-fsr2/shaders/`** · 8 paths

Retire upscaling · 8

- `ffx_fsr2_accumulate_pass.glsl`, `ffx_fsr2_autogen_reactive_pass.glsl`, `ffx_fsr2_compute_luminance_pyramid_pass.glsl`, `ffx_fsr2_depth_clip_pass.glsl`, `ffx_fsr2_lock_pass.glsl`, `ffx_fsr2_rcas_pass.glsl`
- `ffx_fsr2_reconstruct_previous_depth_pass.glsl`, `ffx_fsr2_tcr_autogen_pass.glsl`

### Embedded and generated sources

In E-new, a case-sensitive line scan of tracked `.cpp` and `.h` files outside top-level `thirdparty/` for `shader_type ` with a trailing space, `#version 450`, `#[compute]`, `#[vertex]` or `#[fragment]` returned **116 matching lines in 38 paths**. The same broad scan at `b29b57a0` reproduced 116 lines across 38 paths. The narrower search for a named shader family, numeric version or bracketed stage returned 46 lines in 26 paths, all covered below. Comments, variables, tests and grammar definitions can also match. Individual rows are inspection tasks. Confirm generated strings and actual pipeline consumers with S0 traces.

| E-new path | Matching lines | Action |
|---|---|---|
| `editor/animation/animation_player_editor_plugin.cpp` | 2312 | Port editor preview or gizmo |
| `editor/scene/3d/gizmos/chain_ik_3d_gizmo_plugin.cpp` | 53 | Port editor preview or gizmo |
| `editor/scene/3d/gizmos/spring_bone_3d_gizmo_plugin.cpp` | 59, 320 | Port editor preview or gizmo |
| `editor/scene/3d/gizmos/two_bone_ik_3d_gizmo_plugin.cpp` | 53 | Port editor preview or gizmo |
| `editor/scene/3d/node_3d_editor_plugin.cpp` | 1093, 1218, 1466, 1500, 3951 | Port editor preview or gizmo |
| `editor/scene/3d/skeleton_3d_editor_plugin.cpp` | 1412, 1688 | Port editor preview or gizmo |
| `editor/scene/texture/texture_3d_editor_plugin.cpp` | 45 | Port editor preview or gizmo |
| `editor/scene/texture/texture_editor_plugin.cpp` | 56 | Port editor preview or gizmo |
| `editor/scene/texture/texture_layered_editor_plugin.cpp` | 46, 79, 115 | Port editor preview or gizmo |
| `editor/shader/shader_text_editor.cpp` | 659, 660, 662 | Replace legacy language tooling |
| `editor/shader/text_shader_language_plugin.cpp` | 42, 43 | Replace legacy language tooling |
| `modules/betsy/image_compress_betsy.cpp` | 464, 567, 571, 574, 577, 580 | Check generated tool stages |
| `modules/openxr/extensions/openxr_visibility_mask_extension.cpp` | 47 | Port if active in a supported target, otherwise record exclusion |
| `modules/openxr/scene/openxr_composition_layer.cpp` | 47 | Port if active in a supported target, otherwise record exclusion |
| `modules/visual_shader/editor/visual_shader_editor_plugin.cpp` | 5321, 9491 | Retire graph producer |
| `modules/visual_shader/shader_graph.cpp` | 1231 | Retire graph producer |
| `modules/visual_shader/visual_shader.cpp` | 1040, 1838, 2417, 2864, 2880, 2892, 2899, 3048, 3456, 3470, 3487, 3516, 3520, 3537 | Retire graph producer |
| `modules/visual_shader/visual_shader.h` | 493, 498, 558, 563 | Retire graph producer |
| `modules/visual_shader/vs_nodes/visual_shader_particle_nodes.cpp` | 1180, 1197, 1205, 1210, 1217, 1222, 1225, 1228, 1233, 1236, 1241, 1255, 1262, 1269, 1276, 1283, 1287, 1291, 1298, 1302, 1309, 1328, 1332, 1343, 1379, 1391, 1397, 1401, 1407 | Retire graph producer |
| `scene/3d/trail_3d.cpp` | 68, 95, 122, 132 | Replace material or source producer |
| `scene/gui/color_picker_shape.cpp` | 46, 72 | Cover effect in native UI before retiring old widgets |
| `scene/gui/graph_edit.cpp` | 226 | Cover effect in native UI before retiring old widgets |
| `scene/resources/3d/fog_material.cpp` | 151 | Replace material or source producer |
| `scene/resources/3d/sky_material.cpp` | 310, 500, 742 | Replace material or source producer |
| `scene/resources/blit_material.cpp` | 44 | Replace material or source producer |
| `scene/resources/canvas_item_material.cpp` | 86 | Replace material or source producer |
| `scene/resources/material.cpp` | 753 | Replace material or source producer |
| `scene/resources/particle_process_material.cpp` | 199 | Replace material or source producer |
| `servers/rendering/renderer_rd/environment/fog.cpp` | 274 | Port or classify renderer source |
| `servers/rendering/renderer_rd/environment/sky.cpp` | 831, 901 | Port or classify renderer source |
| `servers/rendering/renderer_rd/forward_clustered/scene_shader_forward_clustered.cpp` | 941, 971, 995 | Port or classify renderer source |
| `servers/rendering/renderer_rd/renderer_canvas_render_rd.cpp` | 2084, 2112 | Port or classify renderer source |
| `servers/rendering/renderer_rd/storage_rd/material_storage.cpp` | 2277, 2300, 2537, 2552 | Inspect bindings, embedded defaults and diagnostics |
| `servers/rendering/renderer_rd/storage_rd/material_storage.h` | 296, 522 | Inspect bindings, embedded defaults and diagnostics |
| `servers/rendering/renderer_rd/storage_rd/particles_storage.cpp` | 137 | Inspect bindings, embedded defaults and diagnostics |
| `servers/rendering/renderer_rd/storage_rd/texture_storage.cpp` | 746 | Inspect bindings, embedded defaults and diagnostics |
| `servers/rendering/shader_language.cpp` | 9513, 11772 | Retire legacy grammar |
| `tests/servers/rendering/test_shader_language.cpp` | 82, 118, 135 | Replace with Slang coverage |

A second scan covered source setters, code creation, GLSL compilation, SPIR-V and bytecode creation and general `set_code` calls. Of 49 matching files, these 16 fell outside the first list. Review call sites and exclude unrelated setters with a reason.

- `editor/scene/material_editor_plugin.cpp`
- `modules/glslang/register_types.cpp`
- `modules/glslang/shader_compile.h`
- `modules/lightmapper_rd/lightmapper_rd.cpp`
- `scene/resources/shader.cpp`
- `scene/resources/shader_include_resource_format.cpp`
- `scene/resources/shader_resource_format.cpp`
- `servers/rendering/dummy/storage/material_storage.cpp`
- `servers/rendering/dummy/storage/material_storage.h`
- `servers/rendering/renderer_rd/shader_rd.cpp`
- `servers/rendering/rendering_device.cpp`
- `servers/rendering/rendering_device.h`
- `servers/rendering/rendering_device_binds.cpp`
- `servers/rendering/rendering_server.h`
- `servers/rendering/rendering_server_default.h`
- `servers/rendering/storage/material_storage.h`

### Non-file entry points and deletion checks

| Source evidence | Conversion or retirement action |
|---|---|
| E-new `servers/rendering/rendering_device.cpp:278–284,9481,10395–10407` and `rendering_device_binds.cpp:205` in the same directory | Two distinct paths can call the legacy compiler. Route retained internal work through the approved service. Remove old public source and binary calls and their registration. |
| E-new `modules/visual_shader/register_types.cpp:48–67` and `scene/register_scene_types.cpp:1271` onward | Remove the graph module, conversion plugins and compatibility names. Retire the old shader language and include resources. Preserve unrelated graph controls only until required non-shader tools have replacements. |
| E-new `servers/rendering/renderer_rd/forward_clustered/render_forward_clustered.cpp:93,1845–1850,2539`, `effects/fsr.*`, `effects/fsr2.*` and `effects/spatial_upscaler.h` under `renderer_rd/` | Retire upscaling allocation, render branches, labels and dispatch. Verify native-size anti-aliasing, motion vectors and unrelated effects separately. Retain no lower-resolution reconstruction option. |
| E-new `scene/main/viewport.cpp:5631–5632`, `servers/rendering/rendering_server.cpp:2942–2943,3776–3778` | Remove FSR enums and reduced main-scene scaling settings, hints, UI, project overrides and export paths. Confirm native render and output extents at runtime after resize. |
| E-new `xmake/graph.lua:223`, `xmake/vendor.lua:79`, `xmake/vendors.lua:6`, R-new `egp-tools/xmake/dependencies/engine-modules.json:664` onward | Remove FSR-specific include rules, vendor lists and inventory entries with their last consumer. Review both AMD source folders, generated modules, notices and cache fixtures. Preserve attribution for retained and archived material. |
| E-new shader generator, include database, legacy text importer and shader-baker export plugins in [source audit §9](EGP-Embedded-Source-Audit.md) | Replace dependency discovery and generated blobs, including platform-specific baking, with direct Slang outputs. Separate engine-built artifacts from mandatory creator source. Check clean and incremental builds. |
| R-new `egp-project/demos/egp_demo/EgpDemo.DroneVisuals.cs:29` and `egp-validation/vulkan-core/compute.glsl:1` | Replace the spatial literal with an embedded Slang source bundle and the standalone compute probe with a native test plus a public-API fixture. Verify pose blending, instancing, storage output, synchronization, resource denial and no managed host. |

**Inventory limit.** Source filenames cannot reveal every generated combination, dynamically selected specialization, third-party include, embedded distribution payload or build artifact. At S0 merge this list with generation receipts and registered pipeline traces, record newly discovered producers and require a unique S5 disposition for every retained variant. The inventory alone authorizes no source removal.
