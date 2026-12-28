# C# compatibility overloads

EGP's C# API (GodotSharp, GodotSharpEditor) keeps source compatibility with Godot's API but no binary compatibility with assemblies compiled against pre-EGP Godot: EGP runs on .NET 11, and such assemblies do not load as they are. Recompile them against EGP.

The engine keeps compatibility bindings (`bind_compatibility_method`) for old method signatures. The C# bindings generator (`editor/bindings_generator.cpp`) offers such an overload only when its C# parameters differ from every current method's. When they are the same:

- **Same C# return type:** the current method already serves callers of the old signature; nothing is generated.
- **Different C# return type:** C# cannot overload on the return type alone, so the old overload is not offered. Source code still compiles against the current method; a binary compiled against the old one does not bind to it.

Running the generator with `--verbose` prints one line per overload in the second group (`C# compat overload not generated, return type differs: …`). That output is authoritative; the list below was taken from the engine source for review.

## Intentional EGP API changes

EGP 0.1.0 is unreleased, so these return and parameter types were widened without compatibility bindings; in C# they are `long` instead of `int`, so a process ID from `OS.CreateProcess` passes straight to `OS.Kill`. The engine values never fitted `int`: process IDs are `ProcessID` (`int64_t`; Windows process IDs are `DWORD`s) and the frame counter is `uint64_t`, so the old `int` types truncated them. HTTPRequest's body sizes, downloaded byte count and `body_size_limit` property are `int64_t`, as `HTTPClient` reports them (in C#, `BodySizeLimit` is a `long`), so a download larger than 2 GiB reports its full size. These methods have no compatibility bindings because none is possible: an argument or return value's integer width is not part of a method's hash, and the GDExtension calling convention passes every integer as 64 bits, so GDExtension callers are unaffected.

