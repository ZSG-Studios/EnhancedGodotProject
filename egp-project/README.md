# Enhanced Godot Project (EGP)

Signal Recovery is the C# game that opens from this Godot project. Drive a
salvage rover to three relay stations and bring the recovered cores back to the
landing pad. [Controls and multiplayer launch instructions](demos/egp_demo/README.md) ·
[Godot scene](demos/egp_demo/egp_demo.tscn)

## Set up on Windows and Linux x86_64

The current graphical target is **Vulkan Forward+ on Windows and Linux x86_64**. Other platforms and graphics backends are outside this qualification. Recorded results apply to their named frozen artifacts; editing this checkout does not qualify a new product.

For a game-only edit, use the [existing editor bundle and matching base prefix](../README.md#build-and-validation-pipeline). See [validation](../egp-validation/README.md#stage-and-run) for a focused consumer check on an owned prepared copy. The supported inputs are the matching Godot 4.8 Mono EGP editor, Godot.NET.Sdk, private .NET SDK 11.0.101/runtime 11.0.1 with net11.0 packages, PowerShell 7.2 or later and project-pinned xmake.

For changes to the editor or base producers, select isolated `XMAKE_CONFIGDIR` and `XMAKE_GLOBALDIR` under `.egp-data/cache/xmake`. From the assigned workspace in the Dev-Windows or Dev-Linux container on the build server, select the affected target. Each container keeps its workspace on its own local disk. For a Windows candidate, the target sequence is:

~~~powershell
xmake f -p windows -a x64 -m debug --egp_graphics=vulkan
xmake build -j32 egp-editor
xmake build -j32 egp-base
xmake build -j32 egp-project
~~~

For a Linux candidate, use the same targets with the Linux configuration:

~~~bash
xmake f -p linux -a x86_64 -m debug --egp_graphics=vulkan
xmake build -j32 egp-editor
xmake build -j32 egp-base
xmake build -j32 egp-project
~~~

Run these producer targets only when their inputs changed; a game-only edit consumes the qualified bundle and addon prefix. New server builds use all 32 logical CPUs and OS-available RAM without application caps or memory-based compiler throttling. All Windows and Linux compilation and headless/CPU/import/network checks run on the build server, in the Dev-Windows and Dev-Linux containers (Linux is Fedora); Vulkan checks there use the Lavapipe software driver. Physical GPU checks alone run on the development PC under Windows. GPU consumers use immutable hash-qualified artifacts with assigned guards. Preserve live sessions and output ownership.

The graph selects the matching SDK/feed. `egp-project` builds an isolated managed consumer. Use the recorded readiness evidence for its named platform candidate and run the required gates for a changed candidate.

The default addon prefix is
`.egp-data/build/xmake/<platform>/<arch>/<mode>/install/project/addons`.
The editor and adjacent GodotSharp are in the verified generated bundle identified
by its receipt. No build target installs into this game or imports it automatically.
The owning project coordinator must separately approve physical-copy/hash and
consumer checks before activation. Windows editor-mode import requires a suitable
network-approved runner in the Dev-Windows container because headless editor initialization can open sockets. Linux network checks run in the Dev-Linux container in owned disposable state.

## Launch

After that activation handoff, open `egp-project/project.godot` manually in the
matching qualified bundle editor and press **F5**. Use the bundle receipt's editor
path; the retired `egp-engine/bin` location is not the xmake product output.
Launching the game is a separate runtime step, not part of addon staging. For a graphical command-line launch on either platform, explicitly select `--rendering-method forward_plus --rendering-driver vulkan` (see the demo guide). CPU-only checks instead use `--headless --rendering-method dummy --rendering-driver dummy`; these are not GPU qualification.

The editor provides Jolt Physics for both 2D and 3D. The required base profile
stages Friflo ECS, LiteNet, JoltLN compatibility, LimboAI, and Opus. Select optional targets explicitly,
for example `xmake build -j32 egp-addon-glaze`, only after that module/platform is
qualified. `egp-addons-all` requires every requested optional target to be
supported; it is not the default or an all-platform acceptance claim. Activate
optional payloads through the same owning-project handoff. See the
[extension tracker](../egp-tools/egp-extension-upstream.md) for integration
details and the [validation guide](../egp-validation/README.md) for testing.
