"""Source controls for the scoped persistent-transfer abandonment fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = Path(__file__).resolve().parents[1] / "native_world/transfer_abandon_cases.h"
CASE = "inline bool abandon_pending_transfer()"
FIRST_TICKET = "PersistentTransfer::Ticket abandoned = 0;"
NEXT_ROOT = "Handle published_root;"


def check_fixture(text):
    source = compact(text)
    run = body(source, CASE)
    require_order(
        run,
        "LevelTransition levels(types, clock);",
        "auto source = f::make_history(f::Layout::Donor);",
        "auto destination = f::make_history(f::Layout::Destination);",
        "AuthoringPublisher publisher(*source, levels);",
        "const auto donor = f::publish_donor(publisher, *source, levels);",
        "const auto original = publisher.resolve(*source, levels, donor->ticket);",
        """
        const auto events = levels.world()->events();
        const auto unchanged = [&]() {
            return f::unchanged(*donor, publisher, *source, levels) &&
                    levels.world()->events() == events && observe_authoring_availability(*original, from.root) &&
                    !observe_authoring_availability(*original, target->root);
        };
        """,
        FIRST_TICKET + "{",
        """
        }
        if (!check(unchanged() && !levels.publish(abandoned) && !levels.cancel(abandoned) && unchanged(),
                "scope exit must release the ticket without disturbing the donor")) {
            return false;
        }
        PersistentTransfer::Ticket committed = 0;
        WorldCheckpoint carried;
        std::vector<Event> published_events;
        Handle published_root;
        {
        """,
        """
        }
        if (levels.publish(abandoned) || levels.cancel(abandoned)) {
            return false;
        }
        const auto *world = levels.world();
        return check(world && world->epoch() == committed && levels.instance() == f::destination &&
                    world->alive(published_root) && world->find(target->root.id) == published_root &&
                    world->events() == published_events && levels.capture() == carried &&
                    !publisher.resolve(*source, levels, donor->ticket) &&
                    !observe_authoring_availability(*original, from.root) &&
                    !observe_authoring_availability(*original, target->root),
            "committed state outlives its wrapper without reviving the same-ID donor receipt");
        """,
    )
    # Exact scopes distinguish destructor cleanup from an explicit cancel or
    # from verifying the replacement while its wrapper is still in scope.
    if body(run, FIRST_TICKET) != compact("""
        PersistentTransfer first(publisher, *source, *destination, levels);
        abandoned = first.prepare(donor->ticket, selection, { f::cell });
        if (!check(abandoned && abandoned != donor->ticket && !first.resolve(abandoned) &&
                        !first.prepare(donor->ticket, selection, { f::cell }) && unchanged(),
                "pending destination stays hidden and excludes a second preparation")) {
            return false;
        }
    """):
        raise AssertionError("first owner must abandon its prepared ticket through scope exit alone")

    if body(run, NEXT_ROOT) != compact("""
        PersistentTransfer next(publisher, *source, *destination, levels);
        committed = next.prepare(donor->ticket, selection, { f::cell });
        if (!check(committed && committed != abandoned && committed != donor->ticket &&
                        !next.resolve(committed) && !next.resolve(abandoned) &&
                        !next.cancel(abandoned) && !next.publish(abandoned) && unchanged() &&
                        next.publish(committed) && !next.resolve(abandoned),
                "old ticket cannot consume or resolve the replacement")) {
            return false;
        }
        const auto live = next.resolve(committed);
        const auto image = levels.capture();
        if (!check(live && image && f::replaced(*donor, *live, *target, f::Payload::Carried),
                "fresh owner publishes the selected tree and retires donor handles")) {
            return false;
        }
        carried = *image;
        published_events = levels.world()->events();
        published_root = levels.world()->find(target->root.id);
    """):
        raise AssertionError("second owner must publish a fresh ticket and capture its live state before scope exit")

    wrapper = body(source, "inline bool run_transfer_abandon_cases()")
    if wrapper != compact("return egp::native_world_test::transfer_abandon_cases::abandon_pending_transfer();"):
        raise AssertionError("wrapper must propagate the abandonment fixture result")


class TransferAbandonCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = HEADER.read_text(encoding="utf-8")

    def assert_rejects(self, mutations):
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                self.assertEqual(self.source.count(old), 1, "mutation anchor must be unique")
                self.assertNotEqual(old, new)
                with self.assertRaises(AssertionError):
                    check_fixture(self.source.replace(old, new, 1))

    def test_live_fixture(self):
        check_fixture(self.source)

    def test_pending_owner_must_exit_without_explicit_cleanup(self):
        end_comment = "// Only destruction can release this pending destination."
        self.assert_rejects((
            (end_comment, "first.cancel(abandoned);"),
            (end_comment, "levels.cancel(abandoned);"),
            (end_comment, "first.publish(abandoned);"),
            ("!first.resolve(abandoned)", "true"),
            ("!first.prepare(donor->ticket, selection, { f::cell })", "true"),
            ("unchanged() && !levels.publish(abandoned) && !levels.cancel(abandoned) && unchanged()",
             "!levels.publish(abandoned) && !levels.cancel(abandoned)"),
            ("const auto events = levels.world()->events();", "const auto events = std::vector<Event>{};"),
            ("levels.world()->events() == events", "true"),
        ))

    def test_replacement_requires_fresh_ticket_and_successful_publication(self):
        self.assert_rejects((
            ("committed != abandoned", "true"),
            ("committed != donor->ticket", "true"),
            ("!next.cancel(abandoned)", "!next.cancel(committed)"),
            ("!next.publish(abandoned)", "true"),
            ("next.publish(committed)", "next.publish(abandoned)"),
            ("f::Payload::Carried", "f::Payload::Defaults"),
            ("carried = *image;", "carried = WorldCheckpoint{};"),
        ))

    def test_committed_state_is_checked_after_second_owner_exits(self):
        self.assert_rejects((
            ("{\n\t\tPersistentTransfer next(publisher, *source, *destination, levels);",
             "PersistentTransfer next(publisher, *source, *destination, levels);\n\t{"),
            ("if (levels.publish(abandoned) || levels.cancel(abandoned))", "if (levels.publish(abandoned))"),
            ("world->epoch() == committed", "world->epoch() == abandoned"),
            ("world->alive(published_root)", "true"),
            ("world->events() == published_events", "true"),
            ("levels.capture() == carried", "true"),
            ("!publisher.resolve(*source, levels, donor->ticket)", "true"),
            ("return egp::native_world_test::transfer_abandon_cases::abandon_pending_transfer();", "return true;"),
        ))


if __name__ == "__main__":
    unittest.main()
