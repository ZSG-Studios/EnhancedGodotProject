"""Portable source controls for exclusive completion of wrapped Transition tickets."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "transition_owner_cases.h"


class TransitionOwnerCaseTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                mutated = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutated, source)
                with self.assertRaises(AssertionError):
                    verify(mutated)

    def test_direct_route_and_publisher_ownership_use_real_issued_tickets(self):
        def verify(source):
            require_order(
                body(source, "inline bool exclusive_completion()"),
                "AuthoringPublisher publisher(*source, levels); AuthoringPublisher peer(*source, levels);",
                """const auto cancelled = levels.prepare(source->current(), { f::cell });
                if (!check(cancelled && !publisher.cancel(cancelled) && !publisher.publish(cancelled) &&
                           levels.cancel(cancelled) && !levels.publish(cancelled) && !levels.world(),
                           "direct cancellation must release the candidate")) { return false; }""",
                """const auto direct = levels.prepare(source->current(), { f::cell });
                if (!check(direct && direct != cancelled && !peer.publish(direct) && !peer.cancel(direct) &&
                           levels.publish(direct) && !levels.publish(direct) && levels.world() &&
                           levels.world()->epoch() == direct &&
                           levels.world()->snapshot() == f::expected_rows(f::Layout::Donor),
                           "ordinary retry must publish once")) { return false; }""",
                """const auto previous = levels.capture();
                const auto old_root = levels.world()->find(f::root_id);
                const auto direct_visible = [&] {
                    return previous && levels.world() && levels.world()->epoch() == direct &&
                           levels.world()->alive(old_root) && levels.capture() == previous;
                };""",
                """LevelTransition::Ticket abandoned = 0;
                {
                    AuthoringPublisher temporary(*source, levels);
                    abandoned = temporary.prepare({ f::cell });
                    if (!check(abandoned && !levels.cancel(abandoned) && !levels.publish(abandoned) &&
                               !publisher.prepare({ f::cell }) && direct_visible(),
                               "direct completion cannot consume a live publisher ticket")) { return false; }
                }
                if (!check(!levels.publish(abandoned) && !levels.cancel(abandoned) && direct_visible(),
                           "publisher destruction must leave the direct level intact")) { return false; }""",
                """const auto issued = publisher.prepare({ f::cell });
                if (!check(issued && issued != abandoned && !publisher.cancel(abandoned) &&
                           !publisher.publish(abandoned) && !levels.publish(issued) && !levels.cancel(issued) &&
                           !peer.publish(issued) && !peer.cancel(issued) &&
                           !levels.prepare(destination->current(), { f::cell }) &&
                           !publisher.resolve(*source, levels, issued) && direct_visible() &&
                           publisher.publish(issued) && !publisher.publish(issued) &&
                           publisher.resolve(*source, levels, issued) && !peer.resolve(*source, levels, issued) &&
                           !levels.world()->alive(old_root),
                           "only the originating publisher can install the fresh level")) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("&& levels.cancel(cancelled)", ""),
            ("levels.publish(direct) && !levels.publish(direct)", "levels.publish(direct)"),
            ("&& levels.capture() == previous", ""),
            ("abandoned && !levels.cancel(abandoned)", "abandoned && !levels.cancel(0)"),
            ("!levels.cancel(abandoned) && !levels.publish(abandoned)", "!levels.cancel(abandoned)"),
            ("&& !publisher.prepare({ f::cell })", ""),
            ("issued && issued != abandoned", "issued"),
            ("!levels.publish(issued) && !levels.cancel(issued)", "!levels.publish(abandoned) && !levels.cancel(issued)"),
            ("!levels.cancel(issued) && !peer.publish(issued)", "!peer.publish(issued)"),
            ("&& !peer.cancel(issued)", ""),
            ("publisher.publish(issued) && !publisher.publish(issued)", "publisher.publish(issued)"),
            ("&& !peer.resolve(*source, levels, issued)", ""),
            ("!levels.world()->alive(old_root)", "levels.world()->alive(old_root)"),
        )

    def test_transfer_guard_rejects_same_number_on_all_wrong_routes(self):
        def verify(source):
            require_order(
                body(source, "inline bool exclusive_completion()"),
                "PersistentTransfer transfer(publisher, *source, *destination, levels);",
                "AuthoringPublisher competing(*destination, levels);",
                """const auto protected_ticket = [&](LevelTransition::Ticket ticket) {
                    return ticket && !levels.publish(ticket) && !levels.cancel(ticket) &&
                           !competing.publish(ticket) && !competing.cancel(ticket) &&
                           !competing.prepare({ f::cell }) &&
                           !levels.prepare(destination->current(), { f::cell }) && !transfer.resolve(ticket);
                };""",
            )

        self.check_mutations(
            verify,
            ("!levels.publish(ticket)", "!levels.publish(ticket + 1)"),
            ("!levels.cancel(ticket)", "!levels.cancel(0)"),
            ("&& !competing.publish(ticket)", ""),
            ("&& !competing.cancel(ticket)", ""),
            ("&& !competing.prepare({ f::cell })", ""),
            ("&& !transfer.resolve(ticket)", ""),
        )

    def test_donor_drift_and_destination_undo_refuse_without_visible_change(self):
        def verify(source):
            require_order(
                body(source, "inline bool exclusive_completion()"),
                "const auto donor = f::publish_donor(publisher, *source, levels);",
                """const auto events = levels.world()->events();
                const auto intact = [&] {
                    return f::unchanged(*donor, publisher, *source, levels) && levels.world()->events() == events;
                };""",
                """const auto drift = transfer.prepare(donor->ticket, selection, { f::cell });
                const auto left = levels.world()->find(f::left_id);
                if (!drift || levels.components()->set_enabled(left, f::marker.id, false) != SwitchResult::Changed) {
                    return false;
                }
                const auto edited = levels.capture();
                if (!check(edited && *edited != donor->checkpoint && protected_ticket(drift) &&
                           !transfer.publish(drift) && !transfer.cancel(drift) && levels.capture() == edited &&
                           levels.world()->alive(left) &&
                           levels.components()->set_enabled(left, f::marker.id, true) == SwitchResult::Changed &&
                           intact(), "direct publication cannot bypass the donor check")) { return false; }""",
                """const auto stale = transfer.prepare(donor->ticket, selection, { f::cell });
                const auto revision = destination->revision();
                const auto pin = destination->current().scene().entry;
                if (!check(stale && stale != drift && destination->commit(revision, { Rename{ pin, Object{ 1 }, "Pending" } }) &&
                           destination->undo(destination->revision()) && destination->revision() == revision + 2 &&
                           destination->current().scene().entry.revision == pin.revision && protected_ticket(stale) &&
                           !transfer.publish(stale) && !transfer.resolve(stale) && intact(),
                           "direct publication cannot bypass the destination cursor after undo")) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("&& levels.world()->events() == events", ""),
            ("set_enabled(left, f::marker.id, false)", "set_enabled(left, f::marker.id, true)"),
            ("&& *edited != donor->checkpoint", ""),
            ("protected_ticket(drift)", "protected_ticket(drift + 1)"),
            ("&& !transfer.publish(drift)", ""),
            ("&& !transfer.cancel(drift)", ""),
            ("&& levels.capture() == edited", ""),
            ("&& levels.world()->alive(left)", ""),
            ("&& destination->undo(destination->revision())", ""),
            ("destination->revision() == revision + 2", "destination->revision() >= revision"),
            ("&& protected_ticket(stale)", ""),
            ("&& !transfer.publish(stale)", ""),
            ("&& !transfer.resolve(stale) && intact()", "&& !transfer.resolve(stale)"),
        )

    def test_fresh_transfer_publishes_once_and_wrapper_propagates_failure(self):
        def verify(source):
            require_order(
                body(source, "inline bool exclusive_completion()"),
                """const auto fresh = transfer.prepare(donor->ticket, selection, { f::cell });
                if (!check(fresh != stale && protected_ticket(fresh) && intact() &&
                           transfer.publish(fresh) && !transfer.publish(fresh) && !transfer.cancel(fresh) &&
                           !publisher.resolve(*source, levels, donor->ticket),
                           "wrong routes must leave the original transfer publishable exactly once")) { return false; }""",
                """const auto live = transfer.resolve(fresh);
                return check(live && live->ticket == fresh && f::replaced(*donor, *live, *target, f::Payload::Carried) &&
                             clock.begun() == 0 && clock.completed() == 0,
                             "fresh transfer must carry the live payload without advancing time");""",
            )
            self.assertEqual(body(source, "inline bool run_transition_owner_cases()"), compact(
                "return egp::native_world_test::transition_owner_cases::exclusive_completion();"))

        self.check_mutations(
            verify,
            ("const auto fresh = transfer.prepare(donor->ticket, selection, { f::cell });", "const auto fresh = stale;"),
            ("protected_ticket(fresh) && intact()", "protected_ticket(stale) && intact()"),
            ("transfer.publish(fresh) && !transfer.publish(fresh)", "transfer.publish(fresh)"),
            ("&& !transfer.cancel(fresh)", ""),
            ("!publisher.resolve(*source, levels, donor->ticket)", "true"),
            ("live->ticket == fresh", "live->ticket == stale"),
            ("f::Payload::Carried", "f::Payload::Defaults"),
            ("&& clock.completed() == 0", ""),
            ("return egp::native_world_test::transition_owner_cases::exclusive_completion();", "return true;"),
        )


if __name__ == "__main__":
    unittest.main()
