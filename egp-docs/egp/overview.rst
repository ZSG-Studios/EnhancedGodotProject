Enhanced Godot Project
======================

Enhanced Godot Project (EGP) is a Godot 4.8 Mono fork and a C# game workspace.
The supported platforms are Windows x64 and Linux x86_64, using Vulkan only.
The workspace uses private .NET SDK 11.0.101 or a later 11.0.1xx release
(runtime 11.0.1 or a later 11.0 patch) with net11.0
packages and the Forward+ renderer. The dummy renderer is
reserved for headless/server tests; no Direct3D, Metal or OpenGL product is supported. Friflo ECS owns gameplay
simulation state. Box2D and Box3D provide physics, with BoxLN coordinating
prediction, rollback, and correction over LiteNet. LimboAI provides behavior
trees and state machines, and Opus encodes and decodes audio. Glaze reads and
writes JSON and BEVE, and FastNoise2 generates noise.

.. toctree::
   :maxdepth: 1

   getting_started
   extensions

Workspace layout
----------------

The `workspace repository <https://github.com/ZSG-Studios/EnhancedGodotProject>`__
contains the game project, integration source, and build tools.
The `module registry <https://github.com/ZSG-Studios/EnhancedGodotProject/blob/HEAD/MODULES.md>`__
shows which repositories and exact revisions the workspace uses. The
`bootstrap configuration <https://github.com/ZSG-Studios/EnhancedGodotProject/blob/HEAD/egp-tools/public-dependencies.json>`__
controls which pins a clean checkout can install.

* ``egp-engine/`` and ``egp-gde/godot-cpp/`` contain the engine and native
  binding sources.
* ``egp-project/`` contains the C# Signal Recovery game.
* ``egp-validation/project-overlay/`` contains fixtures staged onto an isolated
  game copy for validation.
* ``egp-gde/gde-*/`` contains the Godot build and integration layers, including
  extension manifests, C# wrappers, and compatibility APIs. A project loads
  addons from its ``addons/`` folder: extract an addon package there, or install
  a local build there. In the repository, ``egp-project/addons/`` holds only the
  C# sources.
* ``.egp-data/`` holds generated builds, test workspaces, logs, and caches.

Build Windows targets on Windows with the x64 toolchain and Linux targets on
Linux; do not cross-build one from the other. A build that compiles is not a
tested build: headless checks, GPU checks and packaged runs each prove a
different thing.

Vendor source and integration
-----------------------------

EGP tracks upstream libraries directly at exact revisions where their public
APIs cover the integration. LimboAI's upstream Godot extension loads without
source patches. The EGP layer prepares its manifest, icons, and C# bindings.
The Opus wrapper and the LiteNet Godot transport bridge live in their respective
EGP addons.

0.1.0 is built from these upstream source revisions. :doc:`extensions` lists
them with their licenses.

* LimboAI: `267f061 <https://github.com/limbonaut/limboai/commit/267f061c97f3a3f49115fbac24847cf0323ffef1>`__
* Opus: `20d68ddd <https://github.com/xiph/opus/commit/20d68ddd27e124a046f77b27c9cc7b97e9605044>`__
* Native Box2D: `a394b5b <https://github.com/erincatto/box2d/commit/a394b5b698e40bdd3e14f005018deb44d7630f6c>`__
* Native Box3D: `c49bcc63 <https://github.com/erincatto/box3d/commit/c49bcc63b0a4adabab43042cdcafd6cf9d5cedf3>`__
* FastNoise2: `c35d6041 <https://github.com/Auburn/FastNoise2/commit/c35d6041ce7efc05bc84e26d762f6a38d2dcc71e>`__
* Glaze: `bc55f19d <https://github.com/stephenberry/glaze/commit/bc55f19d8d55a62b7d491eb3cb79e8de63970f5f>`__
* LiteNetLib: `aa6d03e5 <https://github.com/RevenantX/LiteNetLib/commit/aa6d03e548b8d23308905431be6f2273a5c0f363>`__
* LiteEntitySystem: `81d047aa <https://github.com/RevenantX/LiteEntitySystem/commit/81d047aaa7c379983564cec9d07d435b54fb282b>`__
* EGP-CPP (godot-cpp): `2600a49a <https://github.com/ZSG-Studios/EGP-CPP/commit/2600a49a911c4a7447deed817a3d36071f199f1b>`__
* Friflo ECS: `3929d8e <https://github.com/friflo/Friflo.Engine.ECS/commit/3929d8ea29c1f80baa48fc21866969a198f321c9>`__

LiteNet's managed addon resolves LiteNetLib 2.1.5 and LiteEntitySystem 1.3.0.
Two bridges join them: BoxLN for physics prediction and rollback over LiteNet,
and Friflo-LiteNet for ECS replication. See :doc:`extensions`. The
physics integration uses Box2D's public snapshot API and refreshes the
Godot-facing body state on restore. Box3D is used unmodified. The Box3D addon
adds its own in-process rollback snapshot code
(``gde-box3d/src/spaces/box3d_live_snapshot.c``).

Scope of the upstream manual
----------------------------

The rest of this manual is upstream Godot documentation. Use it for retained
Godot APIs such as the scene tree, resources, C#, and Forward+ rendering.
Use this EGP section for differences in the fork. The current EGP build
omits GDScript, OpenGL, Android, iOS, web exports, and Godot's built-in
networking modules. Networking in the EGP workspace uses the installed
LiteNet bridge.

See the `official Godot manual <https://docs.godotengine.org/>`__ for upstream
versions and platform support.
