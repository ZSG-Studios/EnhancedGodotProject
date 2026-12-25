Godot Box2D v3 is a high-performance physics extension that implements Box2D v3. This copy is built for EGP (Godot 4.8). It can be considered a successor to the [Godot Box2D](https://github.com/appsinacup/godot-box2d) extension.

It is a drop-in replacement for Godot Physics 2D. It adds no new node types: the
existing `RigidBody2D`, `CharacterBody2D`, `Area2D` and joint nodes are all served by Box2D once the
extension is enabled.

## Features

- Improved stability and performance, especially for large piles of bodies
- Faster, more accurate queries (e.g. `cast_motion`, `intersect_ray`)
- Continuous collision detection (CCD) enabled by default for dynamic vs static collisions
- [Additional APIs](#additional-apis) to make the physics server easier and faster to use

## Requirements

- Matching EGP 4.8 Mono editor and .NET 11 SDK; Windows x64 or Linux x86_64 with Vulkan and Forward+
- To build from source: the workspace-qualified xmake, a C++ compiler, Git and Python 3

## Installation

The EGP build stages the extension under `<install-prefix>/addons/gde_box2d/`, including the
manifest and platform libraries in `bin/`. The default prefix is
`.egp-data/build/xmake/<plat>/<arch>/<mode>/install/project`; an explicit isolated prefix may override it.
It does not install into the live game project automatically.

To use it in your own project:

1. Copy the qualified `<install-prefix>/addons/gde_box2d/` and `<install-prefix>/addons/gde_shared/` into that
   project's `addons/` folder. The C# classes of the addon build on `GdeObject` in `gde_shared`; without it a C#
   project does not compile. Keep the directory names and layout so the paths in the manifest resolve.
2. Open the project. Godot loads the extension at startup.
3. In **Project Settings → Physics → 2D**, set **Physics Engine** to `Box2D`.
4. Restart the editor.

`physics/2d/physics_engine` is Godot's own setting. `Box2D` only appears in the dropdown once the
extension has loaded, which makes the dropdown a quick way to confirm the install worked.

## Building from source

Build and run headless CPU/import tests on the build host: Linux targets on Linux, Windows targets on native Windows. Physical GPU checks run on the designated GPU host for each platform, with the assigned guards and immutable matching artifacts. The examples below do not qualify an untested platform, mode or package.

```sh
# Run from the integration workspace root with a matching editor/API.
xmake f -p linux -a x86_64 -m debug --egp_graphics=vulkan --egp_editor=/absolute/verified/editor
xmake build -j32 egp-addon-box2d
```

Run from the workspace root. Intermediates live under the configured `.egp-data/build/xmake/<plat>/<arch>/<mode>/gde`, and installation stays in the isolated install project. The extension consumes the pinned Box2D adapter. Select `-m debug` or `-m release`; runtime manifests retain the expected template_debug/template_release filenames.

## Testing

Build and run the focused native fixtures through xmake, for example `xmake run egp-test-box2d-body`. `egp-native-tests` aggregates the registered offline native fixtures. Windows compilation/runtime acceptance is separate from Linux evidence.

The managed `box2d-level` and `box2d-solver` cases exercise the installed addon. Use the staged
project and runner described in the [validation guide](../../egp-validation/README.md).

## Project settings

Box2D specific settings live under `physics/box_2d/` in Project Settings. They are read once at
startup, so **changing one requires a restart**. The current definitions are in
[box2d_project_settings.cpp](src/box2d_project_settings.cpp).

## Additional APIs

These sit on top of the standard `PhysicsServer2D` interface and are reached through the
`Box2DPhysicsServer2D` singleton, which exists only while the Box2D engine is active.

### `space_get_body_move_events(space) -> Array`

Returns every body that moved during the last step, as a flat array of
`[user_data, transform, user_data, transform, ...]`. This syncs a large number of bodies without a
callback or a node per body. Bodies whose user data was never set come back empty, so skip those.
Fails if called while the space is stepping.

### `body_set_user_data(body, data)` / `body_get_user_data(body) -> Variant`

Attaches an arbitrary value to a body. It is the value handed back by
`space_get_body_move_events`, so it is usually the index you want to write the transform into.

Together they drive thousands of bodies from a single `MultiMesh`:

Use the generated C# wrapper around the **live** physics server (do not instantiate another server). In a `Node2D`, with the installed generated bindings and a `MultiMesh` named `multimesh`:

```csharp
var box2d = new Gde.Generated.Box2DPhysicsServer2D(
    Godot.Engine.GetSingleton("PhysicsServer2D"));
var events = box2d.SpaceGetBodyMoveEvents(GetWorld2D().Space);
for (int i = 0; i < events.Count; i += 2)
{
    if (events[i].VariantType == Godot.Variant.Type.Nil)
        continue;
    multimesh.SetInstanceTransform2D(
        (int)events[i].AsInt64(), events[i + 1].AsTransform2D());
}
```

EGP does not include GDScript. The upstream Godot version references describe the extension
lineage; use the matching EGP API/SDK for this workspace.

### `cast_shape(parameters) -> Dictionary`

On `get_world_2d().direct_space_state`. Takes a `PhysicsShapeQueryParameters2D` and returns the
nearest hit along its motion, or an empty dictionary if there is none. Godot's `cast_motion` returns
only safe and unsafe fractions, so this saves a second query to find out what was actually hit and
where the shape ended up:

| Key | Meaning |
|---|---|
| `point` | contact point |
| `destination` | where the cast shape's origin comes to rest |
| `normal` | contact normal |
| `shape` | index of the shape that was hit |
| `rid` | RID of the collider |
| `collider_id` | instance id of the collider |
| `collider` | the collider object, present only when the instance id is valid |

### `cast_shape_all(parameters, max_results = 32) -> Array[Dictionary]`

The same, but returns every hit along the motion sorted by distance rather than just the nearest.

## Collision layers and masks

**Known limit in 0.1.** Box2D is stricter than Godot Physics about collision layers and masks. It will be aligned with Godot after 0.1; Box3D already follows Godot's rule.

- **Two bodies** collide only when each body's mask contains the other's layer. Godot Physics needs only one side.
- **Motion tests** (`body_test_motion`, `move_and_collide`, `move_and_slide`) stop the moving body only when its mask contains the other body's layer and the other body's mask contains the mover's layer. Godot Physics uses only the mover's mask.
- **Areas**: an `Area2D` detects a body only when the area's mask contains the body's layer and the body's mask contains the area's layer. Godot Physics uses only the area's mask.

What you will see: a body or character falls through a floor whose own mask is empty, and an `Area2D` with no layer set detects nothing. Nothing collides that should not, and objects on the default layer and mask behave as in Godot Physics.

Workaround: give both objects masks that contain each other's layer.

Space-state queries on `PhysicsDirectSpaceState2D` use the collision mask you pass, against each object's layer, as in Godot Physics. The raw `Box2DNative` API does not go through the physics server; shapes and queries there use the Box2D category and mask bits you set.

## Unsupported Features / Limitations

Most of the Physics API has been implemented, but the following features do not have parity with Godot Physics:

- `WorldBoundaryShape2D` is a box 2 km on each side of the boundary's origin and 2 km deep, not an
  infinite plane. Bodies that travel past its ends fall around it.
- `SeparationRayShape2D` unsupported
- Space parameters (`space_set_param`) unsupported because Box2D v3 uses a different solver
- "Cast Ray" CCD mode (`CCDMode::CCD_MODE_CAST_RAY`) unsupported
- Contacts are not visible when `Visible Collision Shapes` is enabled
- Convex polygons cannot have more than 8 vertices (does not affect `CollisionPolygon2D`)
- `CharacterBody2D`: unstable movement on moving platforms
- One-way collision is decided from the contact normal, ignoring the one-way
  collision margin. A rigid body that ends up overlapping a one-way platform from above is pushed
  back out rather than allowed to continue through. Character movement (`CharacterBody2D`) still
  accounts for penetration depth and margin.
- The per-shape one-way collision direction Godot 4.7 supplies is ignored. The normal is still
  derived from the shape transform.
- Collision exceptions place the two bodies in the same simulation island, so they sleep and wake
  together, and adding one at runtime wakes both.
- Removing a collision exception between two bodies that are already overlapping and at rest does
  not push them apart. Collision resumes once either body moves.

## Planned Features

- [Cross-platform determinism](https://box2d.org/posts/2024/08/determinism/)
- Serialization + Rollback

## Credits

Originally created by Andrew Song ([Pizzaandy](https://github.com/Pizzaandy)).
