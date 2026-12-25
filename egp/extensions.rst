Extensions
==========

EGP ships eight native extensions and two bridges between them. They are built
from the `EGP-GDE repository <https://github.com/ZSG-Studios/EGP-GDE>`__ and
released as addon packages for Windows x64 and Linux x86_64. The engine has no
GDScript, so every extension is used from C#.

What is included
----------------

.. list-table::
   :header-rows: 1
   :widths: 14 30 24 14 18

   * - Extension
     - What it is
     - Bundled library, pinned revision
     - License
     - Folder in the package
   * - Box2D
     - 2D physics server (``Box2D`` in the project settings) and a C# layer
       over the Box2D API
     - Box2D ``a394b5b6``
     - MIT
     - ``addons/gde_box2d``
   * - Box3D
     - 3D physics server (``Box3D`` in the project settings) and a C# layer
       over the Box3D API
     - Box3D ``c49bcc63``
     - MIT
     - ``addons/gde_box3d``
   * - FastNoise2
     - Noise generation (``FastNoise2Generator``)
     - FastNoise2 ``c35d6041`` with FastSIMD ``f7e9ce6f``
     - MIT
     - ``addons/gde_fastnoise2``
   * - Friflo ECS
     - Entity component system hosted in the engine (``FrifloEcsHost``,
       ``FrifloEcsWorld``)
     - Friflo.Engine.ECS ``3929d8ea``; Friflo.Json.Burst, Friflo.Json.Fliox
       and Friflo.Json.Fliox.Annotation 1.0.4
     - MIT; the three Friflo.Json assemblies are LGPL-3.0-only
     - ``addons/gde_friflo_ecs``
   * - Glaze
     - JSON and BEVE reading and writing (``GlazeJSON``, ``GlazeBEVE``)
     - Glaze ``bc55f19d``
     - MIT
     - ``addons/gde_glaze``
   * - LimboAI
     - Behavior trees and state machines (``BTPlayer``, ``LimboHSM``)
     - LimboAI ``267f061c``
     - MIT
     - ``addons/gde_limboai`` and ``addons/limboai/icons``
   * - LiteNet
     - UDP networking and entity replication (``LiteNetTransport``,
       ``LiteNetTransportBridge``)
     - LiteNetLib 2.1.5 ``aa6d03e5``; LiteEntitySystem 1.3.0 ``81d047aa``
       (with its RefMagic assembly and analyzer); K4os.Compression.LZ4 1.3.8
     - MIT; LiteEntitySystem is Apache-2.0
     - ``addons/gde_litenet``
   * - Opus
     - Audio encoding and decoding (``OpusCodec``, ``OpusEncoderStream``,
       ``OpusDecoderStream``)
     - Opus ``20d68ddd``
     - BSD 3-Clause
     - ``addons/gde_opus``
   * - BoxLN bridge
     - Physics prediction, rollback and correction over LiteNet
       (``BoxLNSession``, ``BoxLNPhysicsDriver``). C# source; needs Box2D or
       Box3D, and LiteNet
     - none of its own
     - EGP's license
     - ``addons/gde_boxln-compat``
   * - Friflo-LiteNet bridge
     - Replication of an ECS store over LiteNet (``FrifloNetSession``). One
       managed assembly, ``FrifloLiteNet.dll``; needs Friflo ECS and LiteNet
     - none of its own
     - EGP's license
     - ``addons/gde_friflo_ln_compat``

Every native library also contains EGP-CPP (godot-cpp ``2600a49a``, MIT). The
package holds the license text of each library under the ``licenses`` folder of
its addon (for Friflo ECS, beside the assemblies in
``addons/gde_friflo_ecs/managed``), the GNU license texts under ``LICENSES``,
and ``THIRD-PARTY-NOTICES.md``. ``addons/gde_shared`` holds the C# base wrapper the
other C# sources use.

The extensions have no pages in the class reference of this manual. Each addon
folder in EGP-GDE has a README that documents it.

Installing the addon packages
-----------------------------

#. **Take the package for your platform.** There is one, and it holds the debug
   and the release build. The editor and both exports pick the right one.
#. **Extract it into the project root**, the folder that holds
   ``project.godot``, so that the package's ``addons`` folder becomes
   ``<project>/addons``.