| Method | Godot type | EGP type |
|---|---|---|
| `OS.create_instance` | returns `int` (int32) | returns `int64_t` (ProcessID) |
| `OS.create_process` | returns `int` (int32) | returns `int64_t` (ProcessID) |
| `OS.get_process_id` | returns `int` (int32) | returns `int64_t` (ProcessID) |
| `OS.kill` | `pid` is `int` (int32) | `pid` is `int64_t` (ProcessID) |
| `OS.is_process_running` | `pid` is `int` (int32) | `pid` is `int64_t` (ProcessID) |
| `OS.get_process_exit_code` | `pid` is `int` (int32) | `pid` is `int64_t` (ProcessID); the exit code stays `int` |
| `Engine.get_frames_drawn` | returns `int` (int32) | returns `int64_t` |
| `HTTPRequest.get_body_size` | returns `int` (int32) | returns `int64_t` |
| `HTTPRequest.get_downloaded_bytes` | returns `int` (int32) | returns `int64_t` |
| `HTTPRequest.get_body_size_limit` | returns `int` (int32) | returns `int64_t` |
| `HTTPRequest.set_body_size_limit` | `bytes` is `int` (int32) | `bytes` is `int64_t` |
| `HTTPRequest.body_size_limit` (C# `BodySizeLimit`) | property is `int` (int32) | property is `int64_t`; `long` in C# |

### Integer vector constructors reject out-of-range components

When a `Vector2i(x, y)`, `Vector3i(x, y, z)`, `Vector4i(x, y, z, w)` or `Rect2i(x, y, width, height)` is built through Variant construction, its arguments are Variant integers (`int64_t`), but the components are 32-bit. Godot wraps an argument outside the `int32` range, so `Vector2i(4294967297, 0)` is `(1, 0)`. In EGP such an argument is an error and gives `0` for that component. This covers every Variant construction path: `Variant::construct` (used by `Expression` and by GDExtension's `variant_construct`), validated construction, and the pointer constructors GDExtension gets from `variant_get_ptr_constructor`. It matches EGP's `Vector2`/`Vector3`/`Vector4` to integer vector conversions. Arguments in range give the same result as before.

C# is not affected: its `Vector2I`, `Vector3I`, `Vector4I` and `Rect2I` are plain C# structs whose constructors take `int`, so out-of-range values never reach these engine constructors.

### Hidden properties that forward to deprecated members are obsolete

A property the engine registers with `PROPERTY_USAGE_INTERNAL` is generated with `[EditorBrowsable(EditorBrowsableState.Never)]` and has no class reference entry of its own. When its getter or setter is deprecated, or its type or a type argument of it (the `T` of `Array<T>`) is a deprecated class, EGP marks the property `[Obsolete]` with that member's deprecation message. Code that uses such a property gets warning CS0618, the same warning it gets for calling the deprecated getter or setter directly; Godot hid the warning inside the generated code instead.

### C#: `CasecmpTo` and `NocasecmpTo` compare like the engine (upstream defect fixed)

`StringExtensions.CasecmpTo` and `NocasecmpTo` mirror the engine's `String.casecmp_to` and `nocasecmp_to`, which compare by Unicode code point, `nocasecmp_to` after converting both strings to upper case with the engine's case table. Godot's C# versions compared with the current culture instead, so `"a".CasecmpTo("B")` was `-1` under an English culture although the engine gives `1`. EGP converts both strings to engine Strings and calls the engine's functions, so the results are the engine's, characters above U+FFFF and the engine's case mappings (such as `ı` and `ſ` to `I` and `S`) included, and are `-1`, `0` or `1`. The conversion ends a string at its first U+0000 character, so `"a\0b".CasecmpTo("a")` is `0`, and keeps an unpaired surrogate as a code point of the same value (U+D800 to U+DFFF), which is compared like any other. A `null` argument now compares as an empty string, as the engine has no null String: `null` and `""` are equal, where Godot's C# put `null` first. Against a non-empty string `null` still sorts first. The obsolete `CompareTo(string, string, bool)` keeps Godot's culture-sensitive comparison, now spelled `CultureInfo.CurrentCulture.CompareInfo.Compare`.

### C#: `Md5Buffer` and `Sha1Buffer` use the engine's HashingContext

`StringExtensions.Md5Buffer` and `Sha1Buffer` (and `Md5Text` and `Sha1Text`, which encode them) hash the string's UTF-8 bytes with the engine's `HashingContext`, as `String.md5_buffer` and `sha1_buffer` do, instead of `System.Security.Cryptography`. The digests are unchanged. The methods now need the engine to be running, like the rest of GodotSharp.

### C#: `Array<T>` and `Dictionary<TKey, TValue>` are `IDisposable`

The typed collections now implement `IDisposable`. `Dispose()` disposes the untyped `Array` or `Dictionary` they wrap. A typed collection built from an untyped one, or converted to one, shares that instance, so disposing either disposes both. `Dictionary<TKey, TValue>` is not sealed and also gets `protected virtual Dispose(bool)`.

### C#: interop parameters are camelCase

The public methods of `Godot.NativeInterop` (`NativeFuncs`, `VariantUtils`, `Marshaling`) took the engine's `p_`/`r_` parameter names, such as `p_var` and `r_dest`. They are now camelCase (`variant`, `dest`), with `nativeArray`, `nativeCallable`, `nativeString`, `managedString` and `godotObject` where the plain name would clash with a local or a type name. Only calls that name these arguments (`p_var: x`) need changing.

### C#: interop types and functions have .NET names (breaking change from Godot)

The types of `Godot.NativeInterop` named after the engine's C structs now have .NET names: `godot_variant` is `GodotVariant`, `godot_string` is `GodotString`, `godot_bool` is `GodotBool`, and likewise for every other `godot_*` type, except that `godot_variant_call_error_error` is `GodotVariantCallErrorCode`. Their enum members are PascalCase (`GODOT_CALL_ERROR_CALL_OK` is `CallOk`, `ERR_HANDLER_WARNING` is `ErrHandlerWarning`). The `GodotVariant` members `Int`, `Float`, `String` and `Object` are `IntValue`, `FloatValue`, `StringValue` and `ObjectPointer`. The `NativeFuncs` functions drop their `godotsharp_` prefix and are PascalCase (`godotsharp_string_new_with_utf16_chars` is `StringNewWithUtf16Chars`). Only the names change: every type keeps its memory layout, and the native function table keeps its order. Code that uses `Godot.NativeInterop` directly, including a source generator that emits these names, must use the new names; the generated Godot API and the source generators shipped with EGP already do.

### PinJoint2D's motor and angular limits follow Chipmunk

Godot's 2D pin joint takes its motor and angular limits from Chipmunk's simple motor and rotary limit joints, and upstream `GodotPinJoint2D` (`modules/godot_physics_2d/godot_joints_2d.cpp` at 1cf49f46f, `pre_solve` and `solve`) solves them with four bugs, which EGP's Jolt Physics 2D server does not copy:

- With angular limits enabled, upstream solves the limit impulse even inside the limits, where its bias is zero and the impulse is not one-sided, so it holds the bodies' relative rotation at zero. In EGP the rotation is free inside the limits.
- Past a limit, upstream's bias velocity is `(-1 - pow(error_bias, step)) * pdist / step`, 1.85 times the excess per step, which overshoots. EGP uses Chipmunk's `(1 - pow(error_bias, step))`, 0.15 of it.
- Upstream applies the motor and limit torque impulse as `apply_torque_impulse(j * inv_inertia)`, and `apply_torque_impulse` multiplies by the inverse inertia again, so its motor barely turns a body whose inertia is far from 1. EGP scales by the inverse inertia once.
- Upstream keeps the motor and limit impulse from step to step without applying it again, so the joint's max force caps the total over the joint's life. EGP warm-starts each impulse and caps it per step, as Chipmunk does, so max force is a torque cap.

Upstream also divides by zero when neither body can rotate, and can then write NaN into their angular velocities. EGP solves no angular impulse there.

### Physics 2D: a collision layer or mask change updates broad-phase pairs at once

In Godot's 2D physics, changing an object's collision layer or mask only moved its shapes in the broad phase; pairs that the new layers forbid stayed, and pairs they allow waited until a shape moved. Until then, sleeping islands and `PhysicsServer2D.get_process_info(INFO_COLLISION_PAIRS)` reflected the old layers. EGP's Jolt Physics 2D server checks the object's pairs against the new layers when the layer or mask is set (`JoltGodotBroadPhase2D::recheck_pairs`, a full BVH collision check). Everything else in the broad phase is Godot's: the same `BVH_Manager` parameters, rects, margins and calls. Test: "A layer or mask change rechecks broad-phase pairs at once" (modules/jolt_physics/tests/test_jolt_2d_solver_settings.h).

Godot also wakes only the bodies in the changed object's constraint list, so a pair the new layers allow stays asleep: a sleeping body that now overlaps a static floor stays inside it. Rechecking the pair would be pointless if the overlap it finds were left unresolved, so EGP's Jolt Physics 2D server also wakes every body within the changed object's bounds (`JoltObject2D::_pair_filter_changed`). Test: the subcase "The floor's layer starts to match the box's mask" of "A pair that starts colliding is pushed apart on the next steps, even after sleeping" (modules/jolt_physics/tests/test_jolt_2d_contacts.h).

### Physics 2D: collinear segments collide only where they overlap, with contact points

In Godot's 2D physics, `PhysicsServer2D.shape_collide` (also used by `body_collide_shape`) gets two upstream bugs from its separating axis test for two segments that lie on one line. It reports them as colliding even when they are apart along the line, and it returns no contact points for them. Both segment normals show no gap, and the edge-to-edge contact step then drops every point, because neither point has depth along the normal. EGP's Jolt Physics 2D server uses the same test, ported line for line. For collinear segments it reports a collision only when they overlap or touch: one contact point at each end of the overlap, or one point where they touch. Segments that are apart along the line do not collide. The normal is the one Godot's test picks for that axis. Every other segment pair gets Godot's answer and points unchanged. Code: `GodotSegmentPair2D::_contacts_edge_edge` (modules/jolt_physics/2d/shapes/jolt_shape_collide_2d.cpp). Test: "Two segments give GodotPhysics2D's answer" (modules/jolt_physics/tests/test_jolt_2d_shapes.h).

### Physics 2D: freeing a body removes it from other bodies' collision exceptions (upstream defect fixed)

In Godot's 2D physics, freeing a body (`GodotPhysicsServer2D::free_rid`, `modules/godot_physics_2d/godot_physics_server_2d.cpp:1221` and its body branch at `:1234`, at 858acc2f0^) takes it out of its space, removes its shapes and deletes it, but leaves its RID in every other body's collision exceptions. `PhysicsServer2D.body_get_collision_exceptions` then still lists the freed body. Nothing depends on the stale entry, since RIDs are not reused. EGP's Jolt Physics 2D server removes the freed body's RID from every body that holds it as an exception, whether a script or a joint's `joint_disable_collisions_between_bodies` added it. Like any exception removal (`JoltBody2D::remove_collision_exception`), this wakes each such body and the bodies within its bounds; upstream's free wakes none of them. Code: `JoltPhysicsServer2D::_release_collision_exceptions` (modules/jolt_physics/2d/jolt_physics_server_2d.cpp). Tests: "Freeing a body removes it from other bodies' collision exceptions" (modules/jolt_physics/tests/test_jolt_2d_lifecycle.h) and the subcase "Freeing one body removes the other's exception and leaves an inactive joint" of T-J5 (modules/jolt_physics/tests/test_jolt_2d_joints.h).

### Physics 2D: changing nothing in a body's collision exceptions does not wake it

`PhysicsServer2D.body_add_collision_exception` and `body_remove_collision_exception` wake the body only when they change its exceptions. Godot's 2D physics wakes a rigid body in a space on every call, even one that adds an exception the body already has or removes one it does not have (`GodotPhysicsServer2D::body_add_collision_exception` and `body_remove_collision_exception`, `modules/godot_physics_2d/godot_physics_server_2d.cpp:906-919`, at 858acc2f0^). EGP's Jolt Physics 2D server treats such a call as no change and wakes nothing; a real change wakes the body and the bodies within its bounds. The same applies to `joint_disable_collisions_between_bodies`, which makes these calls. Code: `JoltBody2D::add_collision_exception` and `JoltBody2D::remove_collision_exception` (modules/jolt_physics/2d/objects/jolt_body_2d.cpp). Test: T-L3 "Adding or removing a collision exception wakes a sleeping body; a call that changes nothing does not" (modules/jolt_physics/tests/test_jolt_2d_lifecycle.h).

### Physics 2D: setting a sleeping body to its own pose does not wake it (upstream defect fixed)

In Godot's 2D physics, `PhysicsServer2D.body_set_state(BODY_STATE_TRANSFORM)` on a rigid body orthonormalizes the new transform and wakes the body unless the result equals its current transform bit for bit (`GodotBody2D::set_state`, `modules/godot_physics_2d/godot_body_2d.cpp:318-323`, at 858acc2f0^). Orthonormalizing a pure rotation changes its bits whenever the rounded `cos² + sin²` is not exactly 1, about one angle in five, so writing back the transform a body reports woke it at those angles and not at others. EGP's Jolt Physics 2D server compares the pose Godot's orthonormalized transform would have: its origin, the angle of its x axis as `JoltMath2D::get_rotation` computes it (deterministic, not the C library's `atan2`), and whether it is reflected. It reads them from the given transform before orthonormalizing it, since orthonormalizing keeps them mathematically but can change their bits. A rigid body given a transform with its own origin, angle and reflection is left exactly as it is, at any angle: nothing is rebuilt or moved, and it is not woken. A body given its own pose with a skew or a power-of-two scale added is given that pose, since neither changes the x axis's angle. A change of reflection counts as a move. A zero column or parallel columns count as a move (and warn). A body that still holds a scale, kept through set_mode from before it was rigid, drops it and wakes when given any transform, as in Godot. Godot, which compares the orthonormalized result bit for bit, wakes it at most angles there. Another scale, such as 3, can round the angle differently and wake the body. Any other position or rotation wakes it. Code: `JoltBody2D::set_transform` (modules/jolt_physics/2d/objects/jolt_body_2d.cpp). Tests: T-B8e "A sleeping body set to the transform it reports stays asleep where it is", T-B8f, T-B8g and T-B8h (modules/jolt_physics/tests/test_jolt_2d_bodies.h).

### Physics 2D: contact_max_separation has no effect

`physics/2d/solver/contact_max_separation` (`PhysicsServer2D.SPACE_PARAM_CONTACT_MAX_SEPARATION`) has no effect with Jolt Physics 2D. Godot's `GodotBodyPair2D` kept a separated contact for reuse up to this distance but never solved it, since a contact is active only with a depth above 0. Jolt Physics 2D has no speculative contacts (its speculative contact distance is 0), so it solves contacts only while shapes touch, as Godot does, and keeps no separated contacts for the value to limit. The value is stored and read back. Protection against tunnelling is continuous collision detection only, as in Godot. Code: `JoltSpace2D` (constructor, `get_param`, `set_param`; modules/jolt_physics/2d/spaces/jolt_space_2d.cpp).

### Physics 3D: a collision exception is stored once (upstream defect fixed)

In upstream Godot's Jolt module, `JoltBody3D::add_collision_exception` (modules/jolt_physics/objects/jolt_body_3d.cpp:1020-1024 at 858acc2f0^) appends the RID each time, so `PhysicsServer3D.body_get_collision_exceptions` lists a repeated exception twice, and it takes two removals to clear. Godot Physics 3D keeps exceptions in a set. EGP stores each excepted object once, for bodies and soft bodies, so one removal clears it, and freeing the excepted object leaves no stale RID. Code: `JoltBody3D::add_collision_exception`, `JoltSoftBody3D::add_collision_exception`. Tests: T-L2 and T-L3d (modules/jolt_physics/tests/test_jolt_3d_joints_lifecycle.h).

### Physics 3D: changing a collision exception wakes both objects (upstream defect fixed)

In upstream Godot's Jolt module, adding or removing a collision exception only updates the body's group filter (`JoltBody3D::_exceptions_changed`, jolt_body_3d.cpp:488-490 at 858acc2f0^) and wakes nothing, so two sleeping bodies that overlap stay inside each other after their exception is removed. Godot Physics 3D wakes the body (`GodotPhysicsServer3D::body_add_collision_exception` and `body_remove_collision_exception`, godot_physics_server_3d.cpp:861-875). EGP wakes both the body and the excepted body or soft body when an exception actually changes, so overlapping sleeping bodies separate. Godot Physics 3D wakes only the owner, on every call (`godot_physics_server_3d.cpp:861-875` at 858acc2f0^), and never on soft-body exception calls (`:1043-1055`). EGP, like its 2D server, wakes nothing when the call changes nothing, and, like `GodotBody3D::wakeup` (`godot_body_3d.h:287-292`), never wakes a body that is out of a space, static or kinematic. Code: `JoltPhysicsServer3D::body_add_collision_exception`, `body_remove_collision_exception`, `soft_body_add_collision_exception`, `soft_body_remove_collision_exception` and `_wake_exception_pair` (modules/jolt_physics/jolt_physics_server_3d.cpp). Tests: T-L3, T-L3b, T-L3c, T-L3d and T-L3e (modules/jolt_physics/tests/test_jolt_3d_joints_lifecycle.h).

### Text: a cluster of more than 255 glyphs is split into several graphemes

`Glyph.count`, the number of glyphs in a grapheme, is 8-bit and part of the extension API. In Godot's advanced text server a cluster of more than 255 glyphs, such as one base character with hundreds of combining marks, wraps its count: at 256 glyphs it becomes 0, and loops that step through the glyphs by count stop advancing and hang. EGP's text server splits such a cluster into consecutive graphemes of at most 255 glyphs and keeps every glyph. Each part gets its own share of the cluster's characters, in logical order and in proportion to its glyphs, when the cluster has at least as many characters as parts; otherwise every part keeps the cluster's start and end. Every glyph of every part after the logically first carries the new flag `TextServer.GRAPHEME_IS_CLUSTER_PART`, and everything that walks graphemes treats the parts as one grapheme: carets, selection, grapheme bounds and steps, hit testing, line and word breaking, break flags and break inserts (taken from the cluster's first character, once, after its last part, with the whole cluster's range), justification (one insert, one widened space), the logical glyph order (the parts together, then any virtual glyph inserted after them), overrun trimming, the hyphen drawn for a soft hyphen at a line end (once, in place of the first part's head), `Label.get_character_bounds` and the character positions given to accessibility (the whole cluster), and RichTextLabel's built-in character effects, which move the parts together. A custom `RichTextEffect` is still called once per part, its `CharFXTransform` holding that part's `range` and `glyph_count`; `glyph_flags` has `GRAPHEME_IS_CLUSTER_PART` on every part after the first, so the effect can treat them together. So a line break or an ellipsis never falls inside the cluster, and LineEdit, TextEdit and RichTextLabel, which snap a click to a character boundary (the first two unless `caret_mid_grapheme` is on), keep the caret outside it. As inside any grapheme of more than one character, `shaped_text_hit_test_position` and `shaped_text_get_carets` still answer positions within it. The `Glyph` layout is unchanged. Clusters of 255 glyphs or fewer are shaped exactly as before, and carry no new flag. Code: `_set_grapheme_heads`, `_shaped_text_update_breaks`, `_shaped_text_update_justification_ops`, `_shaped_text_fit_to_width`, `_order_split_clusters`, `_shaped_text_overrun_trim_to_width`, `_shape_substr` (modules/text_server_adv/text_server_adv.cpp); `glyph_parts_joined`, `glyph_continues_cluster`, `glyph_cluster_size` (servers/text/text_server.h); the caret, selection, hit-test, bounds, grapheme-step and line-break functions (servers/text/text_server.cpp); `RichTextLabel::_draw_line` (scene/gui/rich_text_label.cpp); `Label::get_character_bounds` (scene/gui/label.cpp); the text-run character positions (drivers/accesskit/accessibility_server_accesskit.cpp). Tests: "Text layout: Cluster longer than 255 glyphs" and "A one-character cluster split into parts is one grapheme to carets, hit testing, bounds and breaks" (tests/servers/test_text_server.cpp).

### Text: TextServer.GRAPHEME_IS_CLUSTER_PART (additive EGP API)

`TextServer.GraphemeFlag` gains `GRAPHEME_IS_CLUSTER_PART = 16384` (bit 14, unused in Godot at 858acc2f0^ and in Godot master as of its last change to servers/text/text_server.h, a4a9cfe9b, 2026-11-02). It marks every glyph of every part of a split cluster after the logically first (see the entry above), so a text server extension or script that walks `shaped_text_get_glyphs` can tell that one grapheme head continues another's cluster. Nothing else in the API changes, and code that ignores the flag sees the same glyphs as before. Code: servers/text/text_server.h, servers/text/text_server.cpp (binding), doc/classes/TextServer.xml.

### Text: line breaking without edge trimming makes no empty line (upstream defect fixed)

Without `BREAK_TRIM_START_EDGE_SPACES` or `BREAK_TRIM_END_EDGE_SPACES`, `TextServer.shaped_text_get_line_breaks` and `shaped_text_get_line_breaks_adv` could return a line that starts and ends at the same position. A zero-width virtual break space ends where the grapheme before it ends, so when the width forces a break after that grapheme and then one at the space, Godot's breaker pushes the second as an empty line (`servers/text/text_server.cpp:924` and `:1110` at 858acc2f0^, the width branch without trimming). Its trimming branch already skips such a line, and EGP skips it in both. By reading Godot's code, any grapheme followed by a virtual break space in a line narrower than it reaches this; EGP's tests reach it after a cluster split into parts. Code: `TextServer::shaped_text_get_line_breaks_adv` and `shaped_text_get_line_breaks` (servers/text/text_server.cpp). Test: "Text layout: Cluster longer than 255 glyphs" (its "Line breaking made an empty line" check).

### Shaders: an integer literal larger than 32 bits is an error

In Godot's shading language an `int` or `uint` literal above 4294967295 was converted from the tokenizer's double without a range check, which is undefined behaviour. EGP reports "Integer constant is too large for 32 bits." (or the unsigned form) instead. An `int` literal from 2147483648 to 4294967295 is now the bit pattern of a negative int, as in GLSL: `0xFFFFFFFF` is -1, and `-2147483648` still works. Godot's conversion gave every such literal INT_MIN on x86-64 (`0xFFFFFFFF` was -2147483648). Literals below 2147483648 and every `uint` literal up to 4294967295 keep their values. Code: `ShaderLanguage::_parse_expression` (servers/rendering/shader_language.cpp).

### Movie Maker: a WAV file longer than 32-bit sizes allow is reported

The PNG-and-WAV movie writer stores the audio size in 32-bit WAV header fields. In Godot, recording more than about 4 GB of audio wrapped those sizes, giving a header that describes only the remainder. EGP prints an error instead and leaves the sizes written at the start, those of an empty file, so a player does not read a wrong length. Code: `MovieWriterPNGWAV::write_end` (servers/movie_writer/movie_writer_pngwav.cpp).

### Random numbers: a double-precision draw uses one order on every compiler (upstream defect fixed)

`RandomPCG::randd` builds a 64-bit significand from two 32-bit draws. Godot wrote both draws in one expression, `(rand() << 32) | rand()`, where C++ leaves their order unspecified, so a compiler could take the low half first and give different numbers for the same seed than another compiler. EGP draws the high half first and the low half second, in two statements, so a seed gives the same sequence on every compiler. Seeded results of `Math::random(double, double)`, the global `randf_range`, C#'s `GD.RandRange(double, double)` and, in double-precision builds, `RandomNumberGenerator.randf_range` and `randfn` can therefore differ from Godot built with a compiler that took the low half first. Code: `RandomPCG::randd` (core/math/random_pcg.h).

### Physics: the C++ `collider` field of RayResult and ShapeResult has no `[[deprecated]]` attribute

`PhysicsDirectSpaceState2D::RayResult`, `ShapeResult` and their 3D counterparts keep the `Object *collider` field, deprecated in favour of `collider_id`, with the same layout, default and meaning. In Godot it carried a C++ `[[deprecated]]` attribute, and the engine wrapped both structs in warning suppressions because their own `get_collider()` and implicit constructors use the field. EGP suppresses no warnings, so the attribute is gone and the deprecation is stated in a comment on the field. Engine C++ that sets or reads `collider` no longer gets a compiler warning. Extensions are unaffected: the `PhysicsServer2DExtensionRayResult`, `PhysicsServer2DExtensionShapeResult`, `PhysicsServer3DExtensionRayResult` and `PhysicsServer3DExtensionShapeResult` native structs that godot-cpp generates never carried the attribute. Code: servers/physics_2d/physics_server_2d_types.h, servers/physics_3d/physics_server_3d_types.h.

### FileDialog: no "Show Package Contents" entry or `menu_open_bundle` theme icon

Godot's FileDialog lists a macOS application bundle as a file and offers "Show Package Contents" for it, with the `menu_open_bundle` theme icon. Bundles exist only on macOS, which EGP does not support, so the entry, its `ITEM_MENU_SHOW_BUNDLE_CONTENT` menu id and the theme item are gone. A theme or script that sets `menu_open_bundle` on FileDialog sets an unused item. `DirAccess.is_bundle` stays bound so that code calling it still compiles, and always returns `false`. Code: scene/gui/file_dialog.cpp, scene/gui/file_dialog.h, scene/theme/default_theme.cpp, editor/themes/theme_classic.cpp, editor/themes/theme_modern.cpp.

### Input: no `input_devices/sensors/enable_*` project settings

Godot defines `input_devices/sensors/enable_accelerometer`, `enable_gravity`, `enable_gyroscope`, `enable_magnetometer` and `enable_device_orientation`. Only Android read them, to start each sensor and, in debug builds, to warn when a getter ran with its sensor off. EGP supports Windows and Linux only, and neither reads a motion sensor, so the settings are gone. A project that sets them keeps the values in project.godot, where nothing reads them. `Input.get_accelerometer`, `get_gravity`, `get_gyroscope`, `get_magnetometer` and `get_device_orientation` are unchanged: they return what the matching `set_*` method stored. Code: core/input/input.cpp, core/input/input.h.

## EGP's C# naming style

EGP's C# follows Godot's naming style. The public Godot API keeps Godot's names, because renaming them would break every Godot C# project. The .NET naming rules below would report those names, so `modules/mono/.editorconfig` sets them to Godot's style once for all C# of the module, instead of a `[SuppressMessage]` on each declaration. Every other analyzer rule stays on. Each rule is listed with the Godot names it would report.

- **CA1069 (enums should not have duplicate values):** generated Godot enums. The engine gives some values two names, an alias kept for compatibility or a combination of flags.
- **CA1707 (identifiers should not contain underscores):** generated Godot API, such as the `_Ready` and `_Process` virtuals.
- **CA1708 (identifiers should differ by more than case):** generated Godot API, where two engine names differ only by case once converted to PascalCase.
- **CA1710 (identifiers should have correct suffix):** `Godot.Collections.Array` and `Array<T>`, Godot's name for its array type.
- **CA1711 (identifiers should not have incorrect suffix):** generated Godot API, such as flag enums named `…Flags` and signal delegates named `…EventHandler`.
- **CA1716 (identifiers should not match keywords):** generated Godot API whose names are keywords in other .NET languages.
- **CA1720 (identifiers should not contain type names):** generated Godot API, such as `Variant.Type.Int`, `Float`, `String` and `Object`.
- **IDE1006 (naming rule violation):** the module's `dotnet_naming_rule` entries are Godot's style for hand-written code: PascalCase types and members, `_camelCase` non-public fields, camelCase parameters and locals. Godot's virtuals, such as `_Ready` and `_Process`, keep their leading underscore, so IDE1006 shows them as suggestions. IDE1006 runs in the IDE only; the build does not enforce code style.

## Not offered: return type differs

| Method | Old return type | Current return type |
|---|---|---|
| `AnimationPlayer.get_assigned_animation` | `String` | `StringName` |
| `AnimationPlayer.get_autoplay` | `String` | `StringName` |
| `AnimationPlayer.get_current_animation` | `String` | `StringName` |
| `AnimationPlayer.get_queue` | `Vector<String>` | `TypedArray<StringName>` |
| `AnimationTree.get_tree_root` | `Ref<AnimationNode>` | `Ref<AnimationRootNode>` |
| `Control.get_accessibility_live` | `DisplayServerEnums::AccessibilityLiveMode` | `AccessibilityServerEnums::AccessibilityLiveMode` |
| `EditorExportPreset.get_script_export_mode` | `int` | `ScriptExportMode` |
| `FileAccess.store_16` | `void` | `bool` |
| `FileAccess.store_32` | `void` | `bool` |
| `FileAccess.store_64` | `void` | `bool` |
| `FileAccess.store_8` | `void` | `bool` |
| `FileAccess.store_buffer` | `void` | `bool` |
| `FileAccess.store_csv_line` | `void` | `bool` |
| `FileAccess.store_double` | `void` | `bool` |
| `FileAccess.store_float` | `void` | `bool` |
| `FileAccess.store_half` | `void` | `bool` |
| `FileAccess.store_line` | `void` | `bool` |
| `FileAccess.store_pascal_string` | `void` | `bool` |
| `FileAccess.store_real` | `void` | `bool` |
| `FileAccess.store_string` | `void` | `bool` |
| `FileAccess.store_var` | `void` | `bool` |
| `GLTFAccessor.get_byte_offset` | `int` | `int64_t` |
| `GLTFAccessor.get_component_type` | `int` | `GLTFComponentType` |
| `GLTFAccessor.get_count` | `int` | `int64_t` |
| `GLTFAccessor.get_sparse_count` | `int` | `int64_t` |
| `GLTFAccessor.get_sparse_indices_buffer_view` | `int` | `GLTFBufferViewIndex` |
| `GLTFAccessor.get_sparse_indices_byte_offset` | `int` | `int64_t` |
| `GLTFAccessor.get_sparse_indices_component_type` | `int` | `GLTFComponentType` |
| `GLTFAccessor.get_sparse_values_buffer_view` | `int` | `GLTFBufferViewIndex` |
| `GLTFAccessor.get_sparse_values_byte_offset` | `int` | `int64_t` |
| `GLTFBufferView.get_byte_length` | `int` | `int64_t` |
| `GLTFBufferView.get_byte_offset` | `int` | `int64_t` |
| `GLTFBufferView.get_byte_stride` | `int` | `int64_t` |
| `OptimizedTranslation.generate` | `void` | `bool` |
| `Shader.get_default_texture_parameter` | `Ref<Texture2D>` | `Ref<Texture>` |
| `Skeleton3D.add_bone` | `void` | `int` |
| `SpringBoneSimulator3D.get_end_bone_direction` | `compat::SpringBoneSimulator3D::BoneDirection` | `BoneDirection` |
| `SpringBoneSimulator3D.get_joint_rotation_axis` | `compat::SpringBoneSimulator3D::RotationAxis` | `RotationAxis` |
| `SpringBoneSimulator3D.get_rotation_axis` | `compat::SpringBoneSimulator3D::RotationAxis` | `RotationAxis` |
| `StreamPeerSocket.get_status` | `compat::StreamPeerTCP::Status` | `Status` |
| `TileMap.get_collision_visibility_mode` | `TileMap::VisibilityMode` | `DebugVisibilityMode` |
| `TileMap.get_navigation_visibility_mode` | `TileMap::VisibilityMode` | `DebugVisibilityMode` |
| `VisualShaderNodeCubemap.get_cube_map` | `Ref<Cubemap>` | `Ref<TextureLayered>` |
| `VisualShaderNodeTexture2DArray.get_texture_array` | `Ref<Texture2DArray>` | `Ref<TextureLayered>` |
| `XRServer.get_tracker` | `Ref<XRPositionalTracker>` | `Ref<XRTracker>` |
