# Enhanced Godot Project (EGP)

Signal Recovery is the C# game that opens from this Godot project. Drive a
salvage rover to three relay stations and bring the recovered cores back to the
landing pad. [Controls and multiplayer launch instructions](demos/egp_demo/README.md) ·
[Godot scene](demos/egp_demo/egp_demo.tscn)

## Set up on Windows x64

Use the matching workspace Godot 4.8 Mono editor and Godot.NET.Sdk,
.NET 10, PowerShell 7.2 or later, and the project-pinned xmake. Select isolated
`XMAKE_CONFIGDIR` and `XMAKE_GLOBALDIR` directories under `.egp-data/cache/xmake`.
From the workspace root, build the product bundle and required addon profile:

~~~powershell
xmake f -p windows -a x86_64 -m debug
xmake build -j2 egp-editor
xmake build -j2 egp-base
xmake build -j1 egp-project
~~~

These are xmake routes, not a claim of current Windows qualification. Windows
native/SDK/base, editor import and runtime gates remain open until checked
against a named candidate. The matching SDK/feed is selected by the graph;
`egp-project` builds an isolated managed consumer rather than this live project.

The default addon prefix is
`.egp-data/build/xmake/<platform>/x86_64/<mode>/install/project/addons`.
The editor and adjacent GodotSharp are in the verified generated bundle identified
by its receipt. No build target installs into this game or imports it automatically.
The owning project coordinator must separately approve physical-copy/hash and
consumer checks before activation. Windows editor-mode import requires a suitable
scheduled runner because headless editor initialization can open sockets.

## Launch

After that activation handoff, open `egp-project/project.godot` manually in the
matching qualified bundle editor and press **F5**. Use the bundle receipt's editor
path; the retired `egp-engine/bin` location is not the xmake product output.
Launching the game is a separate runtime step, not part of addon staging.

The required base profile stages Box2D, Box3D, Friflo ECS, LiteNet and the
compatibility layers, LimboAI, and Opus. Select optional targets explicitly,
for example `xmake build -j2 egp-addon-glaze`, only after that module/platform is
qualified. `egp-addons-all` requires every requested optional target to be
supported; it is not the default or an all-platform acceptance claim. Activate
optional payloads through the same owning-project handoff. See the
[extension tracker](../egp-tools/egp-extension-upstream.md) for integration
details and the [validation guide](../egp-validation/README.md) for testing.
