"""Source controls for local-player binding fixture and References result propagation."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"


class PlayerBindingCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact((FIXTURES / "player_binding_cases.h").read_text(encoding="utf-8"))
        cls.driver = compact((FIXTURES / "references.cpp").read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *mutations):
        verify(source)
        for old, new in mutations:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(new), 1))

    def test_binding_checks_exact_owner_local_record_and_actor(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_player_binding_cases()"), compact(
                "return egp::native_world_test::player_binding_cases::local_player_handoff();"))
            case = body(source, "inline bool local_player_handoff()")
            self.assertNotIn("returntrue;", case)
            require_order(case,
                          "AuthoringPublisher publisher(*from, levels); AuthoringPublisher other(*from, levels);",
                          "const auto donor = f::publish_donor(publisher, *from, levels);",
                          "const auto departure = source->nodes[1]; const auto arrival = target->nodes[1];",
                          "LocalPlayerRecord initial{ 501, -37 };",
                          "return PlayerTravel::bind(initial, owner, host, *to, levels, donor->ticket, role);",
                          "if (!check(!bind(other, *from, departure) && !bind(publisher, *foreign, departure) && "
                          "!bind(publisher, *from, sibling) && "
                          "!PlayerTravel::bind({ 0, -37 }, publisher, *from, *to, levels, donor->ticket, departure), "
                          '"reject wrong publisher, lookalike History, sibling path and zero local key")) { return false; }',
                          "auto travel = bind(publisher, *from, departure); initial = {}; if (!travel) { return false; }",
                          "return key == 501 && value == -37;",
                          "const auto key = arrived ? f::right(f::destination) : f::left(f::source);",
                          "const StableId id = arrived ? 120 : 70;",
                          "world->epoch() == ticket && stable(travel->record()) && stable(actor->player) && "
                          "actor->id == id && actor->handle == world->find(id) && world->alive(actor->handle)",
                          "world->parent(actor->handle) == world->find(arrived ? 140 : 40) && "
                          "!(key < actor->role.key) && !(actor->role.key < key)",
                          'actor->role.identity == "traveller_actor" && actor->role.role == SceneNodeRole::behavior_player',
                          'actor->role.behavior_tree->value == (arrived ? "arrival" : "departure")',
                          'actor->task.value == (arrived ? "arrive_task" : "depart_task")',
                          "store->find(actor->handle, f::marker.id) == ComponentValue{ StableId{ 212 } }",
                          "store->activation(actor->handle, f::marker.id) == ComponentSwitch{ true }")

        self.check_mutations(
            self.fixture, verify,
            ("return egp::native_world_test::player_binding_cases::local_player_handoff();", "return true;"),
            ("AuthoringPublisher publisher(*from, levels);", "return true; AuthoringPublisher publisher(*from, levels);"),
            ("!bind(other, *from, departure)", "bind(other, *from, departure)"),
            ("!bind(publisher, *foreign, departure) &&", ""),
            ("initial = {};", ""),
            ("key == 501 && value == -37", "key == 501 && value == 37"),
            (" && stable(actor->player)", ""),
            ("arrived ? f::right(f::destination) : f::left(f::source)",
             "arrived ? f::left(f::destination) : f::left(f::source)"),
            ("actor->id == id", "actor->id != id"),
            ('arrived ? "arrive_task" : "depart_task"', 'arrived ? "depart_task" : "arrive_task"'),
        )

    def test_hidden_owner_refusals_and_cancel_leave_donor_intact(self):
        def verify(source):
            require_order(body(source, "inline bool local_player_handoff()"),
                          "return !travel->resolve(ticket) && actor_matches(donor->ticket, false) && "
                          "f::unchanged(*donor, publisher, *from, levels) && levels.world()->events() == events && "
                          "levels.world()->find(120) == Handle{} && levels.world()->find(140) == Handle{} && "
                          "levels.world()->find(170) == Handle{};",
                          "if (!check(hidden(0) && !travel->prepare(same_path, arrival, { f::cell }) && "
                          "!travel->prepare(mapping, wrong_tree, { f::cell }) && hidden(0), "
                          '"require the explicit cross-placement pair and destination tree")) { return false; }',
                          "const auto cancelled = travel->prepare(mapping, arrival, { f::cell });",
                          "if (!check(cancelled && hidden(cancelled) && !travel->cancel(donor->ticket) && "
                          "!travel->publish(donor->ticket) && !levels.publish(cancelled) && !levels.cancel(cancelled) && "
                          "hidden(cancelled) && travel->cancel(cancelled) && !travel->publish(cancelled) && hidden(cancelled), "
                          '"only the preparing owner can release the hidden actor")) { return false; }',
                          'to->commit(revision, { Rename{ pin, Object{ 1 }, "Binding probe" } }) && '
                          "to->undo(to->revision()) && to->revision() == revision + 2 && "
                          "!travel->publish(stale) && !travel->cancel(stale) && hidden(stale)")

        self.check_mutations(
            self.fixture, verify,
            (" && f::unchanged(*donor, publisher, *from, levels)", ""),
            ("!travel->prepare(same_path, arrival, { f::cell })", "!travel->prepare(mapping, arrival, { f::cell })"),
            ("!levels.publish(cancelled) &&", ""),
            ("!levels.cancel(cancelled)", "levels.cancel(cancelled)"),
            ("hidden(cancelled) && travel->cancel(cancelled)", "hidden(cancelled)"),
            ("to->undo(to->revision()) &&", ""),
            ("!travel->publish(stale) && !travel->cancel(stale)", "travel->publish(stale) && !travel->cancel(stale)"),
        )

    def test_publication_precedes_arrival_and_retires_old_actor(self):
        def verify(source):
            require_order(body(source, "inline bool local_player_handoff()"),
                          "const auto old = levels.world()->find(70);",
                          "const auto ticket = travel->prepare(mapping, arrival, { f::cell });",
                          "if (!check(ticket && ticket != cancelled && ticket != stale && hidden(ticket) && "
                          "!travel->cancel(cancelled) && !travel->publish(stale) && hidden(ticket) && "
                          "travel->publish(ticket) && actor_matches(ticket, true) && "
                          "clock.begun() == 0 && clock.completed() == 0 && levels.instance() == f::destination && "
                          "!levels.world()->alive(old) && !publisher.resolve(*from, levels, donor->ticket) && "
                          "!travel->resolve(donor->ticket) && !travel->resolve(cancelled) && !travel->resolve(stale), "
                          '"one barrier must replace the actor and preserve only the local player record")) { return false; }',
                          "return check(!travel->publish(ticket) && !travel->cancel(ticket) && "
                          "!travel->prepare(mapping, arrival, { f::cell }) && actor_matches(ticket, true), "
                          '"completed owner remains bound to exactly one arrival");')

        self.check_mutations(
            self.fixture, verify,
            ("travel->publish(ticket) && actor_matches(ticket, true)",
             "actor_matches(ticket, true) && travel->publish(ticket)"),
            ("travel->publish(ticket) && actor_matches(ticket, true)", "!travel->publish(ticket) && actor_matches(ticket, true)"),
            ("clock.begun() == 0 && clock.completed() == 0", "clock.completed() == 0"),
            ("!levels.world()->alive(old) &&", ""),
            ("!publisher.resolve(*from, levels, donor->ticket) &&", ""),
            ("!travel->resolve(cancelled) && !travel->resolve(stale)", "!travel->resolve(cancelled)"),
            ("return check(!travel->publish(ticket) && !travel->cancel(ticket)", "return check(!travel->cancel(ticket)"),
        )

    def test_distinct_peer_observes_donor_after_abandoned_owner_exits(self):
        def verify(source):
            case = body(source, "inline bool local_player_handoff()")
            self.assertIn(compact("""
                const auto events = levels.world()->events();
                const auto old = levels.world()->find(70);
                auto peer = PlayerTravel::bind({ 502, -38 }, publisher, *from, *to, levels, donor->ticket, departure);
                const auto peer_on_donor = [&] {
                    const auto actor = peer->resolve(donor->ticket);
                    return f::unchanged(*donor, publisher, *from, levels) && levels.world()->events() == events &&
                        actor && actor->player.key == 502 && actor->player.value == -38 &&
                        actor->id == 70 && actor->handle == old && levels.world()->alive(old);
                };
                if (!check(peer && peer_on_donor(), "bind a second owner to the live donor receipt")) {
                    return false;
                }
                PlayerTravel::Ticket abandoned = 0;
                {
                    auto first = bind(publisher, *from, departure);
                    if (!first) { return false; }
                    abandoned = first->prepare(mapping, arrival, { f::cell });
                    if (!check(abandoned && !first->resolve(abandoned) && !peer->resolve(abandoned) &&
                                !peer->prepare(mapping, arrival, { f::cell }) && peer_on_donor(),
                            "leave a real pending replacement to the preparing owner's destructor")) {
                        return false;
                    }
                }
                if (!check(!levels.publish(abandoned) && !levels.cancel(abandoned) && peer_on_donor(),
                        "abandonment preserves the original actor and journal")) {
                    return false;
                }
                auto travel = bind(publisher, *from, departure);
            """), case)

        self.check_mutations(
            self.fixture, verify,
            ("PlayerTravel::bind({ 502, -38 }, publisher, *from, *to, levels, donor->ticket, departure)",
             "PlayerTravel::bind({ 501, -37 }, publisher, *from, *to, levels, donor->ticket, departure)"),
            ("peer->resolve(donor->ticket);", "peer->resolve(0);"),
            ("actor->handle == old", "actor->handle.slot == old.slot"),
            ("actor->player.key == 502 && actor->player.value == -38", "actor->player.key == 502"),
            ("!peer->prepare(mapping, arrival, { f::cell }) && peer_on_donor()", "peer_on_donor()"),
            ("PlayerTravel::Ticket abandoned = 0; {", "PlayerTravel::Ticket abandoned = 0;"),
            ("} if (!check(!levels.publish(abandoned)", "first->cancel(abandoned); } if (!check(!levels.publish(abandoned)"),
            ("!levels.publish(abandoned) && !levels.cancel(abandoned)", "!levels.publish(abandoned)"),
            ("auto travel = bind(publisher, *from, departure);",
             "return peer_on_donor(); auto travel = bind(publisher, *from, departure);"),
        )

    def test_peer_cannot_consume_fresh_ticket_and_cannot_resolve_arrival(self):
        def verify(source):
            case = body(source, "inline bool local_player_handoff()")
            require_order(case,
                          "const auto cancelled = travel->prepare(mapping, arrival, { f::cell });",
                          "cancelled && cancelled != abandoned && hidden(abandoned) && "
                          "!travel->publish(abandoned) && !travel->cancel(abandoned) && "
                          "!peer->publish(cancelled) && !peer->cancel(cancelled) && "
                          "!peer->resolve(cancelled) && peer_on_donor()",
                          "travel->cancel(cancelled) && !travel->publish(cancelled) && hidden(cancelled)",
                          "const auto ticket = travel->prepare(mapping, arrival, { f::cell });")
            self.assertIn(compact("""
                if (!check(ticket && ticket != abandoned && stale != abandoned &&
                            !peer->cancel(ticket) && !peer->publish(ticket) && !peer->resolve(ticket) &&
                            peer_on_donor() && hidden(ticket) && levels.world()->find(70) == old,
                        "foreign completion leaves the original actor and pending publication intact")) {
                    return false;
                }
                if (!check(ticket && ticket != cancelled && ticket != stale && hidden(ticket) &&
                            !travel->cancel(cancelled) && !travel->publish(stale) && hidden(ticket) &&
                            travel->publish(ticket) && actor_matches(ticket, true)
            """), case)
            require_order(case,
                          "const auto image = levels.capture();",
                          "const Snapshot rows{ { 90, 0, { -6, 0, 0 } }, { 120, 140, { 0, 0, 5 } }, "
                          "{ 140, 0, { 12, 0, 0 } }, { 170, 140, { 0, 3, 0 } } };",
                          "const ComponentSnapshot carried{ "
                          "{ f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, "
                          "{ 170, StableId{ 303 }, ComponentSwitch{ false } } } }, "
                          "{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } }, };",
                          "image && image->records == rows && image->components == carried && image->retired_ids.empty() && "
                          "!image->tags && !peer->resolve(ticket) && !peer->resolve(donor->ticket) && !travel->resolve(abandoned)",
                          "for (const auto handle : donor->handles)",
                          '!levels.world()->alive(handle), "retire every donor handle including reused ID 90"',
                          "return check(!travel->publish(ticket)")

        self.check_mutations(
            self.fixture, verify,
            ("cancelled && cancelled != abandoned", "cancelled"),
            ("!peer->publish(cancelled)", "!peer->publish(abandoned)"),
            ("!peer->cancel(cancelled)", "!peer->cancel(donor->ticket)"),
            ("!peer->cancel(ticket) &&", ""),
            ("!peer->publish(ticket) &&", ""),
            ("if (!check(ticket && ticket != cancelled", "return peer_on_donor(); if (!check(ticket && ticket != cancelled"),
            ("{ 170, StableId{ 303 }, ComponentSwitch{ false } }", "{ 170, StableId{ 303 }, ComponentSwitch{ true } }"),
            ("{ 140, StableId{ 170 } }", "{ 140, StableId{ 120 } }"),
            ("!peer->resolve(ticket) && !peer->resolve(donor->ticket)", "!peer->resolve(ticket)"),
            ("for (const auto handle : donor->handles)", "for (const auto handle : { old })"),
        )

    def test_references_requires_a_distinct_thirteenth_player_binding_result(self):
        include = '#include "player_binding_cases.h"'
        call = 'const bool player_binding_passed = run_suite("player_binding", ::run_player_binding_cases);'
        link_call = (
            'const bool cell_link_authoring_passed = '
            'run_suite("cell_link_authoring", run_link_authoring);'
        )
        role_include = '#include "character_role_edit_cases.h"'
        role_call = (
            'const bool character_role_edit_passed = '
            'run_suite("character_role_edit", ::run_character_role_edit_cases);'
        )
        trip_children = ("character_trip", "character_trip_rejection", "character_trip_history")
        trip_includes = tuple(f'#include "{name}_cases.h"' for name in trip_children)
        arrival_children = (
            "character_arrival", "character_arrival_horizon",
            "character_arrival_marker", "character_arrival_marker_refusal",
        )
        arrival_includes = tuple(f'#include "{name}_cases.h"' for name in arrival_children)
        suites = (
            "authoring_reference", "authoring_selection", "authoring_availability", "prefab_reselection",
            "authoring_ancestry", "authoring_publication", "resume_publication", "edited_resume",
            "replacement_sibling", "persistent_transfer", "player_travel", "transition_owner", "player_binding",
            "player_return", "player_chain", "player_action", "cell_link_authoring", "character_role_edit",
        )

        def verify(source):
            self.assertEqual(source.count(compact(include)), 1)
            self.assertEqual(source.count(compact(role_include)), 1)
            require_order(source, '#include "timed_level_rejection_cases.h"', role_include,
                          *trip_includes, *arrival_includes, "int main()")
            for header in (*trip_includes, *arrival_includes):
                self.assertEqual(source.count(compact(header)), 1)
            main = body(source, "int main()")
            calls = re.findall(r'constbool(\w+)=run_suite\("([^"]+)",((?:::)?\w+)\);', main)
            expected = [
                (name, "run_link_authoring" if name == "cell_link_authoring" else f"::run_{name}_cases")
                for name in suites
            ]
            self.assertEqual([(name, wrapper) for _, name, wrapper in calls], expected)
            self.assertEqual(len({variable for variable, _, _ in calls}), len(suites))
            tail = "return" + "&&".join(variable for variable, _, _ in calls) + "?EXIT_SUCCESS:EXIT_FAILURE;"
            self.assertEqual(len(re.findall(r"(?:^|[;{}])return", main)), 1)
            declarations = "".join(
                f'constbool{variable}=run_suite("{name}",{wrapper});'
                for variable, name, wrapper in calls
            )
            self.assertEqual(main, declarations + tail)
            require_order(body(source, "bool run_suite("),
                          'std::cout << "native_world_references: " << name << ": "',
                          "(passed ? \"PASS\" : \"FAIL\")", "return passed;",
                          "catch (...) {", '": FAIL (unexpected exception)\\n";', "return false;")
            self.assertEqual(body(source, "bool run_link_authoring()"), compact("""
                bool passed = true;
                std::exception_ptr first_exception;
                bool (*const cases[])() = {
                    ::run_cell_link_authoring_cases,
                    ::run_cell_link_value_cases,
                    ::run_cell_link_barrier_cases,
                    ::run_cell_link_recovery_cases,
                    ::run_cell_link_cycle_cases,
                    ::run_cell_timer_contrast_cases,
                    ::run_timed_level_cases,
                    ::run_timed_level_rejection_cases,
                    ::run_character_trip_cases,
                    ::run_character_trip_rejection_cases,
                    ::run_character_trip_history_cases,
                    ::run_character_arrival_cases,
                    ::run_character_arrival_horizon_cases,
                    ::run_character_arrival_marker_cases,
                    ::run_character_arrival_marker_refusal_cases,
                };
                for (auto run_case : cases) {
                    try {
                        if (!run_case()) { passed = false; }
                    } catch (...) {
                        if (!first_exception) { first_exception = std::current_exception(); }
                    }
                }
                if (first_exception) { std::rethrow_exception(first_exception); }
                return passed;
            """))

        self.check_mutations(
            self.driver, verify,
            (include, ""),
            (call, ""),
            (call, call.replace("::run_player_binding_cases", "::run_player_travel_cases")),
            (" && player_binding_passed", ""),
            (link_call, ""),
            (link_call, link_call + link_call),
            (link_call, link_call.replace("run_link_authoring", "::run_cell_link_authoring_cases")),
            (call, call + call),
            (call, call.replace("player_binding_passed", "player_travel_passed")),
            ('const bool player_action_passed = run_suite("player_action", ::run_player_action_cases);' + link_call,
             link_call + 'const bool player_action_passed = run_suite("player_action", ::run_player_action_cases);'),
            ("::run_cell_link_recovery_cases,", ""),
            ("::run_cell_link_cycle_cases,", "::run_cell_link_cycle_cases, ::run_cell_link_cycle_cases,"),
            ("if (!run_case()) { passed = false; }", "if (!run_case()) { return false; }"),
            ("::run_timed_level_rejection_cases,", ""),
            ("std::rethrow_exception(first_exception);", ""),
            (" && cell_link_authoring_passed", ""),
            (link_call, link_call + "return EXIT_SUCCESS;"),
            (role_include, ""),
            (role_call, ""),
            (role_call, role_call.replace("::run_character_role_edit_cases", "run_link_authoring")),
            (link_call + role_call, role_call + link_call),
            (" && character_role_edit_passed", ""),
            (" ? EXIT_SUCCESS : EXIT_FAILURE", " ? EXIT_FAILURE : EXIT_SUCCESS"),
            (call, "return EXIT_SUCCESS;" + call),
            *((header, "") for header in trip_includes),
            *((f"::run_{name}_cases,", "") for name in trip_children),
            ("::run_character_trip_history_cases,", "::run_character_trip_rejection_cases,"),
            ("::run_character_trip_rejection_cases, ::run_character_trip_history_cases,",
             "::run_character_trip_history_cases, ::run_character_trip_rejection_cases,"),
            ("if (!run_case()) { passed = false; }",
             "if (!run_case() && run_case != ::run_character_trip_history_cases) { passed = false; }"),
            *((header, "") for header in arrival_includes),
            *((f"::run_{name}_cases,", "") for name in arrival_children),
            ("::run_character_arrival_horizon_cases,", "::run_character_arrival_cases,"),
            *(
                (f"::run_{first}_cases, ::run_{second}_cases,", f"::run_{second}_cases, ::run_{first}_cases,")
                for first, second in zip(arrival_children, arrival_children[1:])
            ),
            *(
                (f"::run_{name}_cases,", f"::run_{name}_cases, ::run_{name}_cases,")
                for name in arrival_children[2:]
            ),
            *(
                ("if (!run_case()) { passed = false; }",
                 f"if (!run_case() && run_case != ::run_{name}_cases) {{ passed = false; }}")
                for name in arrival_children[1:]
            ),
            ("if (!first_exception) { first_exception = std::current_exception(); }",
             "if (run_case == ::run_character_arrival_marker_refusal_cases) { return passed; } "
             "if (!first_exception) { first_exception = std::current_exception(); }"),
        )
