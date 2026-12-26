"""Portable mutation controls for the native same-ID sibling replacement proof."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "replacement_sibling_cases.h"
CASE = "inline bool same_id_sibling_replacement()"


class ReplacementSiblingCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                original = compact(old)
                updated = compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, updated)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, updated, 1))

    def test_both_paths_use_full_keys_and_reuse_only_corresponding_ids(self):
        def check(source):
            require_order(body(source, CASE), """
                constexpr Instance a = cell_cases::instance;
                constexpr Instance b{ 8 };
                constexpr Cell cell = cell_cases::west;
            """, """
                History source{ Draft(ancestry::fixture_scene(), 10) };
                auto scene = ancestry::fixture_scene();
                scene.instance = b;
                History replacement{ Draft(scene, 10) };
                AuthoringPublisher first(source, levels);
                AuthoringPublisher second(replacement, levels);
            """, """
                const auto branch = [](const History &host, Instance instance, Placement side) {
                    const Key key{ instance, { ancestry::outer, side }, ancestry::root };
                    return capture_authoring_reference(host.current(), key);
                };
                const auto old_left = branch(source, a, ancestry::left);
                const auto old_right = branch(source, a, ancestry::right);
                const auto new_left = branch(replacement, b, ancestry::left);
                const auto new_right = branch(replacement, b, ancestry::right);
                const auto same_binding = [&](const AuthoringReference &old_ref, const AuthoringReference &new_ref) {
                    return old_ref.key.scene == a && new_ref.key.scene == b && old_ref.level == new_ref.level &&
                        old_ref.key.path == new_ref.key.path && old_ref.key.object == new_ref.key.object &&
                        old_ref.cell == cell && new_ref.cell == cell && old_ref.id == new_ref.id;
                };
                if (!check(types.freeze() && a != b && old_left && old_right && new_left && new_right &&
                        old_left->id != old_right->id && old_left->key.path != old_right->key.path &&
                        same_binding(*old_left, *new_left) && same_binding(*old_right, *new_right),
            """)

        self.assert_mutations(
            check,
            ("History replacement{ Draft(scene, 10) };", "History replacement{ Draft(scene, 11) };"),
            ("{ ancestry::outer, side }", "{ side }"),
            ("branch(replacement, b, ancestry::right)", "branch(replacement, b, ancestry::left)"),
            ("old_ref.level == new_ref.level &&", ""),
            ("old_ref.key.path == new_ref.key.path &&", ""),
            ("old_ref.key.object == new_ref.key.object &&", ""),
            ("old_ref.cell == cell && new_ref.cell == cell &&", ""),
            ("old_ref.id == new_ref.id", "true"),
            ("old_left->id != old_right->id &&", ""),
            ("same_binding(*old_right, *new_right)", "same_binding(*old_right, *new_left)"),
        )

    def test_both_original_handles_survive_cancel_and_expire_on_publish(self):
        def check(source):
            require_order(body(source, CASE), """
                const auto issued = first.prepare({ cell });
                if (!check(issued && first.publish(issued) && levels.world() && levels.instance() == a,
            """, """
                const Handle left = levels.world()->find(old_left->id);
                const Handle right = levels.world()->find(old_right->id);
                const auto still_original = [&](const AuthoringReference &ref, Handle handle) {
                    const auto receipt = first.resolve(source, levels, issued);
                    if (!receipt || !levels.world()->alive(handle) || levels.world()->find(ref.id) != handle) { return false; }
                    const auto view = observe_authoring_availability(*receipt, ref);
                    return view && resolve_authoring_reference(source, ref, *view) == ReferenceDecision::Resolved;
                };
                if (!check(left != right && still_original(*old_left, left) && still_original(*old_right, right),
            """, """
                const auto cancelled = second.prepare({ cell });
                if (!check(cancelled && !second.resolve(replacement, levels, cancelled) && second.cancel(cancelled) &&
                    !second.publish(cancelled) && levels.instance() == a &&
                    still_original(*old_left, left) && still_original(*old_right, right),
            """, """
                const auto ticket = second.prepare({ cell });
                if (!check(ticket && ticket != cancelled && ticket != issued && second.publish(ticket) &&
                    levels.world() && levels.instance() == b && levels.world()->epoch() == ticket &&
                    !levels.world()->alive(left) && !levels.world()->alive(right) &&
                    !first.resolve(source, levels, issued),
            """)

        self.assert_mutations(
            check,
            ("|| levels.world()->find(ref.id) != handle", ""),
            ("left != right && still_original(*old_left, left)", "left != right"),
            ("!second.resolve(replacement, levels, cancelled) &&", ""),
            ("second.cancel(cancelled) &&", ""),
            ("!second.publish(cancelled) &&", ""),
            ("levels.instance() == a && still_original(*old_left, left) && still_original(*old_right, right)",
             "levels.instance() == a && still_original(*old_left, left)"),
            ("ticket != cancelled && ticket != issued &&", "ticket != cancelled &&"),
            ("levels.world()->epoch() == ticket &&", ""),
            ("!levels.world()->alive(left) &&", ""),
            ("!levels.world()->alive(right) &&", ""),
            ("&& !first.resolve(source, levels, issued)", ""),
        )

    def test_fresh_b_resolves_each_path_and_wrong_level_keeps_b_host(self):
        def check(source):
            require_order(body(source, CASE), """
                const auto isolated = [&](const AuthoringReference &old_ref, const AuthoringReference &new_ref) {
                    const auto receipt = second.resolve(replacement, levels, ticket);
                    if (!receipt || !levels.world()->alive(levels.world()->find(new_ref.id))) { return false; }
                    const auto view = observe_authoring_availability(*receipt, new_ref);
                    return view && &view->host == &replacement && view->state == ReferenceAvailability::Loaded &&
                        resolve_authoring_reference(replacement, new_ref, *view) == ReferenceDecision::Resolved &&
                        !observe_authoring_availability(*receipt, old_ref) &&
                        resolve_authoring_reference(replacement, old_ref, *view) == ReferenceDecision::WrongLevel &&
                        resolve_authoring_reference(source, old_ref, *view) == ReferenceDecision::WrongHost;
                };
                return check(isolated(*old_left, *new_left) && isolated(*old_right, *new_right),
            """)

        self.assert_mutations(
            check,
            ("second.resolve(replacement, levels, ticket)", "second.resolve(replacement, levels, cancelled)"),
            ("|| !levels.world()->alive(levels.world()->find(new_ref.id))", ""),
            ("observe_authoring_availability(*receipt, new_ref)", "observe_authoring_availability(*receipt, old_ref)"),
            ("&view->host == &replacement &&", ""),
            ("view->state == ReferenceAvailability::Loaded &&", ""),
            ("resolve_authoring_reference(replacement, new_ref, *view) == ReferenceDecision::Resolved &&", ""),
            ("!observe_authoring_availability(*receipt, old_ref) &&", ""),
            ("resolve_authoring_reference(replacement, old_ref, *view) == ReferenceDecision::WrongLevel",
             "resolve_authoring_reference(source, old_ref, *view) == ReferenceDecision::WrongHost"),
            ("== ReferenceDecision::WrongLevel &&", "== ReferenceDecision::WrongHost &&"),
            ("resolve_authoring_reference(source, old_ref, *view) == ReferenceDecision::WrongHost",
             "resolve_authoring_reference(replacement, old_ref, *view) == ReferenceDecision::WrongHost"),
            ("&& isolated(*old_right, *new_right)", ""),
            ("&& isolated(*old_right, *new_right)", "|| isolated(*old_right, *new_right)"),
            ("isolated(*old_right, *new_right)", "isolated(*old_right, *new_left)"),
        )

    def test_exported_wrapper_returns_the_sibling_case_result(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_replacement_sibling_cases()"), compact("""
                return egp::native_world_test::replacement_sibling_cases::same_id_sibling_replacement();
            """))

        self.assert_mutations(
            check,
            ("return egp::native_world_test::replacement_sibling_cases::same_id_sibling_replacement();", "return true;"),
            ("return egp::native_world_test::replacement_sibling_cases::same_id_sibling_replacement();",
             "return !egp::native_world_test::replacement_sibling_cases::same_id_sibling_replacement();"),
        )


if __name__ == "__main__":
    unittest.main()
