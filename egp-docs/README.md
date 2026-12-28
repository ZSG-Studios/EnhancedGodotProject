# Enhanced Godot Project documentation

This is the documentation fork for [Enhanced Godot Project (EGP)](https://github.com/ZSG-Studios/EnhancedGodotProject).
Start with the [EGP overview](egp/overview.rst) and [getting-started guide](egp/getting_started.rst)
for the supported setup, workspace modules, and differences from upstream Godot.
EGP supports Windows x64 and Linux x86_64 with Vulkan and Forward+ only,
Godot 4.8 Mono and private .NET SDK 11.0.101/runtime 11.0.1 with net11.0
packages. Dummy rendering is reserved for headless/server
tests. Upstream pages about other renderers, platforms or GDScript describe
upstream Godot; they do not enable those features in EGP.

## EGP 0.1

EGP 0.1 provides:
- Godot 4.8 Mono with CLR 11 / .NET 11
- Vulkan Forward+ (including SDFGI) on Windows x64 and Linux x86_64
- the EGP addons: Box2D and Box3D physics, LimboAI, Opus, LiteNet, Friflo ECS, BoxLN rollback, and the optional Glaze and FastNoise2
- the matching SDK NuGet packages

Install steps are in the [0.1 quick start](https://github.com/ZSG-Studios/EnhancedGodotProject#release-01-quick-start).

Documentation contributions follow the EGP [contributing guide](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/CONTRIBUTING.md) and [AI policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/AI-POLICY.md):
- AI tools may write and propose changes.
- Every AI-assisted commit must be useful and disclosed.
- A human maintainer reviews every line before merge.

This fork tracks godot-docs `master` under EGP's [upstream sync policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/UPSTREAM-SYNC.md). EGP-specific pages live in `egp/`.

## Upstream Godot manual

This fork includes the [upstream Godot Engine documentation](https://github.com/godotengine/godot-docs)
in reStructuredText (reST). Upstream chapters describe Godot Engine and may
include features or platforms outside the EGP build.

They are meant to be parsed with the [Sphinx](https://www.sphinx-doc.org/) documentation builder to build the HTML documentation on [Godot's website](https://docs.godotengine.org).

## Build with xmake on the build server

Use the matching EnhancedGodotProject integration workspace and its isolated
xmake executable. Install the existing `requirements.txt` in an isolated Python
environment; retain its dependency versions. Run from the assigned integration
root on the configured build server: native Windows NTFS workspaces or Linux Fedora WSL2 ext4.
New server builds use all 32 logical CPUs and OS-available RAM without application
caps or memory-based compiler throttling. Preserve active runs and their outputs:

```text
xmake f -o .egp-data/work/docs/build --egp_docs_builder=html --egp_sphinx=<isolated-sphinx-build>
xmake build -j32 egp-docs
```

Set `XMAKE_CONFIGDIR` and `XMAKE_GLOBALDIR` to separate directories under the
workspace `.egp-data/cache/xmake` before configuring. Output defaults to
`.egp-data/build/xmake/<platform>/<arch>/<mode>/docs/<builder>`.
The former source Makefile and Windows make.bat have been replaced by this target.

`egp_docs_builder` accepts Sphinx Make-mode builders, including `help`, `clean`,
`dummy`, `html`, `epub`, `gettext`, `latex` and `latexpdf`. Sphinx-generated LaTeX
compiler/Make inputs remain external tool outputs. PDF builders need their usual
external TeX tools. Link checking accesses remote sites; select it explicitly.
`gettext` retains the `i18n` tag and writes catalogs under generated output;
external localization consumers must select that output rather than `../sphinx/templates`.

| Previous input | xmake option or retained environment input |
| --- | --- |
| `SPHINXBUILD` | `egp_sphinx` executable, or `SPHINXBUILD` command including prefix arguments |
| `SPHINXSOURCEDIR` | `egp_docs_source`, or the environment path relative to this docs checkout |
| `SPHINXBUILDDIR` | `egp_docs_output`, or the environment path; must remain under workspace `.egp-data` |
| `SPHINXOPTS`, `O` | `egp_docs_options` / `SPHINXOPTS`, plus `O`; preserve quoted arguments |
| `FILELIST` | `egp_docs_files` / `FILELIST`; source-relative selected files |
| `SPHINXPAPER` | `egp_docs_paper` / `SPHINXPAPER`, `a4` or `letter` |
| Warnings as errors | `egp_docs_werror=y` |

Doctrees and compiler caches stay under `.egp-data/cache/xmake/docs`.
Explicit warning-file/doctree paths must also stay under `.egp-data`.
See the [migration guide](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/egp-tools/xmake/docs/migration.md) for matching
workspace revisions, platform setup and acceptance limits.

## Offline use

Build the matching EGP manual on the configured build server with `xmake build -j32 egp-docs` and browse
the generated HTML under the selected `.egp-data` output. This keeps the manual
paired with its source revision. Upstream Godot manuals and downloadable
archives describe upstream versions and may include platforms, renderers and
languages that EGP deliberately does not ship; they are reference material, not
an EGP engine or template download.

## Theming

The Godot documentation uses the default `sphinx_rtd_theme` with many
[customizations](_static/) applied on top. It will automatically switch between
the light and dark theme depending on your browser/OS' theming preference.

If you use Firefox and wish to use the dark theme regardless of your OS
configuration, you can install the
[Dark Website Forcer](https://addons.mozilla.org/en-US/firefox/addon/dark-mode-website-switcher/)
add-on.

## Contributing

All contributors are welcome to help on the Godot documentation.

To get started, head to the [Contributing documentation](https://contributing.godotengine.org/en/latest/index.html). There, you will find all the information you need to write and submit changes.

Here are some quick links to the areas you might be interested in:

1. [Contributing to the online manual](https://contributing.godotengine.org/en/latest/development/documentation/manual/index.html)
2. [Contributing to the class reference](https://contributing.godotengine.org/en/latest/development/documentation/class_reference.html)
3. [Content guidelines](https://contributing.godotengine.org/en/latest/development/documentation/content_guidelines.html)
4. [Writing guidelines](https://contributing.godotengine.org/en/latest/development/documentation/docs_writing_guidelines.html)
5. [Building the manual](https://contributing.godotengine.org/en/latest/development/documentation/manual/building_the_manual.html)
6. [Translating the documentation](https://contributing.godotengine.org/en/latest/development/translations.html)

## License

With the exception of the `classes/` folder, all the content of this repository is licensed under the Creative Commons Attribution 3.0 Unported license ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)) and is to be attributed to "Juan Linietsky, Ariel Manzur and the Godot community".
See [LICENSE.txt](/LICENSE.txt) for details.

The files in the `classes/` folder are derived from [Godot's main source repository](https://github.com/godotengine/godot) and are distributed under the MIT license, with the same authors as above.
