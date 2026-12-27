"""Source checks for the typed, single-step Character arrival fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/character_arrival_cases.h"
HANDOFF = "CharacterArrival::continue_arrival(trip, published, donor->types)"
LINEAGE = "lineage(arrival->origin_checkpoint())"


class CharacterArrivalCasesTests(unittest.TestCase):
    def setUp(self):
        self.source = compact(FIXTURE.read_text(encoding="utf-8"))
        self.exercise = body(self.source, "inline bool exercise(")

    def rejects(self, source, check, changes):
        check(source)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                original = compact(before)
                self.assertEqual(source.count(original), 1)
                changed = source.replace(original, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_every_scenario_runs_with_both_worker_counts(self):
        wrapper = body(self.source, "inline bool run_character_arrival_cases()")
        expected = compact("""
            namespace cases = egp::native_world_test::character_arrival_cases;
            using cases::Scenario;
            const bool serial = cases::exercise(1, Scenario::Continue);
            const bool parallel = cases::exercise(2, Scenario::Continue);
            const bool before_serial = cases::exercise(1, Scenario::EditBeforeTake);
            const bool before_parallel = cases::exercise(2, Scenario::EditBeforeTake);
            const bool after_serial = cases::exercise(1, Scenario::EditBeforeStep);
            const bool after_parallel = cases::exercise(2, Scenario::EditBeforeStep);
            return serial && parallel && before_serial && before_parallel && after_serial && after_parallel;
        """)
        self.rejects(wrapper, lambda source: self.assertEqual(source, expected), (
            ("cases::exercise(2, Scenario::Continue)", "cases::exercise(1, Scenario::Continue)"),
            ("cases::exercise(2, Scenario::EditBeforeTake)", "true"),
            ("cases::exercise(1, Scenario::EditBeforeStep)", "cases::exercise(1, Scenario::EditBeforeTake)"),
            ("const bool parallel = cases::exercise(2, Scenario::Continue);",
             "const bool parallel = serial && cases::exercise(2, Scenario::Continue);"),
            ("&& after_parallel", ""),
            ("return serial &&", "return true ||"),
        ))

    def assert_trip_handoff(self, source):
        self.assertEqual(source.count(compact("CharacterTrip::begin(")), 1)
        self.assertEqual(source.count(compact("trip->prepare(")), 2)
        self.assertEqual(source.count(compact("trip->publish(")), 1)
        self.assertEqual(source.count(compact("CharacterArrival::continue_arrival(")), 3)
        require_order(source,
                      "auto donor = character_authored_donor::make(workers);",
                      "return f::same_record(pair.record) && pair.player == f::player && pair.character == f::replacement",
                      "pair.timed.world() == saved.timed.world() && pair.timed.world().retired_ids == std::vector<StableId>{20}",
                      "pair.timed.timers() == saved.timed.timers() && pair.timed.timers() == TimerSnapshot{50,100,1,{}}",
                      "initial.saved.timed.timers() == TimerSnapshot{20,100,1,{{f::event,3000}}}",
                      "CharacterTrip::begin(donor->applied, donor->types, *donor->origin, source,",
                      "const auto before = CharacterArrival::inspect(*trip);",
                      "!clean(before, workers, 50, true)",
                      "const auto refused = [&](CharacterTrip::Ticket supplied, TypeRegistry &types)",
                      "CharacterArrival::continue_arrival(trip, supplied, types) || trip.get() != owner",
                      "trip->ticket() != ticket || CharacterArrival::inspect(*trip) != before",
                      "trip->capture() != image || !lineage(trip->origin_checkpoint())",
                      "if (!refused(departure, donor->types))",
                      "const auto cancelled = trip->prepare(authored.selection, authored.arrival);",
                      "!refused(departure, donor->types) || !trip->cancel(cancelled) || !refused(cancelled, donor->types)",
                      "const auto published = trip->prepare(authored.selection, authored.arrival);",
                      "!trip->publish(published) || trip->ticket() != published || trip->resolve(departure) || trip->resolve(cancelled)",
                      """WorldCheckpoint expected{50,
                          {{110,0,{12,0,0}}, {130,110,{0,0,9}}, {140,110,{0,5,0}}},
                          {{f::schema.link, {{110,StableId{140}}}},
                           {f::schema.vector, {{140,f::motion}}},
                           {f::schema.opaque, {{130,f::original}, {140,f::original,f::disabled}}}},
                          {}};""",
                      "!matches(*live, published, true) || trip->capture() != expected",
                      "!refused(0, donor->types) || !refused(departure, donor->types) || !refused(cancelled, donor->types)",
                      "!refused(published, foreign)",
                      "retry_actor->handle != live->handle || trip->capture() != expected",
                      f"auto arrival = {HANDOFF}; if (!arrival || trip || {HANDOFF}) {{ return false; }}")

    def test_real_publication_and_same_trip_retry(self):
        self.rejects(self.exercise, self.assert_trip_handoff, (
            ("character_authored_donor::make(workers)", "character_authored_donor::make(1)"),
            ("pair.timed.world().retired_ids == std::vector<StableId>{20}", "true"),
            ("TimerSnapshot{50,100,1,{}}", "TimerSnapshot{50,100,2,{}}"),
            ("{{f::event,3000}}", "{{f::event,100}}"),
            ("|| trip.get() != owner", ""),
            ("|| !trip->cancel(cancelled)", ""),
            ("!trip->publish(published)", "false"),
            ("{140,110,{0,5,0}}", "{140,130,{0,5,0}}"),
            ("f::same_record(pair.record) &&", ""),
            ("!refused(published, foreign)", "!refused(published, donor->types)"),
            (f"auto arrival = {HANDOFF};", f"auto arrival = {HANDOFF}; auto extra = {HANDOFF};"),
            (f"|| trip || {HANDOFF}", f"|| {HANDOFF}"),
        ))

    def assert_live_observation(self, source):
        self.assertNotRegex(source, r"Scheduler|(?:advance|from_checkpoint|from_completed)\(")
        self.assertEqual(source.count(compact("arrival->step_one()")), 3)
        self.assertNotIn("returntrue;", source)
        require_order(source,
                      "source.reset(); authored.before.reset(); donor->origin.reset();",
                      "const auto root = arrival->find(110), peer = arrival->find(130), actor = arrival->find(140);",
                      "return before.same_owners(state) && clean(state, workers, expected.tick, false)",
                      f"arrival->capture() == expected && {LINEAGE}",
                      "binding && matches(*binding, actor.epoch, true) && binding->handle == actor",
                      "arrival->alive(root) && arrival->alive(peer) && arrival->alive(actor)",
                      "arrival->find(110) == root && arrival->find(130) == peer && arrival->find(140) == actor",
                      "arrival->rows(41) == std::vector<ComponentRow>{{110,root,StableId{140}}}",
                      "arrival->rows(42) == std::vector<ComponentRow>{{140,actor,f::motion}}",
                      "arrival->rows(43) == std::vector<ComponentRow>{{130,peer,f::original},"
                      "{140,actor,f::original,f::disabled}}",
                      "actor.epoch == published || actor.epoch == cancelled || actor.epoch == departure",
                      "actor.epoch == initial.owner.epoch || arrival->observation() || !visible()",
                      "initial.owner, initial.actor, initial.bystander, old_root, old_peer, old_actor,"
                      "original->handle, live->handle",
                      "if (arrival->alive(old)) { return false; }",
                      "for (const auto id : {10,20,30,40}) { if (arrival->find(id) != Handle{}) { return false; } }",
                      "destination.reset(); if (!arrival->step_one()) { return false; }",
                      "expected.tick = 51;",
                      "const auto trace = arrival->observation();",
                      "return trace && trace->count == 1 && trace->tick == 51 && trace->delta == 100 &&"
                      "trace->records == expected.records && visible();",
                      "return observed() && !arrival->step_one() && observed();")
        self.assertTrue(source.endswith(compact("return observed() && !arrival->step_one() && observed();")))

    def test_same_owners_fresh_handles_and_exact_single_tick_observation(self):
        self.assertEqual(body(self.source, "inline bool clean("), compact("""
            return state.scheduled == tick && state.begun == tick && state.completed == tick && state.duration == 100 &&
                !state.outstanding && !state.remainder && !state.paused && state.started == workers &&
                !state.joined && state.completion_attached == attached;
        """))
        self.rejects(self.exercise, self.assert_live_observation, (
            ("before.same_owners(state) &&", ""),
            ("clean(state, workers, expected.tick, false)", "clean(state, workers, expected.tick, true)"),
            (f"arrival->capture() == expected && {LINEAGE}", "arrival->capture() == expected"),
            ("actor.epoch == published ||", ""),
            ("original->handle, live->handle", "original->handle"),
            ("arrival->alive(old)", "false"),
            ("{140,actor,f::original,f::disabled}", "{140,actor,f::original}"),
            ("|| arrival->observation() || !visible()", "|| !visible()"),
            ("destination.reset();", "destination.reset(); Scheduler extra(workers);"),
            ("destination.reset();", "destination.reset(); return true;"),
            ("if (!arrival->step_one()) { return false; }", "if (!arrival->step_one()) { return visible(); }"),
            ("expected.tick = 51;", "expected.tick = 52;"),
            ("trace->count == 1", "trace->count >= 1"),
            ("trace->delta == 100", "trace->delta == 50"),
            ("trace->records == expected.records && visible()", "visible()"),
            ("return observed() && !arrival->step_one() && observed();", "return observed();"),
            ("expected.tick = 51;", "arrival->step_one(); expected.tick = 51;"),
        ))

    def assert_stale_refusals(self, source):
        require_order(source,
                      "const auto revision = destination->revision();",
                      "changed[1].local = {0,0,17};",
                      "destination->commit(revision, {Property{local,std::nullopt,changed[1].local}}) &&"
                      "destination->revision() != revision && destination->current().activation_snapshot() == changed",
                      "destination->undo(destination->revision()) && destination->revision() != revision &&"
                      "destination->current().activation_snapshot() == expected.records",
                      "if (scenario == Scenario::EditBeforeTake)",
                      "return trip->ticket() == published && !trip->resolve(published) && trip->capture() == expected &&"
                      "refused(published, donor->types);",
                      "return edit() && stale() && undo() && stale();",
                      f"auto arrival = {HANDOFF};",
                      "if (scenario == Scenario::EditBeforeStep)",
                      "const auto ready = arrival->state();",
                      "return !arrival->step_one() && arrival->state() == ready && !arrival->observation() &&"
                      "!arrival->actor() && !arrival->capture() && !arrival->alive(actor) &&"
                      f"arrival->find(140) == Handle{{}} && arrival->rows(41).empty() && {LINEAGE};",
                      "return edit() && blocked() && undo() && blocked();",
                      "destination.reset();")

    def test_destination_edit_and_undo_refuse_take_and_step_independently(self):
        self.rejects(self.exercise, self.assert_stale_refusals, (
            ("changed[1].local = {0,0,17};", "changed[1].local = {0,0,9};"),
            ("&& !trip->resolve(published) && trip->capture() == expected", "&& trip->capture() == expected"),
            ("return edit() && stale() && undo() && stale();", "return edit() && undo() && stale();"),
            ("return edit() && stale() && undo() && stale();", "return edit() && stale() && undo();"),
            ("scenario == Scenario::EditBeforeStep", "scenario == Scenario::EditBeforeTake"),
            ("arrival->state() == ready && !arrival->observation()", "arrival->state() == ready"),
            ("!arrival->actor() && !arrival->capture() &&", ""),
            ("return edit() && blocked() && undo() && blocked();", "return edit() && blocked() && undo();"),
        ))


if __name__ == "__main__":
    unittest.main()
