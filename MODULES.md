# Workspace modules

The root repository contains the game, first-party integration source, and the [bootstrap pin configuration](tools/public-dependencies.json). The bootstrap fetches exact commit IDs into separate checkouts. The registry includes upstream-tracking forks and EGP branches kept for comparison. Only commits selected in the bootstrap configuration are installed. Active EGP development uses `master`. Existing library comparison branches are retained as historical references.

| Workspace path | Repository and branch | Branch | Commit | Bootstrap |
| --- | --- | --- | --- | --- |
| `egodot` | [Godot engine fork](https://github.com/ZSG-Studios/EGP-Engine/tree/master) | `master` | `40be60ed71f431c4907e4e3f82607fd2d62f4387` | Upstream only. EGP build pin pending. |
| `godot-cpp` | [EnhancedGodotProject-godot-cpp](https://github.com/ZSG-Studios/EnhancedGodotProject-godot-cpp/tree/egp) | `egp` | `9bd2128c24fd484ce339b6250e0aef2fa3687cd0` | Comparison branch. Build pin pending. |
| `godot-gdext/gde-box2d` | [EnhancedGodotProject-box-wrappers](https://github.com/ZSG-Studios/EnhancedGodotProject-box-wrappers/tree/egp-box2d) | `egp-box2d` | `ec54bb250702d09da01f0d3b316df778caeb574a` | Comparison branch. Build pin pending. |
| `godot-gdext/gde-box3d` | [EnhancedGodotProject-box-wrappers](https://github.com/ZSG-Studios/EnhancedGodotProject-box-wrappers/tree/egp-box3d) | `egp-box3d` | `7e1cd9a657c8a22ee3c4dbd53e58bbff0c13e51b` | Comparison branch. Build pin pending. |
| `godot-gdext/gde-box3d/box3d` | [EnhancedGodotProject-box3d](https://github.com/ZSG-Studios/EnhancedGodotProject-box3d/tree/egp) | `egp` | `58309c96762b9206eca027f98a4e64b2fe452fca` | Comparison branch. Build pin pending. |
| `godot-gdext/gde-limboai` | [EnhancedGodotProject-limboai](https://github.com/ZSG-Studios/EnhancedGodotProject-limboai/tree/egp) | `egp` | `96f4df4c4412a928f216a08ba04eb14198220daf` | Comparison branch. Build pin pending. |
| `godot-docs` | [EGP-Docs](https://github.com/ZSG-Studios/EGP-Docs/tree/master) | `master` | `1fe4f8030e9598e0c225f0e7a6c54b4b0ee96d67` | Reference checkout |
| `godot-website` | [EGP-Website](https://github.com/ZSG-Studios/EGP-Website/tree/master) | `master` | `bc544023fd937c5e0e96326df56935a88e7259bd` | Reference checkout |

The physics wrappers share one GitHub fork because both descend from [Godot Box2D](https://github.com/erincatto/godot-box2d). The website and documentation are reference checkouts available with `-IncludeReference`. They are independent of the game build.

Clean source dependencies track their original upstreams using exact commits. These include native Box2D, Friflo.Engine.ECS, LiteNetLib, LiteEntitySystem, Opus, Glaze, FastNoise2, and the GPUI source reference. Native Box2D is fetched after its EGP wrapper layout is enabled. FastNoise2 pins FastSIMD through CMake. The modified GPUI distribution remains pending. The [dependency inventory](DEPENDENCIES.md) records the original overlay bases.