#. **C# references.** Friflo ECS and LiteNet come as assemblies, and the EGP C#
   SDK references them by itself when their folders are in ``addons``. Only a
   project that uses the Friflo-LiteNet bridge adds a line to its ``.csproj``:

   .. code-block:: xml

      <ItemGroup>
        <Reference Include="FrifloLiteNet" HintPath="addons/gde_friflo_ln_compat/managed/FrifloLiteNet.dll" />
      </ItemGroup>

   ``Debug`` and ``ExportDebug`` builds get the debug builds of these
   assemblies, ``ExportRelease`` builds the release ones. The other extensions
   and the BoxLN bridge come as C# source under ``addons/gde_*/csharp`` and
   compile with the project.
#. **Import once.** Open the project in the EGP editor and wait for the import
   to finish, or run the editor with ``--headless --import``. The native
   libraries load only after this first import. Then build the C# solution and
   restart the editor.
#. **Choose the physics servers** if you want them: set the 2D physics engine to
   ``Box2D`` and the 3D physics engine to ``Box3D`` in the project settings
   (``physics/2d/physics_engine`` and ``physics/3d/physics_engine``), then
   restart the editor.

   .. VERIFY-R8: the menu path shown in the editor for these two settings.

#. **Check that each extension loaded.** In the editor's help search, look for
   one class of each: ``Box2DPhysicsServer2D``, ``Box3DPhysicsServer3D``,
   ``FastNoise2Generator``, ``FrifloEcsHost``, ``GlazeJSON``, ``LimboHSM``,
   ``LiteNetTransportBridge``, ``OpusCodec``. A class that is not found means
   that extension did not load.

If it does not work, the first sign is usually one of these:

* An error in the editor's output that names a ``.gdextension`` file. Either
  the import has not run yet, or the package is for the other platform.

  .. VERIFY-R8: still to confirm: the text on Windows, and the text when the
     import has not run.

* C# build errors saying a type or namespace does not exist (for example
  ``Friflo``, ``LiteNetLib``, ``Gde``). The addon folders are not in
  ``addons``, or the build ran before the package was extracted.
* The build error "Missing installed Friflo ECS dependency": the
  ``addons/gde_friflo_ecs/managed`` folder is incomplete.
* A warning about the dummy physics server while the game runs: the Box2D or
  Box3D library did not load, or the editor was not restarted after the physics
  engine was chosen. During ``--import`` this warning is normal.

Collision layers and masks
--------------------------

**Box3D** follows Godot Physics and Jolt:

* Two bodies collide when either body's mask contains the other's layer.
* ``move_and_collide``, ``move_and_slide`` and ``body_test_motion`` are stopped
  by another body when the moving body's mask contains that body's layer.
* An ``Area3D`` detects a body when the area's mask contains the body's layer,
  and another area when its mask contains that area's layer and that area is
  monitorable.

**Box2D is stricter in 0.1.** Two bodies collide, a motion test is stopped, and
an ``Area2D`` detects a body only when each object's mask contains the other's
layer. A body or character falls through a floor whose own mask is empty, and
an ``Area2D`` with no layer set detects nothing. Give both objects masks that
contain each other's layer. Objects on the default layer and mask behave as in
Godot Physics. Box2D will be aligned with Godot after 0.1.

In both, space-state queries use the collision mask you pass. The raw
``Box2DNative`` and ``Box3DNative`` APIs do not go through the physics server;
shapes and queries made there use the category and mask bits you set.

The Signal Recovery demo
------------------------

The game project's main scene is the Signal Recovery demo
(``res://demos/egp_demo/egp_demo.tscn``). It uses Box2D, Box3D, FastNoise2,
Friflo ECS, Glaze, LimboAI, LiteNet and Opus together. It runs solo, as a
dedicated authority (``--demo-dedicated``), or as a client of one
(``--demo-join``).

In 0.1 a human client can join the authority only from the same host.

What must match
---------------

* **Editor and addon package.** Use the addon package of the same release as
  the editor, for the same platform. The extensions declare
  ``compatibility_minimum = "4.8"`` and are built against the API of the
  matching EGP editor.
* **Debug and release.** A package holds both builds of each native library.
  A game made with the release export ships only the release libraries.
* **.NET.** The managed assemblies (Friflo ECS, LiteNet, the Friflo-LiteNet
  bridge) and all C# sources target ``net11.0``. Build with .NET SDK 11.0.101
  or a later 11.0.1xx release;
  the runtime is 11.0.1 or a later 11.0 patch.
* **SDK packages.** Build the project against the Godot SDK NuGet packages of
  the same release and platform as the editor.
