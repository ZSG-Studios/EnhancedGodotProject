# Upstream sync policy

EGP is a fork of [Godot](https://github.com/godotengine/godot), and we intend to stay close to it.

## Commitments

| What | Commitment |
| --- | --- |
| Commit sync | EGP-Engine tracks Godot `master`. Upstream commits are synced into EGP within **24 hours**. |
| Releases | EGP releases follow Godot releases on a similar schedule, typically **1–2 weeks behind** the matching Godot release. |
| Companion forks | EGP-CPP tracks [godot-cpp](https://github.com/godotengine/godot-cpp) `master` and EGP-Docs tracks [godot-docs](https://github.com/godotengine/godot-docs) `master` on the same basis. |

The release delay allows each upstream release to be merged, built for Windows x64 and Linux x86_64, and checked against EGP's validation suites before an EGP release ships.

## How a sync works

Syncs are reviewed merges, never blind overwrites. The steps follow the [engine sync procedure](egp-tools/egp-upstream-sync.md):

1. Fetch upstream `master` and compare it with the last merged upstream commit.
2. Merge it with genuine upstream history. Upstream authorship stays intact.
3. Keep EGP's deliberate scope:
   - Vulkan and Forward+ on Windows x64 and Linux x86_64.
   - .NET 11 C# and native C++.
   - No GDScript, OpenGL/Compatibility, Direct3D 12, Metal, mobile, web or built-in multiplayer.
   Upstream changes that only touch removed features are skipped. Changes to shared files are reviewed individually.
4. Rebuild the affected components and run the nearest relevant checks before the sync is published.
5. Publish the engine first, then advance the integration repository's pins ([MODULES.md](MODULES.md)).

A merge that conflicts with EGP changes, or fails its checks, stays open until it is resolved. It is never forced through. The 24-hour target covers getting upstream commits reviewed and merged; a commit that needs a real fix is reported instead of silently skipped.

## Automation

The commit sync for EGP-Engine is prepared by a scheduled workflow in that repository. The details are in the [workflow notes](https://github.com/ZSG-Studios/EGP-Engine/blob/main/.github/upstream_sync/README.md).

- It runs only after a maintainer enables GitHub Actions for EGP-Engine; Actions are disabled for this source publication. Enabling Actions also lets that repository's other workflows run, including the build workflow that starts on every push and pull request.
- Once a day it fetches Godot `master` and merges it into a sync branch.
- A clean merge becomes a pull request into `main`. A maintainer reviews it and merges it. The workflow never pushes to `main` and never merges on its own.
- A merge that conflicts opens an issue listing the conflicting files, and a maintainer resolves it by hand.
- Upstream changes to files EGP removed are skipped automatically and listed in the pull request for the reviewer.

The 24-hour target therefore depends on review: the workflow opens the pull request within a day of an upstream commit, and the sync lands when a maintainer has reviewed it. EGP-CPP and EGP-Docs are synced by hand for now.

## Releases

- When Godot publishes a release (for example 4.8-stable), EGP merges it, builds both platforms and runs the validation suites.
- EGP then tags its own release, typically one to two weeks later.
- EGP releases have their own version numbers (`v0.1.0`, …). Release notes name the Godot version each release is based on.

## Status

As of EGP 0.1.0 (December 2026):
- EGP-Engine contains Godot `master` through `b05456ca`.
- EGP-CPP contains godot-cpp `master` through `8f5fd84d`.
- EGP-Docs contains godot-docs `master` through `acb0b193`.

Each was the upstream head when 0.1.0 was prepared.

The December 24, 2026 sync was uncompiled and unreleased at preparation time. Its addon list predates the move to engine-provided Jolt Physics and the JoltLN bridge.
- EGP-Engine contains Godot `master` through `1d0a6fe9`.
- EGP-CPP contains godot-cpp `master` through `7d69bf21`.
- EGP-Docs contains godot-docs `master` through `a272665d`.
- The sync updated Box2D, Box3D, Opus, Glaze and LimboAI. The commits are in the [sync record](egp-tools/egp-upstream-sync.md).
