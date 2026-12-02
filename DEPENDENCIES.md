# Dependency starting revisions

These are local checkout bases observed during staging. All listed starting revisions resolve on the named public GitHub repositories. The [workspace module registry](MODULES.md) and [bootstrap configuration](tools/public-dependencies.json) contain the current exact build pins and any remaining gaps. Entries marked Local changes describe the state at the starting revision. Both physics wrappers started from the Godot Box2D wrapper.

| Workspace path | Base revision | Upstream | Snapshot status |
| --- | --- | --- | --- |
| egodot | 277de86547d2db2477cf1c3bc4135c801bb064d0 | https://github.com/godotengine/godot | Local changes |
| godot-cpp | 327ba4aadfd28837d46d7524e8e69283b9af0c62 | https://github.com/godotengine/godot-cpp | Local changes |
| godot-gdext/gde-box2d | c5f55cb7dbc7362cb1941526a7d82b596cbb9b67 | https://github.com/erincatto/godot-box2d | Local changes |
| godot-gdext/gde-box2d/box2d | a394b5b698e40bdd3e14f005018deb44d7630f6c | https://github.com/erincatto/box2d | Clean locally |
| godot-gdext/gde-box3d | c5f55cb7dbc7362cb1941526a7d82b596cbb9b67 | https://github.com/erincatto/godot-box2d | Local changes |
| godot-gdext/gde-box3d/box3d | c49bcc63b0a4adabab43042cdcafd6cf9d5cedf3 | https://github.com/erincatto/box3d | Local changes |
| godot-gdext/gde-limboai | 267f061c97f3a3f49115fbac24847cf0323ffef1 | https://github.com/limbonaut/limboai | Local changes |
| godot-gdext/gde-friflo-ecs/Friflo.Engine.ECS | 3929d8ea29c1f80baa48fc21866969a198f321c9 | https://github.com/friflo/Friflo.Engine.ECS | Clean locally |
| godot-gdext/gde-litenet/LiteNetLib | f5a2ed752597b45e16e4afc575a98d331dfbbe2f | https://github.com/RevenantX/LiteNetLib | Clean locally |
| godot-gdext/gde-litenet/LiteEntitySystem | 81d047aaa7c379983564cec9d07d435b54fb282b | https://github.com/RevenantX/LiteEntitySystem | Clean locally |
| godot-gdext/gde-opus/opus | 20d68ddd27e124a046f77b27c9cc7b97e9605044 | https://github.com/xiph/opus | Clean locally |
| godot-gdext/gde-glaze/glaze | bc55f19d8d55a62b7d491eb3cb79e8de63970f5f | https://github.com/stephenberry/glaze | Clean locally |
| godot-gdext/gde-fastnoise2/FastNoise2 | c35d6041ce7efc05bc84e26d762f6a38d2dcc71e | https://github.com/Auburn/FastNoise2 | Clean locally |
| godot-gdext/gde-gpui/gpui-kit-cpp | ec33059bac28d51b166edc9c76ed8009492b7a4b | https://github.com/kjk/gpui-kit-cpp | Clean locally |
| godot-gdext/gde-gpui/gpui-kit-cpp-dist | f8fbf11d2a36cc0e9e7d2556438108d114663500 | https://github.com/kjk/gpui-kit-cpp-dist | Local changes |
| tools/synty-godot-converter | 377185e34f4b7267425dc92cc9e7c8255eb3f13e | https://github.com/DeniedWorks/synty-godot-converter | Local changes |

FastNoise2 uses the transitive [FastSIMD dependency](https://github.com/Auburn/FastSIMD/tree/f7e9ce6fca475731c0a3c115ec29dcfd36886b2a) at `f7e9ce6fca475731c0a3c115ec29dcfd36886b2a`. Its CMake configuration handles that checkout.

The active LiteNetLib source reference is a6d03e548b8d23308905431be6f2273a5c0f363, matching the source commit recorded by the LiteNetLib 2.1.5 NuGet package. The bundled notice comes from that commit.

The active binding source is [EGP-CPP](https://github.com/ZSG-Studios/EGP-CPP), pinned under `godot-gdext/godot-cpp` to `327ba4aadfd28837d46d7524e8e69283b9af0c62`. The fork preserves its [original godotengine/godot-cpp upstream](https://github.com/godotengine/godot-cpp).
