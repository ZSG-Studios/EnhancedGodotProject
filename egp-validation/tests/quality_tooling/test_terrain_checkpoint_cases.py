"""Portable source controls for the typed terrain checkpoint fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world" / "terrain_checkpoint_cases.h"


class TerrainCheckpointCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(CASES.read_text(encoding="utf-8"))
        verify(source)
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                self.assertEqual(source.count(compact(old)), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(compact(old), compact(new), 1))

    def test_independent_donors_and_bound_receiver(self):
        def verify(source):
            require_order(source, """
                inline constexpr TagId marked{ 41 };
                inline const TypeDescriptor payload{ 50, "test.terrain_checkpoint", 1, ValueKind::StableId };
                inline constexpr ComponentSwitch disabled{ false };
            """)
            populate = body(source, "inline std::optional<WorldCheckpoint> populate(CheckpointScene &scene)")
            self.assertEqual(populate.count("return"), 2)
            require_order(populate, """
                const Handle removed = world.create(90);
                if (!world.alive(parent) || !world.alive(child) || !world.destroy(removed) ||
                    !scene.components().insert(child, payload.id, StableId{ 77 }, disabled) ||
                    !scene.configure_tags({ marked }, 2) || !scene.tags()->add(child, marked)) {
                    return std::nullopt;
                }
                return scene.capture(7);
            """)
            require_order(body(source, "inline bool exercise()"), """
                const auto recipe = terrain::current_identity();
            """, """
                const auto binding = GeneratorBinding::make(recipe);
                if (!binding || binding->identity() != recipe) { return false; }
                CheckpointScene donor(types, *binding), ordinary(types), retired(types, *binding);
                const auto bound_image = populate(donor);
                const auto plain_image = populate(ordinary);
                const Handle removed = retired.world().create(99);
                if (!bound_image || !plain_image || donor.world().generator() != recipe || ordinary.world().generator() ||
                    !retired.world().destroy(removed) || !retired.configure_tags({ marked }, 2)) { return false; }
                const auto no_rows = retired.capture(8);
                const WorldCheckpoint reserved{ 8, {}, {}, { 99 }, TagSnapshot{ { marked, {} } }, recipe };
                if (no_rows != reserved) { return false; }
                saved = *bound_image;
                plain = *plain_image;
                empty = *no_rows;
                donor_child = donor.world().find(20);
                plain_child = ordinary.world().find(20);
            }
            const WorldCheckpoint expected{ 7, { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } },
                { { payload, { { 20, StableId{ 77 }, disabled } } } }, { 90 }, TagSnapshot{ { marked, { 20 } } } };
                auto with_recipe = expected;
                with_recipe.generator = recipe;
                if (plain != expected || plain.generator || saved != with_recipe || saved.generator != recipe ||
                    saved == plain) { return false; }
                const auto selected = GeneratorBinding::make(terrain::current_identity());
                if (!selected) { return false; }
                CheckpointScene scene(types, *selected);
            """)

        self.check(verify,
                   ("TagId marked{ 41 }", "TagId marked{ 42 }"),
                   ("TypeDescriptor payload{ 50,", "TypeDescriptor payload{ 51,"),
                   ("ComponentSwitch disabled{ false }", "ComponentSwitch disabled{ true }"),
                   ("return scene.capture(7);", "return std::nullopt;"),
                   ("const Handle removed = world.create(90);", "const Handle removed = world.create(99);"),
                   ("!world.destroy(removed) ||", ""),
                   ("populate(ordinary)", "populate(donor)"),
                   ("retired.capture(8)", "ordinary.capture(8)"),
                   ("reserved{ 8,", "reserved{ 7,"),
                   ("8, {}, {}, { 99 }", "8, saved.records, {}, { 99 }"),
                   ("8, {}, {}, { 99 }", "8, {}, saved.components, { 99 }"),
                   ("{ 99 }, TagSnapshot", "{}, TagSnapshot"),
                   ("TagSnapshot{ { marked, {} } }", "TagSnapshot{}"),
                   ("{ marked, {} }", "{ marked, { 99 } }"),
                   ("}, recipe };", "}, std::nullopt };"),
                   ("if (no_rows != reserved) { return false; }", ""),
                   ("empty = *no_rows;", "empty = reserved;"),
                   ("{ 20, 10, { 0, 3, 0 } }", "{ 20, 0, { 0, 3, 0 } }"),
                   ("{ 20, StableId{ 77 }, disabled }", "{ 20, StableId{ 77 } }"),
                   ("{ 90 }, TagSnapshot", "{}, TagSnapshot"),
                   ("{ marked, { 20 } }", "{ marked, {} }"),
                   ("saved != with_recipe ||", ""),
                   ("GeneratorBinding::make(terrain::current_identity())", "GeneratorBinding::make(*saved.generator)"))

    def test_rejections_preserve_live_state_before_retry(self):
        def verify(source):
            require_order(body(source, "inline bool exercise()"), """
                const auto prior = scene.capture(3);
                if (!prior || !scene.restore(*prior, 3) || !scene.tags()) { return false; }
                const auto *world = &scene.world();
                const auto *store = &scene.components();
                const auto *tags = scene.tags();
                const auto revision = tags->revision();
                const Handle old = world->find(20);
                const auto journal = world->events();
                const auto unchanged = [&] {
                    return &scene.world() == world && &scene.components() == store && scene.tags() == tags &&
                        scene.restored_tick() == 3 && scene.capture(3) == prior && world->generator() == recipe &&
                        world->epoch() == old.epoch && world->find(20) == old && world->alive(old) &&
                        world->events() == journal &&
                        store->find(old, payload.id) == ComponentValue{ StableId{ 88 } } &&
                        tags->revision() == revision && tags->contains(old, marked);
                };
                const auto refused = [&](const WorldCheckpoint &candidate, std::uint64_t tick) {
                    return !scene.restore(candidate, tick) && unchanged();
                };
                if (!unchanged() || !refused(plain, 7) || !refused(saved, 6) ||
                    scene.world().restore(saved.records) || !unchanged() ||
                    scene.world().restore_checkpoint(saved.records, saved.retired_ids) || !unchanged()) {
                    return false;
                }
                const auto unsupported = [&](GeneratorIdentity changed) {
                    auto candidate = saved;
                    candidate.generator = changed;
                    return candidate != saved && !GeneratorBinding::make(changed) && refused(candidate, 7);
                };
                auto legacy = recipe;
                legacy.backend = GeneratorIdentity::Backend::FastNoiseLite;
                auto pin = recipe;
                pin.fastnoise2_revision.front() = '0';
                auto simd = recipe;
                simd.fastsimd_revision.front() = '0';
                auto seed_change = recipe;
                ++seed_change.seed;
                auto broken = saved;
                broken.components.front().rows.front().owner = 90;
                if (!unsupported({}) || !unsupported(legacy) || !unsupported(pin) || !unsupported(simd) ||
                    !unsupported(seed_change) || !refused(broken, 7) || !restored(scene, saved, old, donor_child)) {
                    return false;
                }
            """)

        self.check(verify,
                   ("world->alive(old) &&", ""),
                   ("world->events() == journal", "true"),
                   ("&& unchanged();", ";"),
                   ("!refused(plain, 7) ||", ""),
                   ("auto legacy = recipe;", "auto legacy = recipe; ++legacy.seed;"),
                   ("!unsupported(pin) ||", ""),
                   ("!unsupported(simd) ||", ""),
                   ("refused(candidate, 7)", "true"),
                   ("!restored(scene, saved, old, donor_child)", "false"))

    def test_populated_reservation_refuses_only_retired_id_then_retries(self):
        def verify(source):
            require_order(body(source, "inline bool exercise()"), """
                !restored(scene, saved, old, donor_child)) { return false; }
                const Handle parent = scene.world().find(10), populated = scene.world().find(20);
                const auto populated_events = scene.world().events();
                const auto populated_revision = scene.tags()->revision();
                if (scene.world().create(90) != Handle{} || scene.world().find(90) != Handle{} ||
                    scene.world().epoch() != populated.epoch || scene.world().find(10) != parent ||
                    scene.world().find(20) != populated || !scene.world().alive(parent) ||
                    !scene.world().alive(populated) || scene.world().parent(populated) != parent ||
                    scene.world().events() != populated_events || !scene.tags() ||
                    scene.tags()->revision() != populated_revision || !scene.tags()->contains(populated, marked) ||
                    scene.restored_tick() != 7 || scene.capture(7) != saved) { return false; }
                const Handle neighbor = scene.world().create(91);
                if (!scene.world().alive(neighbor) || scene.world().find(91) != neighbor ||
                    neighbor.epoch != populated.epoch || !scene.world().alive(populated) ||
                    scene.world().retired_ids() != std::vector<StableId>{ 90 } ||
                    !restored(scene, saved, populated, donor_child) || scene.world().alive(neighbor) ||
                    scene.world().find(91) != Handle{}) { return false; }
                const Handle child = scene.world().find(20);
                auto missing = empty;
            """)

        self.check(verify,
                   ("scene.world().create(90)", "scene.world().create(99)"),
                   ("scene.world().create(90) != Handle{} ||", ""),
                   ("if (scene.world().create(90) != Handle{} ||", "(void)scene.world().create(90); if ("),
                   ("scene.world().find(90) != Handle{} ||", ""),
                   ("scene.world().events() != populated_events ||", ""),
                   ("scene.tags()->revision() != populated_revision ||", ""),
                   ("scene.restored_tick() != 7 || scene.capture(7) != saved", "false"),
                   ("scene.world().create(91)", "scene.world().find(20)"),
                   ("!scene.world().alive(neighbor) ||", ""),
                   ("!restored(scene, saved, populated, donor_child) ||", ""),
                   ("|| scene.world().alive(neighbor) ||", "||"),
                   ("scene.world().find(91) != Handle{}", "false"))

    def test_matching_restore_and_plain_recovery(self):
        def verify(source):
            restored = body(source, "inline bool restored(")
            self.assertEqual(restored.count("return"), 2)
            require_order(restored, """
                if (!scene.restore(saved, 7)) { return false; }
                auto &world = scene.world();
                const Handle parent = world.find(10), child = world.find(20);
                return scene.restored_tick() == 7 && scene.capture(7) == saved && world.generator() == saved.generator &&
                    world.epoch() != old.epoch && world.epoch() != donor.epoch && !world.alive(old) && !world.alive(donor) &&
                    world.alive(parent) && world.alive(child) && world.parent(child) == parent &&
                    world.world_position(child) == Vec3{ 2, 3, 0 } && world.retired_ids() == std::vector<StableId>{ 90 } &&
                    world.events() == std::vector<Event>{ { EventKind::Restored, 0, 0 } } &&
                    scene.components().find(child, payload.id) == ComponentValue{ StableId{ 77 } } &&
                    scene.components().activation(child, payload.id) == disabled && !scene.components().find(old, payload.id) &&
                    scene.tags() && scene.tags()->contains(child, marked) && !scene.tags()->contains(old, marked);
            """)
            exercise = body(source, "inline bool exercise()")
            require_order(exercise, """
                auto missing = empty;
                missing.generator.reset();
                if (scene.restore(missing, 8) || !scene.world().alive(child) || scene.capture(7) != saved ||
                    scene.restored_tick() != 7 || !scene.restore(empty, 8) || scene.restored_tick() != 8 ||
                    scene.world().epoch() == child.epoch || scene.world().alive(child) || scene.world().size() != 0 ||
                    scene.world().generator() != recipe || scene.capture(8) != empty || scene.world().create(99) != Handle{}) {
                    return false;
                }
                CheckpointScene ordinary(types);
                const Handle prior_plain = ordinary.world().create(20);
                if (!ordinary.world().alive(prior_plain) || !ordinary.configure_tags({ marked }, 2)) { return false; }
                const auto initial = ordinary.capture(0);
                return initial && !initial->generator && !ordinary.restore(saved, 7) && !ordinary.restored_tick() &&
                    ordinary.world().alive(prior_plain) && ordinary.capture(0) == initial && !ordinary.world().generator() &&
                    restored(ordinary, plain, prior_plain, plain_child);
            """)

        self.check(verify,
                   ("!scene.restore(saved, 7)", "false"),
                   ("!world.alive(donor) &&", ""),
                   ("!scene.tags()->contains(old, marked);", "true;"),
                   ("EventKind::Restored", "EventKind::Created"),
                   ("missing.generator.reset();", ""),
                   ("!scene.restore(empty, 8) ||", ""),
                   ("scene.capture(8) != empty ||", ""),
                   ("scene.world().create(99) != Handle{}", "false"),
                   ("scene.world().create(99)", "scene.world().create(90)"),
                   ("!ordinary.restore(saved, 7) &&", ""),
                   ("restored(ordinary, plain, prior_plain, plain_child)", "true"))

    def test_public_result_cannot_skip_exercise(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_terrain_checkpoint_cases()"),
                             "returnegp::native_world_test::terrain_checkpoint_cases::exercise();")
            exercise = body(source, "inline bool exercise()")
            # Only the three predicate lambdas and final ordinary retry can return success.
            self.assertEqual(exercise.replace("returnfalse;", "").count("return"), 4)

        self.check(verify,
                   ("return egp::native_world_test::terrain_checkpoint_cases::exercise();",
                    "egp::native_world_test::terrain_checkpoint_cases::exercise(); return true;"),
                   ("if (no_rows != reserved) { return false; }", "return true;"),
                   ("TypeRegistry types;", "return true; TypeRegistry types;"),
                   ("const Handle child = scene.world().find(20);", "return true;"))


if __name__ == "__main__":
    unittest.main()
