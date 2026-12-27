"""Portable source controls for the trusted tagged cell resume fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"


class CellTagResumeCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = (NATIVE / "cell_tag_resume_cases.h").read_text(encoding="utf-8")

    def assert_controls(self, check, mutations, *, source=None):
        source = self.fixture if source is None else source
        original = compact(source)
        check(original)
        for target, replacement in mutations:
            with self.subTest(mutation=target):
                self.assertEqual(source.count(target), 1)
                mutated = compact(source.replace(target, replacement, 1))
                self.assertNotEqual(mutated, original)
                with self.assertRaises(AssertionError):
                    check(mutated)

    def test_both_modes_and_empty_recovery_are_run_and_required(self):
        empty_header = '#include "cell_tag_empty_cases.h"'
        empty_call = "const bool empty = ::run_cell_tag_empty_cases();"
        scalar_call = "const bool with_scalar = cases::round_trip(true);"
        result = "return tags_only && with_scalar && empty;"

        def check(source):
            self.assertEqual(source.count(compact(empty_header)), 1)
            self.assertEqual(body(source, "inline bool run_cell_tag_resume_cases()"), compact("""
                namespace cases = egp::native_world_test::cell_tag_resume_cases;
                const bool tags_only = cases::round_trip(false);
                const bool with_scalar = cases::round_trip(true);
                const bool empty = ::run_cell_tag_empty_cases();
                return tags_only && with_scalar && empty;
            """))
            self.assertIn(compact("""
                if (scalar) {
                    image.components.front().rows.push_back({ east_child, StableId{92}, ComponentSwitch{false} });
                }
            """), body(source, "inline WorldCheckpoint expected("))

        self.assert_controls(check, (
            ("cases::round_trip(true)", "cases::round_trip(false)"),
            (result, "return tags_only;"),
            ("ComponentSwitch{ false } });", "ComponentSwitch{ true } });"),
            (empty_header, ""),
            (empty_header, f"{empty_header}\n{empty_header}"),
            (empty_call, ""),
            (empty_call, f"{empty_call}\n\t{empty_call}"),
            (empty_call, "const bool empty = with_scalar && ::run_cell_tag_empty_cases();"),
            (empty_call, "const bool empty = cases::round_trip(false);"),
            (scalar_call, "const bool with_scalar = tags_only && cases::round_trip(true);"),
            (f"{scalar_call}\n\t{empty_call}", f"{empty_call}\n\t{scalar_call}"),
            (result, "return with_scalar && empty;"),
            (result, "return tags_only && empty;"),
            (result, "return tags_only && with_scalar;"),
        ))

    def test_seed_refusals_preserve_the_published_store(self):
        def check(source):
            self.assertIn(compact("inline constexpr TagId a{51}, b{52}, c{53};"), source)
            require_order(body(source, "inline bool direct("), """
                const auto ticket = empty.prepare_tagged(draft, {east}, RuntimeTags{});
                if (!ticket || !empty.publish(ticket) || !empty.cells() || !empty.tags()) { return false; }
                const auto image = empty.capture();
                if (!image || image->tags != TagSnapshot{} || empty.cells()->deactivate(east) ||
                    empty.capture() != image || !empty.cells()->active(east)) { return false; }
            """, """
                const RuntimeTags initial{ {{a,b,c},4}, {{a,west_child},{a,east_root},{b,east_root},{c,east_child}} };
            """, """
                seeded.tags = TagSnapshot{ {a,{west_child,east_root}}, {b,{east_root}}, {c,{east_child}} };
                const auto prior = revisions(*tags);
                auto duplicate = initial;
                duplicate.seeds.back() = duplicate.seeds.front();
                auto excess = initial;
                excess.seeds.push_back({b,east_child});
                if (level.capture() != seeded || level.prepare_tagged(draft, {east,west}, duplicate, components) ||
                    level.prepare_tagged(draft, {east,west}, excess, components) || level.cells()->deactivate(east) ||
                    level.world() != &world || level.tags() != tags || revisions(*tags) != prior ||
                    level.capture() != seeded || !level.set_tag(child,c,false) || !level.set_tag(child,b,true) ||
                    level.capture() != expected(scalar,false,false)) { return false; }
            """)

        self.assert_controls(check, (
            ("a{ 51 }, b{ 52 }, c{ 53 }", "a{ 53 }, b{ 52 }, c{ 51 }"),
            ("image->tags != TagSnapshot{}", "false"),
            ("empty.cells()->deactivate(east)", "false"),
            ("{ c, east_child } } };", "{ b, east_child } } };"),
            ("duplicate.seeds.back() = duplicate.seeds.front();", ""),
            ("excess.seeds.push_back({ b, east_child });", ""),
            ("revisions(*tags) != prior", "false"),
        ))

    def test_dormant_capacity_and_proof_separate_direct_from_receiver(self):
        def check(source):
            require_order(body(source, "inline bool direct("), """
                const auto full = revisions(*tags);
                if (!level.deactivate_for_resume_with_tags(east, scalar ? &marker : nullptr) ||
                    level.world() != &world || level.tags() != tags || world.find(west_child) != survivor ||
                    world.alive(root) || world.alive(child) || level.capture() != expected(scalar,true,false)) {
                    return false;
                }
            """, """
                if (!proof || proof->tick() != 7 || reduced[0] != full[0]+3 || reduced[1] != full[1]+1 ||
                    reduced[2] != full[2]+2 || reduced[3] != full[3]) { return false; }
                saved.emplace(Saved{*proof,root,child,survivor});
                if (level.set_tag(survivor,c,true) || level.set_tag(child,b,false) ||
                    !level.set_tag(survivor,a,true) || revisions(*tags) != reduced ||
                    level.capture() != expected(scalar,true,false) || !level.set_tag(survivor,a,false) ||
                    !level.set_tag(survivor,c,true) || world.find(west_child) != survivor) { return false; }
                return reenter(level,*saved,scalar,true) && clock->begun() == 7 && clock->completed() == 7;
            """)
            require_order(body(source, "inline bool round_trip("), """
                if (!direct(scalar,saved) || !saved) { return false; }
            """, """
                LevelTransition receiver(types,*clock);
                if (receiver.prepare_resume(saved->proof) ||
                    receiver.prepare_resume_tagged(saved->proof,TagPolicy{{a,b,c},3}) ||
                    receiver.prepare_resume_tagged(saved->proof,TagPolicy{{a,b,TagId{54}},4}) ||
                    !base::hidden(receiver) || receiver.tags()) { return false; }
            """, """
                const auto ticket = receiver.prepare_resume_tagged(saved->proof,TagPolicy{{a,b,c},4});
                return ticket && ticket != saved->west_owner.epoch && base::hidden(receiver) && !receiver.tags() &&
                    receiver.publish(ticket) && receiver.world() && receiver.world()->epoch() == ticket &&
                    !receiver.world()->alive(saved->west_owner) && reenter(receiver,*saved,scalar,false) &&
                    clock->begun() == 7 && clock->completed() == 7;
            """)

        self.assert_controls(check, (
            ("reduced[0] != full[0] + 3", "reduced[0] != full[0] + 2"),
            ("if (level.set_tag(survivor, c, true) ||", "if (false ||"),
            ("level.set_tag(child, b, false) ||", "false ||"),
            ("!level.set_tag(survivor, a, false)", "false"),
            ("reenter(level, *saved, scalar, true)", "reenter(level, *saved, scalar, false)"),
            ("receiver.prepare_resume(saved->proof) ||", "false ||"),
            ("TagPolicy{ { a, b, c }, 3 }", "TagPolicy{ { a, b, c }, 4 }"),
            ("TagId{ 54 }", "c"),
            ("reenter(receiver, *saved, scalar, false)", "reenter(receiver, *saved, scalar, true)"),
        ))

    def test_cancelled_wrong_mode_and_consumed_requests_leave_state_unchanged(self):
        def check(source):
            require_order(body(source, "inline bool reenter("), """
                const auto *tags = level.tags();
                if (!world || !cells || !store || !tags || tags->capacity() != 4) { return false; }
            """, """
                const auto hidden = [&]() {
                    return same() && before.matches(*world) && !cells->active(east) && !cells->member(east_root) &&
                        !cells->member(east_child) && tags->size() == 1 && tags->contains(survivor,edited?c:a) &&
                        revisions(*tags) == prior && level.capture() == expected(scalar,true,edited);
                };
            """, """
                if (!cancelled || !hidden() || level.capture_resume() || cells->activate(cancelled) ||
                    level.set_tag(survivor,edited?c:a,false) || !hidden() ||
                    !cells->cancel(cancelled) || !hidden() || !level.capture_resume()) { return false; }
                const auto ticket = cells->prepare(east);
                if (!ticket || ticket == cancelled || level.activate_for_resume_with_tags(epoch,east,cancelled,descriptor) ||
                    level.activate_for_resume_with_tags(epoch,east,ticket,scalar?nullptr:&marker) ||
                    !hidden() || !level.activate_for_resume_with_tags(epoch,east,ticket,descriptor) || !same()) {
                    return false;
                }
            """, """
                auto after = prior;
                after[0] += 3;
                after[1] += 1;
                after[2] += 2;
            """, "world->alive(saved.root) || world->alive(saved.child)", """
                tags->size() != 4 || !tags->contains(root,a) || !tags->contains(root,b) || !tags->contains(child,b) ||
                    tags->contains(saved.root,a) || tags->contains(saved.child,b) || tags->contains(child,c) ||
                    !tags->contains(survivor,edited?c:a) || revisions(*tags) != after
            """, """
                if (scalar && (store->find(child,marker.id) != ComponentValue{StableId{92}} ||
                    store->activation(child,marker.id) != ComponentSwitch{false})) { return false; }
            """, """
                return !level.activate_for_resume_with_tags(epoch,east,ticket,descriptor) && same() &&
                    visible.matches(*world) && revisions(*tags) == after && level.capture() == expected(scalar,false,edited);
            """)

        self.assert_controls(check, (
            (" || tags->capacity() != 4", ""),
            ("tags->capacity() != 4", "tags->capacity() != 3"),
            ("store->activation(child, marker.id) != ComponentSwitch{ false }",
             "!store->activation(child, marker.id)"),
            ("store->activation(child, marker.id) != ComponentSwitch{ false }",
             "store->activation(child, marker.id) != ComponentSwitch{ true }"),
            ("revisions(*tags) == prior", "true"),
            ("!cells->cancel(cancelled) ||", "false ||"),
            ("epoch, east, cancelled, descriptor", "epoch, east, ticket, descriptor"),
            ("epoch, east, ticket, scalar ? nullptr : &marker", "epoch, east, ticket, descriptor"),
            ("|| !same()) {", ") {"),
            ("after[2] += 2;", "after[2] += 1;"),
            ("world->alive(saved.child) ||", "false ||"),
            ("return !level.activate_for_resume_with_tags(epoch, east, ticket, descriptor)", "return true"),
        ))

    def test_checkpoint_preserves_ordered_columns_and_inherited_tombstone(self):
        def check_fixture(source):
            require_order(body(source, "inline WorldCheckpoint expected("), """
                auto image = base::expected(dormant);
                TagSnapshot columns{ {a,{}}, {b,{}}, {c,{}} };
                columns[edited ? 2 : 0].members.push_back(west_child);
                if (!dormant) {
                    image.records[2].local = moved;
                    columns[0].members.push_back(east_root);
                    columns[1].members = {east_root,east_child};
            """, "image.tags = columns;", "return image;")
            require_order(body(source, "inline bool direct("),
                          "const auto temporary = world.create(base::unrelated);",
                          "!world.alive(temporary) || !world.destroy(temporary)",
                          "level.capture() != seeded",
                          "level.capture() != expected(scalar,true,false)")

        self.assert_controls(check_fixture, (
            ("{ east_root, east_child };", "{ east_child, east_root };"),
            ("columns[edited ? 2 : 0]", "columns[0]"),
            ("!world.destroy(temporary)", "false"),
        ))

        def check_base(source):
            self.assertIn(compact("inline constexpr StableId unrelated = 200;"), source)
            require_order(body(source, "inline WorldCheckpoint expected("),
                          "{unrelated}",
                          "image.retired_ids = {east_root,east_child,unrelated};",
                          "return image;")

        self.assert_controls(check_base, (
            ("StableId unrelated = 200", "StableId unrelated = 201"),
            ("image.retired_ids = { east_root, east_child, unrelated };",
             "image.retired_ids = { east_root, east_child };"),
        ), source=(NATIVE / "cell_resume_cases.h").read_text(encoding="utf-8"))

        def check_cell_ids(source):
            require_order(source, "inline constexpr StableId west_child = 11;",
                          "inline constexpr StableId east_root = 12;",
                          "inline constexpr StableId east_child = 13;")

        self.assert_controls(check_cell_ids, (
            ("StableId east_root = 12", "StableId east_root = 13"),
        ), source=(NATIVE / "cell_cases.h").read_text(encoding="utf-8"))
