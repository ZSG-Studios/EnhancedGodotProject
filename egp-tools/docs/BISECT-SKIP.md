# Bisect skip list

These egp-engine commits are known not to build, or to carry tests that fail at that commit only because related changes landed in a different order. Skip them when bisecting, so they are not blamed for a regression. Each entry names the review finding that records it.

| Commits (egp-engine, oldest first) | Problem | Fixed by | Record |
|---|---|---|---|
| `3d7f2ecca0fb8adedbe040ca3a10f513ecce9660`<br>`fa2ce07ce360b49521ae609ec6a0c8a9cccf2396`<br>`7ddb30ebd1d0d8f9361176ef6562a0d6b255aa8d`<br>`03d708bf4cd8c29f05571750d94b24cfa298261e`<br>`40c80e2007e4b46049de92729e78a0b2005f178f` | Does not build. `modules/jolt_physics/2d/shapes/jolt_shape_collide_2d.cpp` includes `jolt_custom_concave_polygon_shape_2d.h` and calls `JoltCustomConcavePolygonShape2D::solve_world_boundary`. Neither exists until the next commit. | `25997f61b05dc5726d527e91c065ebbc758a6d16` | EGP-Review rows 781 and 787 |
| `b7a252be0a39b46198f2d6ba8ad4a633c9411f8a`<br>`feb6ab731bfb7078f34cedf62694b0b061d7f94c`<br>`e36731e5eb0a70256ce33a2b9c50c0d062ca4efa` | Builds, but the rewritten Jolt 2D joint tests fail: T-J5, T-J5a and T-J5b "Freeing the joint leaves the collision exceptions" (`modules/jolt_physics/tests/test_jolt_2d_joints.h`). The tests landed before the code change they expect. | `f4c72ca2c380691227df1bad7264f2c73d5cf179` | EGP-Review row 1124 |

`fa2ce07ce` is in the first row for its build failure. On its own, its rigid-body scale tests would also fail until 300c78b4e and 513dc9e1a (EGP-Review row 784).

Run from `egp-engine` after `git bisect start`:

```sh
git bisect skip 3d7f2ecca0fb8adedbe040ca3a10f513ecce9660 fa2ce07ce360b49521ae609ec6a0c8a9cccf2396 \
  7ddb30ebd1d0d8f9361176ef6562a0d6b255aa8d 03d708bf4cd8c29f05571750d94b24cfa298261e \
  40c80e2007e4b46049de92729e78a0b2005f178f b7a252be0a39b46198f2d6ba8ad4a633c9411f8a \
  feb6ab731bfb7078f34cedf62694b0b061d7f94c e36731e5eb0a70256ce33a2b9c50c0d062ca4efa
```

When adding an entry, give full commit ids, the reason, the commit that fixes it, and the finding that records it. Commits are never rewritten to remove an entry.
