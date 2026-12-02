# References

Per the "research and save working examples first" rule.

## Glaze (official examples, used as the behaviour baseline)

- Repository: https://github.com/stephenberry/glaze
- Commit vendored: `bc55f19d8d55a62b7d491eb3cb79e8de63970f5f` (2026-11-29), cloned into `glaze/`
- Files inspected: `README.md` (struct reflection example), `include/glaze/json/generic_fwd.hpp` (`glz::generic`, `generic_u64`), `include/glaze/core/opts.hpp` (`prettify`, `skip_null_members`, ...)
- Behaviour: `glz::write_json(s)` / `glz::read_json<my_struct>(buffer)` round-trip a plain aggregate with no metadata; `glz::reflect<T>::size` and `keys` expose field names.
- Observed locally: `tests/test_glaze.cpp` reproduces the README example and the generic round trip (PASSED on 2026-12-01, MSVC 19.51, C++23).

## Godot side

- No shipped AAA Godot integration of Glaze exists to compare against. The Variant bridge follows the Godot API shape of `JSON` (`stringify` / `parse_string` / `validate`) so it is a drop-in alternative; that mapping is this project's own, verified by compilation only (no editor binary exists yet).
- godot-cpp binding conventions: `godot-cpp/test/src/register_types.cpp`, `godot-gdext/gde-box3d/CMakeLists.txt`.
