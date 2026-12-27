"""Portable source controls for capacity accounting across two dormant tag groups."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "cell_tag_dormant_cases.h"


class CellTagDormantCasesTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_donor_saves_two_nonempty_groups_before_fresh_receiver(self):
        def verify(source):
            require_order(
                source, "inline constexpr Cell north{ 3 };",
                "inline constexpr StableId north_root = 14, north_child = 15;",
            )
            self.assertEqual(body(source, "inline bool run_cell_tag_dormant_cases()"), compact("""
                namespace cases = egp::native_world_test::cell_tag_dormant_cases;
                const auto saved = cases::save();
                return saved && cases::restart(*saved);
            """))
            require_order(
                body(source, "inline std::optional<Fork> save()"),
                """TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                if (!clock || !types.freeze()) { return std::nullopt; }""",
                """auto scene = fixture_scene();
                scene.definitions.front().placements.push_back({ Placement{ 3 }, scene.definitions.back().pin, {}, north });
                const Draft draft(scene, west_root);
                LevelTransition level(types, *clock);
                const RuntimeTags seeds{ { { a, b, c }, 4 },
                    { { a, west_child }, { a, east_root }, { b, east_root }, { c, north_child } } };
                const auto launch = level.prepare_tagged(draft, { west, east, north }, seeds);
                if (!launch || !level.publish(launch) || !level.world() || !level.cells() || !level.tags()) {
                    return std::nullopt;
                }""",
                """const auto complete = level.capture();
                if (!complete || !owns(*level.cells(), north_child, north_root, north) || !level.tags()->contains(second, c) ||
                    !level.tags()->contains(first, a) || !level.tags()->contains(first, b) ||
                    !level.tags()->contains(survivor, a) || !level.deactivate_for_resume_with_tags(north)) {
                    return std::nullopt;
                }
                const auto partial = level.capture();
                if (!partial || level.tags()->size() != 3 || !level.deactivate_for_resume_with_tags(east) ||
                    level.tags()->size() != 1 || world.alive(first) || world.alive(second) || !world.alive(survivor)) {
                    return std::nullopt;
                }
                const auto proof = level.capture_resume();
                if (!proof || proof->tick() != 7) { return std::nullopt; }
                return Fork{ *proof, *partial, *complete, survivor, first, second };""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("return saved && cases::restart(*saved);", "return saved.has_value();"),
            ("{ Placement{ 3 }, scene.definitions.back().pin, {}, north }",
             "{ Placement{ 3 }, scene.definitions.back().pin, {}, east }"),
            ("{ b, east_root }, { c, north_child }", "{ b, east_root }"),
            ("!level.tags()->contains(second, c)", "!level.tags()->contains(first, c)"),
            ("!level.deactivate_for_resume_with_tags(north)", "!level.deactivate_for_resume_with_tags(east)"),
            ("level.tags()->size() != 3", "level.tags()->size() != 2"),
            ("|| world.alive(second)", ""),
            ("Fork{ *proof, *partial, *complete, survivor, first, second }",
             "Fork{ *proof, *complete, *complete, survivor, first, second }"),
        )

    def test_fresh_admission_and_tag_edit_charge_pairs_across_both_groups(self):
        def verify(source):
            require_order(
                body(source, "inline bool restart("),
                """TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                if (!clock || !types.freeze()) { return false; }
                LevelTransition level(types, *clock);""",
                """if (level.prepare_resume_tagged(saved.proof, TagPolicy{ { a, b, c }, 3 }) ||
                    !cell_resume_cases::hidden(level) || level.tags()) { return false; }
                const auto epoch = level.prepare_resume_tagged(saved.proof, TagPolicy{ { a, b, c }, 4 });
                if (!epoch || epoch == saved.survivor.epoch || !level.publish(epoch) ||
                    !level.world() || !level.cells() || !level.tags()) { return false; }""",
                """const auto before = level.capture();
                const Observation original(world);
                const auto initial = revisions(tags);
                if (!before || world.epoch() != epoch || world.alive(saved.survivor) || tags.capacity() != 4 ||
                    tags.size() != 1 || !tags.contains(survivor, a) || cells.active(east) || cells.active(north) ||
                    level.set_tag(survivor, b, true) || !original.matches(world) ||
                    revisions(tags) != initial || level.capture() != before) { return false; }""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("level.prepare_resume_tagged(saved.proof, TagPolicy{ { a, b, c }, 3 })", "false"),
            ("TagPolicy{ { a, b, c }, 3 }", "TagPolicy{ { a, b, c }, 2 }"),
            ("TagPolicy{ { a, b, c }, 4 }", "TagPolicy{ { a, b, c }, 5 }"),
            ("|| epoch == saved.survivor.epoch", ""),
            ("|| world.alive(saved.survivor)", ""),
            ("|| cells.active(north) || level.set_tag(survivor, b, true)",
             "|| cells.active(north) || level.set_tag(survivor, a, true)"),
            ("revisions(tags) != initial || level.capture() != before) {", "revisions(tags) != initial) {"),
        )

    def test_exact_fit_and_cancellation_preserve_other_group_until_fresh_ticket(self):
        def verify(source):
            require_order(
                body(source, "inline bool restart("),
                """const auto other = cells.prepare(north);
                const auto first = cells.prepare(east);
                if (!other || !first || other == first || level.capture_resume() ||
                    level.activate_for_resume_with_tags(epoch, east, first) || !cells.cancel(other) ||
                    !original.matches(world) || revisions(tags) != initial || level.capture() != before ||
                    level.capture_resume()) { return false; }""",
                """auto middle = initial;
                middle[0] += 2;
                ++middle[1];
                ++middle[2];
                if (!level.activate_for_resume_with_tags(epoch, east, first) || !level.capture_resume() ||
                    level.capture() != saved.partial || revisions(tags) != middle || tags.size() != 3 ||
                    world.find(west_child) != survivor || !tags.contains(survivor, a) || world.alive(saved.first) ||
                    !tags.contains(world.find(east_root), a) || !tags.contains(world.find(east_root), b) ||
                    !owns(cells, east_root, east_root, east) || cells.active(north) || cells.member(north_child)) {
                    return false;
                }""",
                """const Observation partial(world);
                if (level.set_tag(survivor, b, true) || !partial.matches(world) ||
                    level.capture() != saved.partial || revisions(tags) != middle) { return false; }
                const auto last = cells.prepare(north);
                if (!last || last == other || level.activate_for_resume_with_tags(epoch, north, other) ||
                    !partial.matches(world) || revisions(tags) != middle ||
                    !level.activate_for_resume_with_tags(epoch, north, last)) { return false; }""",
                """++middle[0];
                ++middle[3];
                return level.capture() == saved.complete && level.capture_resume() && revisions(tags) == middle &&
                    tags.size() == 4 && tags.contains(world.find(north_child), c) && !world.alive(saved.second) &&
                    owns(cells, north_child, north_root, north) && world.find(west_child) == survivor &&
                    clock->begun() == 7 && clock->completed() == 7;""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("const auto other = cells.prepare(north);", "const auto other = cells.prepare(east);"),
            ("level.activate_for_resume_with_tags(epoch, east, first) || !cells.cancel(other)", "!cells.cancel(other)"),
            ("!cells.cancel(other)", "!cells.cancel(first)"),
            ("middle[0] += 2;", "++middle[0];"),
            ("++middle[2];", "++middle[3];"),
            ("!level.activate_for_resume_with_tags(epoch, east, first)",
             "!level.activate_for_resume_with_tags(epoch, east, cells.prepare(east))"),
            ("|| cells.member(north_child)", ""),
            ("if (level.set_tag(survivor, b, true) || !partial.matches(world)", "if (!partial.matches(world)"),
            ("|| level.activate_for_resume_with_tags(epoch, north, other)", ""),
            ("!level.activate_for_resume_with_tags(epoch, north, last)",
             "!level.activate_for_resume_with_tags(epoch, north, other)"),
            ("++middle[3];", "++middle[2];"),
            ("level.capture() == saved.complete", "level.capture() == saved.partial"),
            ("&& !world.alive(saved.second)", ""),
            ("clock->begun() == 7 && clock->completed() == 7", "clock->completed() == 7"),
        )

    def test_revision_observer_tracks_global_and_each_tag(self):
        def verify(source):
            self.assertEqual(body(source, "inline auto revisions("), compact("""
                return std::array<std::uint64_t, 4>{ tags.revision(), tags.revision(a), tags.revision(b), tags.revision(c) };
            """))

        self.check_mutations(
            NATIVE / "cell_tag_resume_cases.h", verify,
            ("tags.revision(), tags.revision(a)", "tags.revision(a), tags.revision(a)"),
            ("tags.revision(b), tags.revision(c)", "tags.revision(c), tags.revision(b)"),
        )


if __name__ == "__main__":
    unittest.main()
