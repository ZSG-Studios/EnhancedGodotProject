"""Portable source controls for configured-empty tagged cell recovery."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cell_tag_empty_cases.h"


class CellTagEmptyCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_donor_retains_an_engaged_empty_snapshot_after_qualified_departure(self):
        def check(source):
            self.assertTrue(body(source, "inline bool recover()").startswith(compact("""
                TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                if (!clock || !types.freeze()) { return false; }
                const Draft draft(fixture_scene(), west_root);
                LevelTransition donor(types, *clock);
                const auto launch = donor.prepare_tagged(draft, { west, east }, RuntimeTags{});
                if (!launch || !donor.publish(launch)) { return false; }
                const auto complete = donor.capture();
                if (!complete || complete->tags != TagSnapshot{} || !donor.deactivate_for_resume_with_tags(east)) {
                    return false;
                }
                const auto dormant = donor.capture();
                const auto proof = donor.capture_resume();
                if (!proof || !dormant || dormant->tags != TagSnapshot{} || dormant == complete) { return false; }
            """)))

        self.assert_controls(check,
                             ("donor.prepare_tagged(draft, { west, east }, RuntimeTags{})", "donor.prepare(draft, { west, east })"),
                             ("RuntimeTags{}", "RuntimeTags{ TagPolicy{ {}, 4 }, {} }"),
                             ("complete->tags != TagSnapshot{}", "false"),
                             ("donor.deactivate_for_resume_with_tags(east)", "donor.cells()->deactivate(east)"),
                             ("const auto dormant = donor.capture();", "const auto dormant = complete;"),
                             ("dormant->tags != TagSnapshot{}", "dormant->tags.has_value()"),
                             ("|| dormant == complete", ""),
                             ("const auto proof = donor.capture_resume();", "const auto proof = donor.capture();"))

    def test_hidden_receiver_refuses_bare_restore_then_publishes_zero_capacity_in_fresh_epoch(self):
        def check(source):
            require_order(body(source, "inline bool recover()"), """
                LevelTransition receiver(types, *clock);
                if (receiver.prepare_resume(*proof) || !cell_resume_cases::hidden(receiver) || receiver.tags()) {
                    return false;
                }
                const auto epoch = receiver.prepare_resume_tagged(*proof, TagPolicy{});
                if (!epoch || epoch == launch || !cell_resume_cases::hidden(receiver) || receiver.tags() || !receiver.publish(epoch)) {
                    return false;
                }
                auto *world = receiver.world();
                auto *cells = receiver.cells();
                const auto *tags = receiver.tags();
                if (!world || world->epoch() != epoch || !cells || cells->active(east) || !tags ||
                        tags->capacity() || tags->size() || receiver.capture() != dormant) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ("receiver.prepare_resume(*proof) || ", ""),
                             ("!cell_resume_cases::hidden(receiver) || receiver.tags())", "receiver.tags())"),
                             ("receiver.prepare_resume_tagged(*proof, TagPolicy{})", "receiver.prepare_resume_tagged(*proof, TagPolicy{ {}, 4 })"),
                             ("epoch == launch || ", ""),
                             ("!receiver.publish(epoch)", "false"),
                             ("world->epoch() != epoch || ", ""),
                             ("tags->capacity() || tags->size()", "tags->size()"),
                             ("receiver.capture() != dormant) {\n\t\treturn false;\n\t}\n\tconst Observation", "false) {\n\t\treturn false;\n\t}\n\tconst Observation"))

    def test_raw_activator_preserves_ticket_and_tagged_retry_restores_complete_checkpoint(self):
        def check(source):
            self.assertTrue(body(source, "inline bool recover()").endswith(compact("""
                const Observation before(*world);
                const auto survivor = world->find(west_child);
                const auto revision = tags->revision();
                const auto ticket = cells->prepare(east);
                if (!ticket || cells->activate(ticket) || receiver.world() != world || receiver.cells() != cells ||
                        receiver.tags() != tags || cells->active(east) || !before.matches(*world) ||
                        tags->revision() != revision || receiver.capture() != dormant) {
                    return false;
                }
                return receiver.activate_for_resume_with_tags(epoch, east, ticket) && receiver.world() == world &&
                       receiver.cells() == cells && receiver.tags() == tags && world->epoch() == epoch &&
                       world->find(west_child) == survivor && owns(*cells, east_child, east_root, east) &&
                       !tags->size() && tags->revision() == revision && receiver.capture() == complete &&
                       !cells->deactivate(east) && receiver.capture_resume().has_value();
            """)))
            self.assertEqual(body(source, "inline bool run_cell_tag_empty_cases()"),
                             compact("return egp::native_world_test::cell_tag_empty_cases::recover();"))

        self.assert_controls(check,
                             ("cells->activate(ticket) || ", ""),
                             ("!before.matches(*world) ||", ""),
                             ("tags->revision() != revision || ", ""),
                             ("activate_for_resume_with_tags(epoch, east, ticket)", "activate_for_resume_with_tags(epoch, east, cells->prepare(east))"),
                             ("&& receiver.tags() == tags", ""),
                             ("world->find(west_child) == survivor && ", ""),
                             ("receiver.capture() == complete", "receiver.capture().has_value()"),
                             ("!cells->deactivate(east) && ", ""),
                             ("receiver.capture_resume().has_value()", "true"),
                             ("return egp::native_world_test::cell_tag_empty_cases::recover();", "return true;"))


if __name__ == "__main__":
    unittest.main()
