# Contributing to EnhancedGodotProject

Thank you for helping. This guide covers all EGP repositories:
- [EnhancedGodotProject](https://github.com/ZSG-Studios/EnhancedGodotProject) (integration root)
- [EGP-Engine](https://github.com/ZSG-Studios/EGP-Engine)
- [EGP-GDE](https://github.com/ZSG-Studios/EGP-GDE)
- [EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP)
- [EGP-Docs](https://github.com/ZSG-Studios/EGP-Docs)
- [EGP-Website](https://github.com/ZSG-Studios/EGP-Website)

Please be respectful in issues, reviews and pull requests.

## Before you start

- Read the [README](README.md) for the supported scope: Windows x64 and Linux x86_64, Vulkan with Forward+, .NET 11 C# and native C++.
  - Changes that restore removed features (GDScript, OpenGL/Compatibility, Direct3D 12, Metal, mobile, web, built-in multiplayer) need a separately discussed proposal first.
- Open an issue for larger features so the approach can be agreed before you write code.
- If a bug also exists in upstream Godot, consider fixing it upstream too. EGP syncs with Godot continuously (see [UPSTREAM-SYNC.md](UPSTREAM-SYNC.md)).

## Pull requests

1. **Put the change in the right repository:**
   - Engine or editor code goes to EGP-Engine.
   - Addons go to EGP-GDE.
   - C++ bindings go to EGP-CPP.
   - Documentation goes to EGP-Docs.
   - Website changes go to EGP-Website. The site is not deployed from pull requests.
   - Build tooling, validation, demos and module pins go to this repository.
2. **Keep pull requests focused.** One fix or feature per pull request; no unrelated reformatting.
3. **Keep upstream files close to upstream.** Minimal edits to files EGP shares with Godot keep the 24-hour sync clean.
4. **Test what you change** with the nearest build and check (see the README's build and validation sections), and say in the pull request what you ran.
5. **Keep licenses and attribution intact.** Only contribute code you have the right to contribute. Third-party code keeps its license and notices.
6. **Keep private material out.** Do not commit credentials, private host names or paths, generated build output, caches or logs.
7. **Disclose AI assistance** and follow the [AI policy](AI-POLICY.md):
   - AI tools may write code and open pull requests.
   - Every AI-assisted commit must be useful.
   - A human maintainer reviews it line by line before merge.
   - The contributor stays responsible for the change.

## Review and merge

- Every pull request, AI-assisted or not, is reviewed by a human maintainer before merge.
- In a multi-repository change, the child repository change (engine, addons, bindings, docs) is merged first. Then this repository's pins in [MODULES.md](MODULES.md) are advanced.
- Upstream syncs follow [UPSTREAM-SYNC.md](UPSTREAM-SYNC.md).

## Reporting bugs

Open an issue in the repository that owns the problem. Include:
- the EGP version
- your platform (Windows x64 or Linux x86_64) and GPU/driver
- steps to reproduce, and a minimal project if possible
