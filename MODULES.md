# Workspace modules

This registry separates the exact current reviewed source commits from historical published pins and staging observations. Root and nested Git trees bind the actual child commits below. GitHub Actions are intentionally disabled; hosted CI is not a publication gate. Local artifact hashes are not Git commit IDs.

## Recovered published integration pins

The published integration commit `8d4aaa8f613e95f4ead8af1301babc3155b9b401` records the root gitlinks below. The EGP-CPP entry is the nested gitlink recorded by its GDE commit. These are historical published identities, not acceptance refs for the migrated root xmake graph.

| Workspace path | Repository | Recorded pin |
| --- | --- | --- |
| `egp-engine` | [EGP-Engine](https://github.com/ZSG-Studios/EGP-Engine) | `64659649c6cb6c48d828199752a258cb8991b74a` |
| `egp-gde` | [EGP-GDE](https://github.com/ZSG-Studios/EGP-GDE) | `6fdcdb93247e0bd87aeb18ede6ccd1a78268b4c3` |
| `egp-gde/godot-cpp` | [EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP) | `327ba4aadfd28837d46d7524e8e69283b9af0c62` |
| `egp-docs` | [EGP-Docs](https://github.com/ZSG-Studios/EGP-Docs) | `16d004ad901c4a7cfdd9ab7d3418f72874997638` |
| `egp-website` | [EGP-Website](https://github.com/ZSG-Studios/EGP-Website) | `f3355ede33b4d92000c6c8d812125775f9fae475` |

Fork baseline `cab6a34bc964c8a02826ebb274bcae42e46f0513` differs from the historical integration engine pin. The preserved upstream content base `277de86547d2db2477cf1c3bc4135c801bb064d0` is a verified ancestor of that fork baseline. Vulkan-branch engine commit `178f99c8b1a638305b145b7e0e49c0c9ea7f4025` has published EGP engine `8b7ca1e99b3d8c44ef2bed8c79d89f2622452fe7` as its sole parent, preserving the genuine lineage without a synthetic merge or history rewrite. These identities remain distinct; isolated source recovery does not reconstruct missing original workspace metadata or establish the original root/GDE parent.

Ongoing EGP fork development targets `main`. The historical website pin was recorded on `master`; the selected reviewed website source commit is on `main`, and is now the default; the obsolete project `master` head was removed after verifying it has no unique commits. No website deployment is implied. Exact reviewed commits, rather than moving branch names, identify build inputs.

## Source and build ownership

The first-party graphical consumer uses Forward+ and the common Vulkan driver
on Linux and Windows, the only supported platforms. macOS support is removed. Mobile,
NRI, native D3D12, native Metal and OpenGL are excluded; dummy remains for
headless operation. Matching source/SDK/addon and runtime gates still apply.

| Path | Responsibility |
| --- | --- |
| `xmake.lua` | Shared first-party build entrypoint |
| `egp-engine` | Native editor, Mono templates and matching .NET SDK |
| `egp-gde` | Addons, EGP-CPP, bindings and exact nested vendor links |
| `egp-tools` | Orchestration, pinned dependency adapters, validation and packaging |
| `egp-project` / `egp-validation` | Integration consumer and isolated validation fixtures |
| `egp-docs` / `egp-website` | Documentation and website source; no deployment |

First-party builds use explicit xmake targets described in [README.md](README.md). Vendor build files remain behind pinned adapters; CMake/Ninja are vendor backends. First-party SCons/CMake/Make/Rake orchestration is retired. Product `.csproj`, `.props`, `.targets` and pinned package manifests remain required .NET metadata. The matching editor generates its API outside EGP-CPP source. Build/cache/API/glue/log/scratch state belongs under `.egp-data`; no default target installs into a live game.

## Pins and public boundaries

[DEPENDENCIES.md](DEPENDENCIES.md) preserves upstream credit, historical staging bases and exact tested package/source relationships. Retain LiteNetLib2.1.5/published `aa6d03e548b8d23308905431be6f2273a5c0f363`; preserve the newer local reference checkout without treating it as the accepted package source. Genuine vendor pins and notices must remain intact. GPUI and its modified distribution require separate redistribution review; local availability is not public inclusion approval.

The BoxLN simulation fixture belongs to the [validation overlay](egp-validation/project-overlay/tests/boxln_support). Use a fresh isolated addon destination to avoid stale installed fixtures. Required root/GDE `.gitmodules`, licenses, reviewed public bootstrap/dependency inputs and attribution must be present in the approved source tree. Bootstrap depends on genuine committed gitlinks.

## Current reviewed source registry

These exact reviewed child commits identify the selected source publication. The
historical table above remains unchanged and is not the current build selection.

| Workspace path | Selected commit |
| --- | --- |
| `egp-engine` | `7f2819a857a98c48c138fbd2b9776d0f3fe62bd9` |
| `egp-gde` | `7b16e31a61b827a3d30baf323845de6d209103ee` |
| `egp-gde/godot-cpp` | `804011f0cf7beba990f6c3a791b604a0ca0c840d` |
| `egp-docs` | `e7f48dcb85259079c9ea3d5ae33588868f967f1c` |
| `egp-website` | `08884a14be98a5e01aae093901e64367129af6d8` |

The current engine and CPP selections contain genuine official upstream history through
`83b4640d39f92f31af215bef3cf850d5cbf4a364` and
`8f5fd84de8d5f533c5f72bb438e9e5cb8b029137`, respectively, while preserving
EGP feature removals and xmake orchestration. This advances the current source
selection; historical migration identities above remain unchanged.

Use these same commit IDs in root/nested gitlinks. The integration revision is
its actual Git commit, obtainable from `git rev-parse HEAD`; it is not embedded as
a self-referential pin in its own tree. Local artifact receipts establish their
qualified source/configuration/toolchain and behavior separately from these Git
identities. GitHub Actions remain intentionally disabled; no workflow dispatch,
hosted qualification, website deployment or live project activation is implied.

This publication includes completed native/addon lifetime and Vulkan boundary fixes,
managed orchestration and validation tooling, and the documented CLR 11 server
workflow. Matching final binaries, SDK/addon products, exports and physical GPU
results require their own exact-cohort receipts; publishing these source pins
does not clear those artifact gates. Optional GPUI distribution payloads remain
subject to separate redistribution review and are not included.

The follow-on source selection adds sequential Array repeat-disposal repair,
CLI event flushing, the dummy editor accent correction and native-bound SDK
provenance/Windows CLI publishing. The maintained Array regression is included
with its Linux runner contract. Its runtime controls and the Windows CLI controls
passed within their stated scopes; the dummy accent change has extracted native
controls, rather than a new full editor build. These source checks do not
establish a new complete editor/export/platform artifact qualification.

The GPUI adapter uses host-aware generated-path containment: Windows path-case
normalization does not admit parent, sibling or drive escapes. The real full-root
Windows configure and public managed-consumer target passed with nine containment
controls. Optional native/vendor products were not built; Linux execution and
physical/editor/export gates remain separate.

The final release-candidate selection adds the managed-string U+FEFF/U+FFFE
interop fix, the SDFGI jump-flood workgroup fallback for devices below 8x8x8
compute workgroups, the freedesktop portal accent-color guard, the Box2D
attached-shape user-data rebind, prebuilt binding inputs, the .NET 11 retarget of
addon/root fixtures and tooling, and the validation-matrix defect fixes. These
sources match the validated final candidate; artifact qualification remains
recorded by exact-cohort receipts.
