Getting started with EGP
========================

Use the matching workspace Godot 4.8 Mono editor/C# SDK, private .NET SDK
11.0.101 or a later 11.0.1xx release (runtime 11.0.1 or a later 11.0 patch) and net11.0 packages with pinned xmake. Windows builds require the x64 Visual Studio tools/Windows SDK and
Python/zstandard. CMake/Ninja are vendor-only backend tools. Windows x64 and
Linux x86_64 use Vulkan and Forward+ only. Use an editor, SDK packages and addon
package from the same build or release.

Fetch the workspace sources
---------------------------

Clone the `workspace repository <https://github.com/ZSG-Studios/EnhancedGodotProject>`__
and run the bootstrap from its root.

.. code-block:: powershell

   .\egp-tools\bootstrap-public.ps1 -Plan
   .\egp-tools\bootstrap-public.ps1 -AvailableOnly

``-Plan`` prints the selected repositories and revisions. ``-AvailableOnly``
fetches the configured pins that are ready. Add ``-IncludeReference`` to fetch
the documentation and website source checkouts.

Check the `module registry <https://github.com/ZSG-Studios/EnhancedGodotProject/blob/HEAD/MODULES.md>`__
for the current EGP build pins before building. A fresh checkout needs the
matching EGP engine and native module sources. Follow the
`project build guide <https://github.com/ZSG-Studios/EnhancedGodotProject/blob/HEAD/egp-project/README.md>`__
for matching source and tool requirements. Build ``egp-editor`` for a matching
generated editor/GodotSharp bundle; use its verified receipt for actual paths,
not the retired ``egp-engine/bin`` output convention.

Install and launch Signal Recovery
----------------------------------

From the workspace root on Windows, point xmake at configuration and cache
folders under ``.egp-data`` and build the editor, the addons and the project.
Set ``-j`` to the number of logical CPUs you want to use:

.. code-block:: powershell

   $env:XMAKE_CONFIGDIR = "$PWD/.egp-data/config/windows-debug"
   $env:XMAKE_GLOBALDIR = "$PWD/.egp-data/cache/xmake/global"
   xmake f -p windows -a x64 -m debug -o "$PWD/.egp-data/work/windows-debug/build" --egp_graphics=vulkan --egp_generated_root="$PWD/.egp-data/work/windows-debug/.egp-data"
   xmake build -j<n> egp-editor
   xmake build -j<n> egp-base
   xmake build -j<n> egp-project

These commands do not install into your game project. The addons are installed
to a prefix under the generated root given to ``xmake f``, and ``egp-project``
prepares a separate consumer project there. ``egp-base`` builds Box2D, Box3D,
Friflo ECS, LimboAI, LiteNet and Opus; build ``egp-addons-all`` for Glaze and
FastNoise2 as well. On Linux, configure with ``-p linux -a x86_64``; the
`workspace README <https://github.com/ZSG-Studios/EnhancedGodotProject/blob/HEAD/README.md>`__
has the full Linux commands.

Open the game project in the editor you built and press **F5** to launch
Signal Recovery. In 0.1 a human client can join the demo's authority only from
the same host. See the
`validation guide <https://github.com/ZSG-Studios/EnhancedGodotProject/blob/HEAD/egp-validation/README.md>`__
for fixtures and headless checks in a separately staged project.

See :doc:`overview` for the workspace layout and the differences from upstream
Godot.
