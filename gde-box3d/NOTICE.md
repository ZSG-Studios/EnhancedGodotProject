# Third-party notices

## Box3D

- Upstream: https://github.com/erincatto/box3d
- Upstream base: `804557eb957ae77454c33f09b34a23bd4ffb0708`
- License: MIT (see `box3d/LICENSE`)
- The GDE builds its in-process rollback bridge from `src/spaces/box3d_live_snapshot.c` into the Box3D static library. The bridge uses Box3D private headers and shares the library's compile settings. The vendored sources match the upstream base.

## godot-box2d (base for the Godot integration layer)

- Upstream: https://github.com/erincatto/godot-box2d
- Upstream base: `c5f55cb7dbc7362cb1941526a7d82b596cbb9b67`
- License: MIT (see `LICENSE.md`)
- The Godot integration adapts the upstream wrapper to `PhysicsServer3DExtension` and adds Box3D bindings and tests.
