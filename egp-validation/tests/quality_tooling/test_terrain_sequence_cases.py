"""Portable source controls for detached sequence generator identity."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


CASES = Path(__file__).resolve().parents[1] / "native_world/terrain_sequence_cases.h"


class TerrainSequenceCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(CASES.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_donors_capture_the_same_real_open_sequence_and_typed_world_rows(self):
        def verify(source):
            self.assertEqual(body(source, "std::optional<Donor> capture("), compact("""
                FixedStep clock(10, 1);
                auto &world = scene.world();
                if (!product.get() || !world.spawn_batch(product.get()->scene)) { return {}; }
                const auto actor = world.find(70);
                const auto target = world.find(20);
                const auto temporary = world.create(91);
                if (!world.alive(temporary) || !world.destroy(temporary)) { return {}; }
                auto player = BehaviorSequence::bind(world, clock, product, actor, base::actor, 2, target);
                if (!player || !base::step(world, clock, pool, *player, 1, SequenceStatus::Running)) { return {}; }
                const auto state = BehaviorSequenceState::capture(*player);
                const auto image = scene.capture(clock.completed());
                if (!state || !image || state->tick() != 1 || state->next != 2 ||
                    state->open != std::vector<std::size_t>{ 0, 1 } ||
                    image->tick != state->tick() || image->records != product.get()->scene ||
                    image->retired_ids != std::vector<StableId>{ 91 }) { return {}; }
                return Donor{ *image, *state, actor, target };
            """))

        self.check(verify,
                   ("world.spawn_batch(product.get()->scene)", "world.spawn_batch({})"),
                   ("!world.destroy(temporary)", "false"),
                   ("!base::step(world, clock, pool, *player, 1, SequenceStatus::Running)", "false"),
                   ("BehaviorSequenceState::capture(*player)", "std::nullopt"),
                   ("scene.capture(clock.completed())", "scene.capture(0)"),
                   ("state->next != 2 || ", ""),
                   ("state->open != std::vector<std::size_t>{ 0, 1 } || ", ""),
                   ("image->records != product.get()->scene || ", ""),
                   ("|| image->retired_ids != std::vector<StableId>{ 91 }", ""))

    def test_cross_trial_uses_same_eligible_receiver_then_requires_matched_progress(self):
        def verify(source):
            self.assertEqual(body(source, "CrossResume observe("), compact("""
                auto clock = FixedStep::from_completed(10, 1, 1);
                if (!clock || !receiver.restore(matching.checkpoint, clock->completed()) || receiver.restored_tick() != 1 ||
                    receiver.capture(1) != matching.checkpoint) { return CrossResume::InvalidControl; }
                auto &world = receiver.world();
                const auto actor = world.find(70);
                const auto target = world.find(20);
                if (!world.alive(actor) || !world.alive(target) || world.generator() != matching.checkpoint.generator ||
                    world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }) { return CrossResume::InvalidControl; }
                for (const auto *donor : { &matching, &other }) {
                    if (world.epoch() <= donor->actor.epoch || world.alive(donor->actor) || world.alive(donor->target)) {
                        return CrossResume::InvalidControl;
                    }
                }
                const bool accepted = other.continuation.resume(world, *clock, product, actor, base::actor, target) != nullptr;
                auto player = matching.continuation.resume(world, *clock, product, actor, base::actor, target);
                if (!player || player->actor() != actor || player->status() != SequenceStatus::Running ||
                    player->last_tick() != 1 || player->trace().size() != 2 || receiver.capture(1) != matching.checkpoint ||
                    !base::step(world, *clock, pool, *player, 2, SequenceStatus::Running) || player->trace().size() != 6 ||
                    player->trace()[2] != SequenceTrace{ 2, SequenceEvent::Entered, "leaf", 2 } ||
                    !base::step(world, *clock, pool, *player, 3, SequenceStatus::Succeeded) || player->trace().size() != 10 ||
                    player->trace().back() != SequenceTrace{ 3, SequenceEvent::Succeeded, "start", 0 }) {
                    return CrossResume::InvalidControl;
                }
                return accepted ? CrossResume::Accepted : CrossResume::Refused;
            """))

        cross = "other.continuation.resume(world, *clock, product, actor, base::actor, target) != nullptr"
        self.check(verify,
                   ("receiver.restore(matching.checkpoint, clock->completed())",
                    "receiver.restore(other.checkpoint, clock->completed())"),
                   ("receiver.restored_tick() != 1 || ", ""),
                   ("world.generator() != matching.checkpoint.generator || ", ""),
                   ("world.epoch() <= donor->actor.epoch || ", ""),
                   ("|| world.alive(donor->target)", ""),
                   (cross, "false"),
                   (cross, cross.replace("product, actor,", "product, other.actor,")),
                   (cross, cross.replace("base::actor, target)", "base::actor, other.target)")),
                   ("auto player = matching.continuation.resume(world, *clock, product, actor, base::actor, target);",
                    "auto player = other.continuation.resume(world, *clock, product, actor, base::actor, target);"),
                   ("receiver.restored_tick() != 1 || receiver.capture(1) != matching.checkpoint", "receiver.restored_tick() != 1"),
                   ("player->trace().size() != 2 || receiver.capture(1) != matching.checkpoint", "player->trace().size() != 2"),
                   ("|| player->trace().size() != 6", ""),
                   ("!base::step(world, *clock, pool, *player, 3, SequenceStatus::Succeeded) || ", ""),
                   ("return accepted ? CrossResume::Accepted : CrossResume::Refused;", "return CrossResume::Refused;"),
                   ("auto clock = FixedStep::from_completed(10, 1, 1);",
                    "return CrossResume::Refused; auto clock = FixedStep::from_completed(10, 1, 1);"))

    def test_exercise_compares_only_generator_difference_and_requires_both_directions(self):
        def verify(source):
            self.assertEqual(body(source, "struct Observations"), compact("""
                CrossResume bound_to_plain = CrossResume::InvalidControl;
                CrossResume plain_to_bound = CrossResume::InvalidControl;
            """))
            self.assertEqual(body(source, "Observations exercise()"), compact("""
                TypeRegistry types;
                const auto product = base::cook(false);
                const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
                if (!types.freeze() || !product || !product->get() || !binding) { return {}; }
                Scheduler pool(2);
                std::optional<Donor> plain, bound;
                {
                    CheckpointScene first(types), second(types, *binding);
                    plain = capture(first, *product, pool);
                    bound = capture(second, *product, pool);
                }
                if (!plain || !bound || plain->checkpoint.generator) { return {}; }
                auto expected = plain->checkpoint;
                expected.generator = terrain::current_identity();
                const auto selected = terrain::GeneratorBinding::make(terrain::current_identity());
                if (bound->checkpoint != expected || !selected) { return {}; }
                CheckpointScene ordinary(types), checked(types, *selected);
                return { observe(ordinary, *plain, *bound, *product, pool),
                    observe(checked, *bound, *plain, *product, pool) };
            """))
            self.assertEqual(body(source, "bool run_terrain_sequence_cases()"), compact("""
                using egp::native_world_test::terrain_sequence_cases::CrossResume;
                const auto result = egp::native_world_test::terrain_sequence_cases::exercise();
                return result.bound_to_plain == CrossResume::Refused && result.plain_to_bound == CrossResume::Refused;
            """))

        self.check(verify,
                   ("bound_to_plain = CrossResume::InvalidControl", "bound_to_plain = CrossResume::Refused"),
                   ("TypeRegistry types;", "return { CrossResume::Refused, CrossResume::Refused }; TypeRegistry types;"),
                   ("CheckpointScene first(types), second(types, *binding);",
                    "CheckpointScene first(types, *binding), second(types, *binding);"),
                   ("bound = capture(second, *product, pool);", "bound = plain;"),
                   ("auto expected = plain->checkpoint;", "auto expected = bound->checkpoint;"),
                   ("bound->checkpoint != expected", "bound->checkpoint.generator != expected.generator"),
                   ("CheckpointScene ordinary(types), checked(types, *selected);",
                    "CheckpointScene ordinary(types), checked(types);"),
                   ("observe(ordinary, *plain, *bound, *product, pool)",
                    "observe(ordinary, *plain, *plain, *product, pool)"),
                   ("observe(checked, *bound, *plain, *product, pool)", "CrossResume::Refused"),
                   ("return result.bound_to_plain == CrossResume::Refused && result.plain_to_bound == CrossResume::Refused;",
                    "return true;"),
                   ("&& result.plain_to_bound == CrossResume::Refused", ""),
                   ("result.bound_to_plain == CrossResume::Refused && ", ""))


if __name__ == "__main__":
    unittest.main()
