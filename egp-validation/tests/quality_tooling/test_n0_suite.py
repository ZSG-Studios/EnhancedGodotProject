"""Run the registered N0/continuity/S0 source regressions without native workloads."""

from collections import Counter
import importlib
import os
from pathlib import Path
import sys
import unittest


HERE = Path(__file__).resolve().parent
INTENDED_MODULES = (
    "test_n0_runner",
    "test_n0_manifest",
    "test_n0_comparison",
    "test_continuity",
    "test_shader_continuity",
    "test_replacements",
)
REGISTERED = (
    ("test_n0_runner", "N0RunnerTests", (
        "test_plan_and_execution_forward_the_same_explicit_selection",
        "test_plan_flag_never_supplies_a_default_selection",
        "test_failed_execution_is_returned_as_nonzero",
        "test_preparation_failure_is_reported_as_exit_two",
        "test_stable_n0_ids_are_source_checks_on_both_native_platforms",
    )),
    ("test_n0_manifest", "ManifestTests", (
        "test_complete_control",
        "test_missing_required_registry_id",
        "test_missing_gde_inventory_row",
        "test_wrong_patch_declaration_digest",
        "test_wrong_platform_counts_with_all_ids_present",
    )),
    ("test_n0_comparison", "N0ComparisonTests", (
        "test_both_platforms_match",
        "test_missing_windows_platform",
        "test_platform_mismatch",
        "test_registry_mismatch",
        "test_identity_digest_mismatch",
        "test_wrong_profile",
        "test_wrong_revision_for_each_repository",
        "test_skipped_case_with_passing_status_and_totals",
        "test_duplicate_case_with_correct_totals",
        "test_selected_id_mismatch_with_same_count",
        "test_executed_and_failed_totals_mismatch",
        "test_first_linux_execution_with_three_passes_is_incomplete",
        "test_first_linux_plan_has_zero_execution",
        "test_plan_distinct_from_execution",
    )),
    ("test_continuity", "ContinuityTests", (
        "test_quality_map_preserves_registry_identity_and_applicability",
        "test_fixture_and_associated_paths_match_audit_and_baseline_blobs",
    )),
    ("test_shader_continuity", "ShaderContinuityTests", (
        "test_source_inventory_covers_shader_files_and_matches_pinned_bytes",
        "test_producer_routes_and_literal_edges_have_live_baseline_inputs",
        "test_generated_shader_routes_and_header_consumers",
        "test_embedded_and_secondary_calls_remain_explicitly_classified",
        "test_visual_cases_keep_exact_baseline_inputs_and_open_gaps",
    )),
    ("test_replacements", "ReplacementTests", (
        "test_exact_corpus_identity_and_links",
        "test_current_metadata_cannot_claim_full_coverage",
        "test_proof_sources_match_declared_bytes_and_symbols",
    )),
)


def iter_cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_cases(item)
        else:
            yield item


def collect_registered():
    suite = unittest.TestSuite()
    modules = Counter(module for module, _, _ in REGISTERED)
    declarations = Counter(
        f"{module}.{case_class}.{name}"
        for module, case_class, names in REGISTERED for name in names
    )
    problems = [
        f"{module}: unexpected registered module"
        for module in sorted(modules.keys() - set(INTENDED_MODULES))
    ]
    problems.extend(
        f"{module}: duplicate module registration"
        for module, count in modules.items() if count > 1
    )
    problems.extend(
        f"{case_id}: duplicate registered test"
        for case_id, count in declarations.items() if count > 1
    )

    for module_name in INTENDED_MODULES:
        if module_name not in modules:
            problems.append(f"{module_name}: missing module registration")
        source = HERE / f"{module_name}.py"
        if not source.is_file():
            problems.append(f"{source.name}: missing registered module")
            continue
        try:
            module = importlib.import_module(module_name)
        except Exception as error:
            problems.append(f"{source.name}: import failed ({type(error).__name__})")
            continue
        module_file = getattr(module, "__file__", None)
        if not module_file or Path(module_file).resolve() != source:
            problems.append(f"{source.name}: import resolved outside the registered file")
            continue

        loader = unittest.TestLoader()
        cases = list(iter_cases(loader.loadTestsFromModule(module)))
        if loader.errors or not cases:
            problems.append(f"{source.name}: failed to load a nonempty test suite")
            continue
        discovered = Counter(case.id() for case in cases)
        declared = {case_id for case_id in declarations if case_id.startswith(f"{module_name}.")}
        problems.extend(f"{case_id}: missing registered test" for case_id in sorted(declared - discovered.keys()))
        problems.extend(f"{case_id}: discovered test is not registered" for case_id in sorted(discovered.keys() - declared))
        problems.extend(
            f"{case_id}: duplicate discovered test"
            for case_id, count in discovered.items() if count > 1
        )
        for case in cases:
            case_id = case.id()
            if case_id in declared and declarations[case_id] == discovered[case_id] == 1:
                suite.addTest(case)
    return suite, problems

def main():
    sys.dont_write_bytecode = True
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    sys.path.insert(0, str(HERE))
    suite, problems = collect_registered()
    for problem in problems:
        print(problem, file=sys.stderr)
    count = suite.countTestCases()
    if not count:
        print("N0 source suite: no registered tests collected", file=sys.stderr)
        return 1
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    complete = result.testsRun == count and not (result.skipped or result.expectedFailures)
    if not complete:
        print("N0 source suite: registered tests were skipped or did not pass normally", file=sys.stderr)
    return 0 if result.wasSuccessful() and complete and not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())

