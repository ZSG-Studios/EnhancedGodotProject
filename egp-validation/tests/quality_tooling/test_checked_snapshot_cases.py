"""Portable source checks on the native checked snapshot fixtures."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
DELTA_SCOPE = "egp::native_world_test::delta_cases::"


def check_wrapper(source, name, required):
    expected = "return " + " && ".join(call + "()" for call in required) + ";"
    wrapper = body(source, f"inline bool {name}()")
    if name == "run_presentation_cases":
        expected = "using namespace egp::native_world_test::presentation_cases;" + expected
    if wrapper != compact(expected):
        raise AssertionError(f"{name} must propagate every case in order")


def check_delta_endpoints(source):
    case = body(source, "inline bool check_delta_validation()")
    require_order(
        body(case, "const auto refused ="),
        "for (const auto epoch : { 4u, 5u }) {",
        "if (try_diff_snapshots(left, 4, right, epoch) || !retry()) { return false; }",
        "try { (void)diff_snapshots(left, 4, right, epoch); return false; }",
        "catch (const std::invalid_argument &error) { if (diagnostic != error.what() || !retry()) { return false; } }",
        "} return true;",
    )
    if body(case, "const auto either_end =") != compact(
        "return refused(bad, after, diagnostic) && refused(before, bad, diagnostic);"
    ):
        raise AssertionError("each bad snapshot must be tried separately as both endpoints")
    require_order(
        case,
        'constexpr std::string_view invalid_id = "Invalid World snapshot ID";',
        'constexpr std::string_view invalid_tree = "Incomplete or cyclic World snapshot";',
        "const Snapshot zero{ { 0, 0, {} } };",
        "const Snapshot duplicate{ { 3, 0, {} }, { 1, 0, {} }, { 3, 0, { 1, 0, 0 } } };",
        "const Snapshot mixed{ { 1, 9, {} }, { 2, 0, {} }, { 2, 0, {} } };",
        "const Snapshot missing{ { 2, 10, {} } };",
        "const Snapshot self{ { 2, 2, {} } };",
        "const Snapshot cycle{ { 3, 1, {} }, { 1, 2, {} }, { 2, 3, {} } };",
        "if (!check(either_end(zero, invalid_id),",
        "|| !check(either_end(duplicate, invalid_id),",
        "|| !check(either_end(mixed, invalid_id),",
        "|| !check(either_end(missing, invalid_tree),",
        "|| !check(either_end(self, invalid_tree),",
        "|| !check(either_end(cycle, invalid_tree),",
        "|| !check(refused(cycle, zero, invalid_tree) && refused(duplicate, missing, invalid_id),",
        "return false;",
    )


def check_delta_success(source):
    case = body(source, "inline bool check_delta_validation()")
    require_order(
        case,
        "const Snapshot before{ { 10, 0, { 2, 0, 0 } }, { 2, 10, { 0, 3, 0 } } };",
        "const Snapshot after{ { 2, 10, { 0, 3, 0 } }, { 10, 0, { 7, 0, 0 } } };",
        "const PresentationPose child_before{ { 2, 10, { 0, 3, 0 } }, { 2, 3, 0 } };",
        "const PresentationPose child_after{ { 2, 10, { 0, 3, 0 } }, { 7, 3, 0 } };",
    )
    require_order(
        body(case, "const auto retry ="),
        "const auto delta = try_diff_snapshots(before, 4, after, 4);",
        "return delta && delta->before_epoch == 4 && delta->after_epoch == 4 && !delta->reset() &&",
        "matches(*delta, { { 2, child_before, child_after }, { 10, root_before, root_after } });",
    )
    require_order(
        case,
        "const auto initial = try_diff_snapshots({}, 0, before, 4);",
        "const auto unchanged = try_diff_snapshots(before, 4, before, 4);",
        "const auto reset = try_diff_snapshots(before, 4, before, 5);",
        "const auto empty = try_diff_snapshots({}, 4, {}, 5);",
        "return check(initial && initial->before_epoch == 0 && initial->after_epoch == 4 && initial->reset() &&",
        "matches(*initial, { { 2, {}, child_before }, { 10, {}, root_before } })",
        "check(unchanged && unchanged->before_epoch == 4 && unchanged->after_epoch == 4 && "
        "!unchanged->reset() && unchanged->changes.empty(),",
        "check(reset && reset->before_epoch == 4 && reset->after_epoch == 5 && reset->reset() &&",
        "matches(*reset, { { 2, child_before, child_before }, { 10, root_before, root_before } })",
        "check(empty && empty->before_epoch == 4 && empty->after_epoch == 5 && "
        "empty->reset() && empty->changes.empty(),",
    )


def check_presentation_retries(source):
    case = body(source, "inline bool check_endpoint_retries()")
    require_order(
        case,
        "const PresentationInput previous{ before, identity, 7, 10 };",
        "const PresentationInput adjacent{ after, identity, 7, 11 };",
        "const PresentationInput restored{ after, identity, 8, 0 };",
        "const Frame retained = extract_presentation(adjacent, &previous, 0.25);",
        "if (!check(matches(retained, adjacent),",
        "return false;",
        "const auto reject =",
        "const std::vector<LocalBasis> invalid_rotation{ { 2, { 0, 0, 0, 0 } } };",
        "return check(reject({ { 1, 0, {} }, { 0, 1, {} } }, identity),",
        "&& check(reject({ { 1, 0, {} }, { 1, 0, {} } }, identity),",
        "&& check(reject({ { 1, 0, {} }, { 2, 3, {} } }, identity),",
        "&& check(reject({ { 1, 0, {} }, { 2, 2, {} } }, identity),",
        "&& check(reject({ { 1, 2, {} }, { 2, 1, {} } }, identity),",
        "&& check(reject(before, invalid_rotation),",
    )
    reject = body(case, "const auto reject =")
    require_order(
        reject,
        "for (const auto *current : { &adjacent, &restored })",
        "const PresentationInput bad_current{ records, bases, current->epoch, current->tick };",
        "const PresentationInput bad_previous{ records, bases, previous.epoch, previous.tick };",
        "const auto retry =",
    )
    loop = body(reject, "for (const auto *current : { &adjacent, &restored })")
    require_order(
        body(loop, "const auto retry ="),
        "if (!matches(retained, adjacent)) { return false; }",
        "const Frame fresh = extract_presentation(*current, &previous, 0.25);",
        "return matches(fresh, *current) && matches(retained, adjacent);",
    )
    require_order(
        loop,
        "if (extract_presentation(bad_current, &previous, 0.25) || !retry() || "
        "extract_presentation(*current, &bad_previous, 0.25) || !retry()) { return false; }",
    )
    if loop.count("!retry()") != 2 or reject.count("returntrue;") != 1:
        raise AssertionError("each failure needs its own immediate retry")
    require_order(
        body(case, "const auto matches ="),
        "const bool reset = current.epoch != previous.epoch;",
        "const double parent = reset ? 6.0 : 3.0;",
        "frame->alpha != (reset ? 1.0 : 0.25)",
        "!at(frame, 1, { parent, 0, 0 }) || !at(frame, 2, { parent + 1, 0, 0 })",
        "frame->delta.before_epoch != previous.epoch || frame->delta.after_epoch != current.epoch",
        "frame->delta.reset() != reset || frame->delta.changes.size() != 2",
        "for (std::size_t i = 0; i < 2; ++i)",
        "row.id != before[i].id || !row.before || !row.after",
        "row.before->record != before[i] || row.after->record != after[i]",
        "row.before->world != Vec3{ i ? 3.0 : 2.0, 0, 0 }",
        "row.after->world != Vec3{ i ? 7.0 : 6.0, 0, 0 }) { return false; }",
    )


class CheckedSnapshotCasesTests(unittest.TestCase):
    def check_mutations(self, name, check, *mutations):
        source = compact((FIXTURES / name).read_text(encoding="utf-8"))
        check(source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_delta_rejects_both_endpoints_and_prefers_previous_diagnostic(self):
        self.check_mutations(
            "delta_cases.h", check_delta_endpoints,
            ("refused(before, bad, diagnostic)", "refused(bad, after, diagnostic)"),
            ("const Snapshot zero{ { 0, 0, {} } };", "const Snapshot zero{ { 1, 0, {} } };"),
            ("either_end(duplicate, invalid_id)", "either_end(duplicate, invalid_tree)"),
            ("either_end(missing, invalid_tree)", "true"),
            ("either_end(self, invalid_tree)", "true"),
            ("either_end(cycle, invalid_tree)", "true"),
            ("refused(cycle, zero, invalid_tree)", "refused(cycle, zero, invalid_id)"),
            ("refused(duplicate, missing, invalid_id)", "true"),
            ("try_diff_snapshots(left, 4, right, epoch) || !retry()", "!try_diff_snapshots(left, 4, right, epoch)"),
            ("{ 4u, 5u }", "{ 4u }"),
            ("either_end(mixed, invalid_id)", "either_end(mixed, invalid_tree)"),
            ("catch (const std::invalid_argument &error)", "catch (const std::exception &error)"),
            ("diagnostic != error.what() || !retry()", "!retry()"),
            ("diff_snapshots(left, 4, right, epoch); return false;",
             "diff_snapshots(left, 4, right, epoch); return true;"),
        )

    def test_delta_retry_requires_inherited_movement_and_distinct_empty_outcomes(self):
        self.check_mutations(
            "delta_cases.h", check_delta_success,
            ("{ 7, 3, 0 }", "{ 2, 3, 0 }"),
            ("try_diff_snapshots(before, 4, after, 4)", "try_diff_snapshots(before, 4, before, 4)"),
            ("matches(*delta, { { 2, child_before, child_after }, { 10, root_before, root_after } })",
             "matches(*delta, { { 10, root_before, root_after } })"),
            ("try_diff_snapshots({}, 0, before, 4)", "try_diff_snapshots({}, 4, before, 4)"),
            ("!unchanged->reset()", "unchanged->reset()"),
            ("try_diff_snapshots(before, 4, before, 5)", "try_diff_snapshots(before, 4, before, 4)"),
            ("empty && empty->before_epoch == 4 && empty->after_epoch == 5 && empty->reset()",
             "empty && empty->before_epoch == 4 && empty->after_epoch == 5"),
        )

    def test_delta_wrapper_requires_new_and_previous_cases(self):
        required = tuple(DELTA_SCOPE + name for name in (
            "check_same_epoch", "check_restore", "check_delta_validation",
        ))
        self.check_mutations(
            "delta_cases.h",
            lambda source: check_wrapper(source, "run_delta_cases", required),
            (" && " + required[2] + "()", ""),
            (required[1] + "()", required[2] + "()"),
            (required[2] + "()", "/* " + required[2] + "() */ true"),
        )

    def test_presentation_rejects_each_endpoint_and_retries_with_retained_frame(self):
        self.check_mutations(
            "presentation_cases.h", check_presentation_retries,
            ("{ &adjacent, &restored }", "{ &adjacent }"),
            ("{ { 1, 0, {} }, { 0, 1, {} } }", "{ { 1, 0, {} }, { 3, 1, {} } }"),
            ("{ { 1, 0, {} }, { 1, 0, {} } }", "{ { 1, 0, {} }, { 2, 0, {} } }"),
            ("{ { 1, 0, {} }, { 2, 3, {} } }", "{ { 1, 0, {} }, { 2, 1, {} } }"),
            ("{ { 1, 0, {} }, { 2, 2, {} } }", "{ { 1, 0, {} }, { 2, 1, {} } }"),
            ("{ { 1, 2, {} }, { 2, 1, {} } }", "{ { 1, 0, {} }, { 2, 1, {} } }"),
            ("reject(before, invalid_rotation)", "reject(before, identity)"),
            ("extract_presentation(bad_current, &previous, 0.25) || !retry()",
             "extract_presentation(bad_current, &previous, 0.25)"),
            ("extract_presentation(*current, &bad_previous, 0.25) || !retry()", "false"),
            ("const auto retry = [&] { if (!matches(retained, adjacent)) {",
             "return true; const auto retry = [&] { if (!matches(retained, adjacent)) {"),
            ("if (!matches(retained, adjacent)) {", "if (false) {"),
            ("return matches(fresh, *current) && matches(retained, adjacent);",
             "return matches(fresh, *current);"),
            ("extract_presentation(*current, &previous, 0.25)", "extract_presentation(adjacent, &previous, 0.25)"),
            ("const double parent = reset ? 6.0 : 3.0;", "const double parent = 6.0;"),
            ("row.after->world != Vec3{ i ? 7.0 : 6.0, 0, 0 }", "false"),
        )

    def test_presentation_wrapper_requires_new_and_previous_cases(self):
        required = (
            "check_membership_and_ownership", "check_rotation_and_invalid_boundaries",
            "check_epoch_reset", "check_endpoint_retries",
        )
        self.check_mutations(
            "presentation_cases.h",
            lambda source: check_wrapper(source, "run_presentation_cases", required),
            (" && check_endpoint_retries()", ""),
            ("&& check_epoch_reset() && check_endpoint_retries()",
             "&& check_endpoint_retries() && check_epoch_reset()"),
            ("&& check_endpoint_retries()", "|| check_endpoint_retries()"),
        )
