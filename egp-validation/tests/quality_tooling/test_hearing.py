"""Portable source controls for the bounded native hearing transaction."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
IMPLEMENTATION = "hearing.cpp"


class HearingTests(unittest.TestCase):
    def assert_controls(self, name, check, *mutations):
        source = (WORLD / name).read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(file=name, mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_binding_owns_bounded_listeners_for_the_exact_provider_pair(self):
        self.assert_controls("hearing.h",
                             lambda source: require_order(source, "max_listeners = 256;", "max_pulses = 1024;",
                                                          "const World &world;", "const FixedStep &clock;",
                                                          "const std::vector<HearingListener> listeners;"),
                             ("max_listeners = 256", "max_listeners = 1024"),
                             ("max_pulses = 1024", "max_pulses = 0"),
                             ("const std::vector<HearingListener> listeners;", "std::span<const HearingListener> listeners;"))

        def check(source):
            require_order(source, "world(scene), clock(timer), epoch(scene.epoch()), listeners(rows.begin(), rows.end()),",
                          "shared_budget(budget), last(timer.completed())")
            self.assertEqual(body(source, "Hearing::bind("), compact("""
                if (!clock.valid() || clock.begun() != clock.completed() || !shared_budget ||
                        listeners.empty() || listeners.size() > max_listeners) {
                    return nullptr;
                }
                StableId previous = 0;
                for (const auto &listener : listeners) {
                    if (listener.id <= previous || world.id(listener.owner) != listener.id ||
                            !listener.category || !listener.budget || !std::isfinite(listener.radius) || listener.radius < 0) {
                        return nullptr;
                    }
                    previous = listener.id;
                }
                return std::unique_ptr<Hearing>(new Hearing(world, clock, listeners, shared_budget));
            """))

        self.assert_controls(IMPLEMENTATION, check,
                             ("last(timer.completed())", "last(0)"),
                             ("clock.begun() != clock.completed() || ", ""),
                             (" || !shared_budget", ""),
                             (" || listeners.size() > max_listeners", ""),
                             ("listener.id <= previous", "listener.id < previous"),
                             ("listener.id <= previous || world.id(listener.owner) != listener.id", "listener.id <= previous"),
                             ("!std::isfinite(listener.radius) || listener.radius < 0", "listener.radius < 0"))

    def test_open_tick_validates_all_metadata_before_any_candidate_work(self):
        def check(source):
            self.assertTrue(body(source, "Hearing::observe(").startswith(compact("""
                const auto tick = clock.begun();
                if (world.epoch() != epoch || clock.completed() != last || tick <= last ||
                        tick > clock.scheduled() || pulses.size() > max_pulses) {
                    return false;
                }
                std::uint64_t previous = 0;
                for (const auto &pulse : pulses) {
                    if (pulse.tick != tick || pulse.ordinal <= previous || !pulse.source || !pulse.category ||
                            pulse.emitter.epoch != epoch || !pulse.emitter.generation) {
                        return false;
                    }
                    const auto live = world.id(pulse.emitter);
                    if (live && live != pulse.source) { return false; }
                    previous = pulse.ordinal;
                }
                std::size_t remaining = shared_budget;
                std::vector<HearingObservation> next;
            """)))

        self.assert_controls(IMPLEMENTATION, check,
                             ("const auto tick = clock.begun();", "const auto tick = last + 1;"),
                             ("world.epoch() != epoch || clock.completed() != last || tick <= last", "world.epoch() != epoch || tick <= last"),
                             ("tick <= last ||", "tick < last ||"),
                             (" || pulses.size() > max_pulses", ""),
                             ("pulse.tick != tick || pulse.ordinal <= previous", "pulse.ordinal < previous"),
                             ("pulse.emitter.epoch != epoch || !pulse.emitter.generation", "false"),
                             ("if (live && live != pulse.source)", "if (live != pulse.source)"),
                             ("if (live && live != pulse.source)", "if (false)"),
                             ("previous = pulse.ordinal;", "previous = pulse.ordinal; if (previous >= shared_budget) { break; }"),
                             ("previous = pulse.ordinal;", "previous = pulse.ordinal; (void)world.world_position(pulse.emitter);"),
                             ("previous = pulse.ordinal;", "previous = pulse.ordinal; last = tick;"))

    def test_candidate_budgets_charge_before_filters_and_truncate_only_if_more_remain(self):
        def check(source):
            self.assertTrue(body(source, "Hearing::observe(").endswith(compact("""
                std::size_t remaining = shared_budget;
                std::vector<HearingObservation> next;
                next.reserve(listeners.size());
                for (const auto &listener : listeners) {
                    auto &result = next.emplace_back(HearingObservation{ tick, listener.id, listener.owner,
                            HearingStatus::Miss, 0, std::nullopt });
                    const auto origin = world.world_position(listener.owner);
                    if (!origin || world.id(listener.owner) != listener.id) {
                        result.status = HearingStatus::Lost;
                        continue;
                    }
                    for (const auto &pulse : pulses) {
                        if (!remaining || result.examined == listener.budget) {
                            result.status = HearingStatus::Truncated;
                            break;
                        }
                        --remaining;
                        ++result.examined;
                        if (pulse.source == listener.id || pulse.category != listener.category) {
                            continue;
                        }
                        const auto position = world.world_position(pulse.emitter);
                        if (!position) { continue; }
                        const auto distance = std::hypot(position->x - origin->x,
                                position->y - origin->y, position->z - origin->z);
                        if (distance <= listener.radius) {
                            result.status = HearingStatus::Hit;
                            result.hit = pulse;
                            break;
                        }
                    }
                }
                observations.swap(next);
                last = tick;
                return true;
            """)))

        self.assert_controls(IMPLEMENTATION, check,
                             ("if (!origin || world.id(listener.owner) != listener.id)", "if (!origin)"),
                             ("result.status = HearingStatus::Lost;", "result.status = HearingStatus::Lost; --remaining;"),
                             ("!remaining || result.examined == listener.budget", "!remaining && result.examined == listener.budget"),
                             ("--remaining;", ""),
                             ("++result.examined;", ""),
                             ("--remaining;\n\t\t\t++result.examined;\n\t\t\tif (pulse.source == listener.id || pulse.category != listener.category) {\n\t\t\t\tcontinue;\n\t\t\t}",
                              "if (pulse.source == listener.id || pulse.category != listener.category) { continue; } --remaining; ++result.examined;"),
                             ("HearingStatus::Miss, 0", "HearingStatus::Truncated, 0"),
                             ("result.status = HearingStatus::Truncated;", "result.status = HearingStatus::Miss;"),
                             ("world.world_position(pulse.emitter)", "world.world_position(world.find(pulse.source))"),
                             ("distance <= listener.radius", "distance < listener.radius"),
                             ("result.hit = pulse;", "result.hit = pulse; observations = next;"),
                             ("observations.swap(next);", ""))

    def test_completed_returns_only_an_acknowledged_owned_batch(self):
        def check(source):
            require_order(source, "std::optional<std::vector<HearingObservation>> Hearing::completed() const")
            self.assertEqual(body(source, "Hearing::completed()"), compact("""
                if (observations.empty() || world.epoch() != epoch || clock.completed() != last) {
                    return std::nullopt;
                }
                return observations;
            """))

        self.assert_controls(IMPLEMENTATION, check,
                             ("observations.empty() || ", ""),
                             ("world.epoch() != epoch || clock.completed() != last) {", "false) {"),
                             ("return observations;", "return std::vector<HearingObservation>{ observations.front() };"))


if __name__ == "__main__":
    unittest.main()
