"""Source contract for the standalone native references executable."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


TARGET = "egp-world-references"
PLAYER_SERIES = ("player_binding", "player_return", "player_chain", "player_action")
SUITES = (
    "authoring_reference authoring_selection authoring_availability prefab_reselection "
    "authoring_ancestry authoring_publication resume_publication edited_resume "
    "replacement_sibling persistent_transfer player_travel transition_owner "
    + " ".join((*PLAYER_SERIES, "cell_link_authoring", "character_role_edit"))
)
DIRECT_UNITS = (
    "documents document_history scene_operations inspector prefab_edits prefab_inspector "
    "authoring_reference authoring_availability authoring_selection authoring_publication "
    "cell_lifecycle level_transition "
    "fixed_step type_registry component_store component_snapshot sparse_tags tag_snapshot checkpoint"
)
SUPPORT_HEADERS = (
    "field_migration component_state world_runtime runtime_tag_policy lifecycle system_graph "
    "authoring_image authoring_record document_migration"
)
EPOCH_HEADER = "authoring_epoch_cases.h"
CELL_LINK_SUITES = (
    "cell_link_authoring", "cell_link_value", "cell_link_barrier", "cell_link_recovery", "cell_link_cycle",
)
CELL_LINK_HEADER = f"{CELL_LINK_SUITES[0]}_cases.h"
LINK_CASE_HEADERS = tuple(f"{suite}_cases.h" for suite in CELL_LINK_SUITES[1:])
LINK_FIXTURE_HEADERS = ("cell_link_inputs.h", *LINK_CASE_HEADERS)
TIMED_SUITES = ("cell_timer_contrast", "timed_level", "timed_level_rejection")
TIMED_FIXTURE_HEADERS = tuple(f"{suite}_cases.h" for suite in TIMED_SUITES)
ROLE_EDIT_HEADERS = ("character_authored_source.h", "character_role_edit_cases.h")
TIMED_PROVIDERS = ("timers", "timed_level")
TRIP_PROVIDERS = (
    "lifecycle", "system_graph", "world_runtime", "standalone", "runtime_restore",
    "runtime_timers", "structural_batch", "character_receiver", "character_publication",
)
TRIP_HEADERS = (
    "behavior_player", "character_publication", "character_receiver", "cooked_scene",
    "physics_participant", "runtime_restore", "runtime_timers", "standalone",
    "step_timeline", "structural_batch", "tick_schedule",
)
TRIP_SUITES = ("character_trip", "character_trip_rejection", "character_trip_history")
TRIP_CASE_HEADERS = tuple(f"{suite}_cases.h" for suite in TRIP_SUITES)
TRIP_FIXTURE_HEADERS = ("character_receiver_cases.h", "character_authored_donor.h", *TRIP_CASE_HEADERS)
ARRIVAL_PROVIDER = "character_arrival"
ARRIVAL_SUITES = (
    "character_arrival", "character_arrival_horizon",
    "character_arrival_marker", "character_arrival_marker_refusal",
)
ARRIVAL_CASE_HEADERS = tuple(f"{suite}_cases.h" for suite in ARRIVAL_SUITES)
ARRIVAL_FIXTURE_HEADERS = (ARRIVAL_CASE_HEADERS[0], "character_arrival_horizon_setup.h", *ARRIVAL_CASE_HEADERS[1:])
GROUPED_SUITES = (*CELL_LINK_SUITES, *TIMED_SUITES, *TRIP_SUITES, *ARRIVAL_SUITES)
LINK_UNIT = world_graph.WORLD / "cell_link.cpp"
LINK_HEADERS = ("cell_resume.h", "cell_link_values.h", "cell_link.h")
TRANSFER_UNIT = world_graph.WORLD / "persistent_transfer.cpp"
PLAYER_UNIT = world_graph.WORLD / "player_travel.cpp"
ACTION_UNIT = world_graph.WORLD / "player_action.cpp"
TRANSFER_HELPER = world_graph.FIXTURES / "persistent_transfer_fixture.h"
LINK_HELPER_HEADER = "persistent_link_cases.h"
ABANDON_HELPER_HEADER = "transfer_abandon_cases.h"
ACTION_HELPER_HEADERS = (
    "player_action_lifetime_cases.h", "player_action_schedule_cases.h", "player_action_replacement_cases.h",
)
TRAILING_HEADERS = (
    EPOCH_HEADER, "prefab_inspector_cases.h", "prefab_definition_cases.h",
    "scene_role_record_cases.h", "authoring_image_cases.h", "authoring_snapshot_cases.h",
    "document_migration_cases.h",
)
PUBLICATION_FIXTURE = world_graph.FIXTURES / "authoring_publication_cases.h"
ARCHIVE_UNITS = ("world.cpp", "scheduler.cpp")
WORLD_HEADER = world_graph.WORLD / "world.h"
TERRAIN_IDENTITY = world_graph.WORLD / "terrain_identity.h"
DRIVER = world_graph.FIXTURES / "references.cpp"


class NativeReferencesGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def assert_driver_contract(self, code):
        suites = SUITES.split()
        self.assertEqual(
            re.findall(world_graph.CPP_INCLUDE, code, re.M),
            [*(f"{name}_cases.h" for name in suites[:-1]), *LINK_CASE_HEADERS, *TIMED_FIXTURE_HEADERS,
             ROLE_EDIT_HEADERS[-1], *TRIP_CASE_HEADERS, *ARRIVAL_CASE_HEADERS],
        )
        main = self.graph.function(code, "main")
        dispatches = re.findall(
            r'const bool (\w+) = run_suite\("([^"]+)", ([\w:]+)\);', main,
        )
        self.assertEqual(
            [(name, callback) for _, name, callback in dispatches],
            [(name, "run_link_authoring" if name == "cell_link_authoring" else f"::run_{name}_cases")
             for name in suites],
        )
        self.assertEqual(len(re.findall(r"\brun_suite\s*\(", main)), len(suites))
        results = [result for result, _, _ in dispatches]
        self.assertEqual(len(set(results)), len(suites))
        outcome = " && ".join(results)
        statements = [f'const bool {result} = run_suite("{name}", {callback});'
                      for result, name, callback in dispatches]
        statements.append(f"return {outcome} ? EXIT_SUCCESS : EXIT_FAILURE;")
        self.assertEqual(" ".join(main.split()), " ".join(statements))
        for name in (*suites, *GROUPED_SUITES[1:]):
            fixture = world_graph.cpp(world_graph.FIXTURES / f"{name}_cases.h")
            self.graph.function(fixture, f"run_{name}_cases")

        wrapper = self.graph.function(code, "run_link_authoring")
        cases = " ".join(f"::run_{name}_cases," for name in GROUPED_SUITES)
        expected = f"""
            bool passed = true;
            std::exception_ptr first_exception;
            bool (*const cases[])() = {{ {cases} }};
            for (auto run_case : cases) {{
                try {{
                    if (!run_case()) {{ passed = false; }}
                }} catch (...) {{
                    if (!first_exception) {{ first_exception = std::current_exception(); }}
                }}
            }}
            if (first_exception) {{ std::rethrow_exception(first_exception); }}
            return passed;
        """
        self.assertEqual(" ".join(wrapper.split()), " ".join(expected.split()))

    def test_driver_requires_eighteen_suites_in_order(self):
        driver = world_graph.cpp(DRIVER)
        self.assert_driver_contract(driver)
        wrapper = self.graph.function(driver, "run_suite")
        self.assertIn("catch (...)", wrapper)
        self.assertIn('"native_world_references: "', wrapper)

    def assert_epoch_dispatch(self, publication_code):
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, publication_code, re.M).count(EPOCH_HEADER), 1)
        wrapper = self.graph.function(publication_code, "run_authoring_publication_cases")
        self.assertEqual(len(re.findall(r"\brun_authoring_epoch_cases\s*\(", wrapper)), 1)
        self.assertRegex(wrapper, r"\bconst bool epoch_passed = ::run_authoring_epoch_cases\(\);")
        self.assertRegex(wrapper, r"\breturn publication_passed && epoch_passed;")
        self.graph.function(world_graph.cpp(world_graph.FIXTURES / EPOCH_HEADER), "run_authoring_epoch_cases")

    def test_epoch_runs_within_publication(self):
        publication = world_graph.cpp(PUBLICATION_FIXTURE)
        self.assert_epoch_dispatch(publication)
        for old, new in (
            (f'#include "{EPOCH_HEADER}"', ""),
            ("run_authoring_epoch_cases", "run_missing_epoch_cases"),
            ("publication_passed && epoch_passed", "publication_passed"),
        ):
            with self.subTest(omitted=old):
                self.assertIn(old, publication)
                with self.assertRaises(AssertionError):
                    self.assert_epoch_dispatch(publication.replace(old, new, 1))

    def assert_fragment_contract(self, body):
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(
            body, r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\("
        )

        units = [world_graph.WORLD / f"{unit}.cpp" for unit in DIRECT_UNITS.split()]
        providers = [*units, TRANSFER_UNIT, PLAYER_UNIT, ACTION_UNIT]
        timed_units = [world_graph.WORLD / f"{name}.cpp" for name in TIMED_PROVIDERS]
        trip_units = [world_graph.WORLD / f"{name}.cpp" for name in TRIP_PROVIDERS]
        arrival_unit = world_graph.WORLD / f"{ARRIVAL_PROVIDER}.cpp"
        sources = [*providers, LINK_UNIT, *timed_units, *trip_units, arrival_unit, DRIVER]
        headers = [unit.with_suffix(".h") for unit in providers]
        link_index = headers.index(world_graph.WORLD / "level_transition.h") + 1
        headers[link_index:link_index] = [world_graph.WORLD / name for name in LINK_HEADERS]
        timed_index = headers.index(world_graph.WORLD / "fixed_step.h") + 1
        headers[timed_index:timed_index] = [unit.with_suffix(".h") for unit in timed_units]
        headers.extend(world_graph.WORLD / f"{name}.h" for name in (*SUPPORT_HEADERS.split(), *TRIP_HEADERS))
        headers.append(arrival_unit.with_suffix(".h"))
        fixture_names = [f"{name}_cases.h" for name in SUITES.split()[:-1]]
        fixture_names.insert(3, "cell_cases.h")
        fixture_names.insert(fixture_names.index("persistent_transfer_cases.h"), TRANSFER_HELPER.name)
        transfer_end = fixture_names.index("persistent_transfer_cases.h") + 1
        fixture_names[transfer_end:transfer_end] = [LINK_HELPER_HEADER, ABANDON_HELPER_HEADER]
        cell_link_index = fixture_names.index(CELL_LINK_HEADER)
        fixture_names[cell_link_index:cell_link_index] = ACTION_HELPER_HEADERS
        fixture_names.extend((
            *TRAILING_HEADERS, *LINK_FIXTURE_HEADERS, *TIMED_FIXTURE_HEADERS, *ROLE_EDIT_HEADERS,
            *TRIP_FIXTURE_HEADERS, *ARRIVAL_FIXTURE_HEADERS,
        ))
        fixtures = [world_graph.FIXTURES / name for name in fixture_names]
        headers.extend(fixtures)
        self.assertEqual(self.graph.entries(body, "add_files", sources), sources)
        declared = self.graph.entries(body, "add_headerfiles", headers)
        self.assertEqual(declared, headers)
        last = re.escape(f'path.join(fixtures, "{ARRIVAL_FIXTURE_HEADERS[-1]}")')
        self.assertRegex(body, rf"{last}\s*\)")

        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        archive = [world_graph.WORLD / name for name in ARCHIVE_UNITS]
        self.assertEqual(self.graph.entries(base, "add_files", archive), archive)
        self.assertTrue(set(sources).isdisjoint(archive))
        self.assertEqual((len(sources), len(archive), len(declared)), (36, 2, 99))
        world_includes = re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(WORLD_HEADER), re.M)
        self.assertEqual(world_includes.count(TERRAIN_IDENTITY.name), 1,
                         "world.h must declare exactly one terrain identity include")
        reachable = self.graph.headers(sources + archive)
        self.assertEqual(len(reachable), 102)
        self.assertEqual(
            reachable,
            set(headers) | {unit.with_suffix(".h") for unit in archive} | {TERRAIN_IDENTITY},
        )

    def test_isolated_fragment_and_archive(self):
        fragment = world_graph.graph("references")
        self.assertNotRegex(world_graph.lua(fragment), r"\b(?:includes|import)\s*\(")
        body = self.graph.targets("references", [TARGET])[TARGET]
        self.assert_fragment_contract(body)

    def test_world_terrain_identity_edge_is_mandatory(self):
        target = self.graph.targets("references", [TARGET])[TARGET]
        self.assert_fragment_contract(target)
        read = world_graph.cpp
        world = read(WORLD_HEADER)
        include = '#include "terrain_identity.h"'
        self.assertEqual(world.count(include), 1)
        for replacement in ("", include + "\n" + include):
            with self.subTest(replacement=replacement):
                changed = world.replace(include, replacement, 1)
                with patch.object(world_graph, "cpp",
                                  side_effect=lambda path: changed if path == WORLD_HEADER else read(path)):
                    with self.assertRaisesRegex(AssertionError, "exactly one terrain identity include"):
                        self.assert_fragment_contract(target)

    def test_historical_drivers_and_old_graph_rejected(self):
        driver = world_graph.cpp(DRIVER)
        body = self.graph.targets("references", [TARGET])[TARGET]
        for kept in (4, 6, 8, 9, 10, 11, 12, 13, 14, 15, 17):
            old_driver = driver
            for suite in SUITES.split()[kept:]:
                header = f'#include "{suite}_cases.h"\n'
                self.assertEqual(old_driver.count(header), 1)
                old_driver = old_driver.replace(header, "", 1)
                dispatch = re.search(
                    rf'^([ \t]*const bool (\w+) = run_suite\("{suite}", (?:::run_{suite}_cases|run_link_authoring)\);\n)',
                    old_driver, re.M,
                )
                self.assertIsNotNone(dispatch)
                old_driver = old_driver.replace(dispatch[1], "", 1)
                old_driver, count = re.subn(rf"\s*&&\s*{dispatch[2]}\b", "", old_driver)
                self.assertEqual(count, 1)
            with self.subTest(historical_suite_count=kept), self.assertRaises(AssertionError):
                self.assert_driver_contract(old_driver)

        old_body = body
        for declaration in (
            'path.join(world, "authoring_publication.cpp"),',
            'path.join(world, "authoring_publication.h"),',
            'path.join(fixtures, "authoring_ancestry_cases.h"),',
            'path.join(fixtures, "authoring_publication_cases.h"),',
        ):
            self.assertEqual(old_body.count(declaration), 1)
            old_body = old_body.replace(declaration, "", 1)
        with self.assertRaises(AssertionError):
            self.assert_fragment_contract(old_body)

    def test_resume_dispatches_and_independent_results_are_required(self):
        driver = world_graph.cpp(DRIVER)
        resume, edited = (
            next(line for line in driver.splitlines() if f'run_suite("{suite}",' in line)
            for suite in ("resume_publication", "edited_resume")
        )
        adjacent = f"{resume}\n{edited}"
        self.assertIn(adjacent, driver)
        for line in (resume, edited):
            result = line.split()[2]
            with self.subTest(result=result), self.assertRaises(AssertionError):
                self.assert_driver_contract(driver.replace(f"&& {result}", "", 1))
        with self.assertRaises(AssertionError):
            self.assert_driver_contract(driver.replace(adjacent, f"{edited}\n{resume}", 1))

    def test_transfer_and_travel_dispatches_are_independently_required(self):
        driver = world_graph.cpp(DRIVER)
        for suites in (
            ("replacement_sibling", "persistent_transfer"),
            ("player_travel", "transition_owner", "player_binding"),
            PLAYER_SERIES,
            ("player_action", "cell_link_authoring", "character_role_edit"),
        ):
            bindings = [
                next(line for line in driver.splitlines() if f'run_suite("{suite}",' in line)
                for suite in suites
            ]
            self.assertIn("\n".join(bindings), driver)
            for line in bindings:
                result = line.split()[2]
                for old, new in ((line, ""), (line, f"{line}\n{line}"), (f"&& {result}", "")):
                    with self.subTest(result=result, original=old, replacement=new), self.assertRaises(AssertionError):
                        self.assert_driver_contract(driver.replace(old, new, 1))
            for first, second in zip(bindings, bindings[1:]):
                with self.subTest(order=(second, first)), self.assertRaises(AssertionError):
                    self.assert_driver_contract(driver.replace(f"{first}\n{second}", f"{second}\n{first}", 1))

    def test_player_series_manifest_rejects_missing_duplicate_and_reordered_paths(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        player_headers = [f"{name}_cases.h" for name in PLAYER_SERIES]
        groups = (
            ("world", ("player_travel.cpp", "player_action.cpp")),
            ("world", ("player_travel.h", "player_action.h")),
            ("fixtures", (*player_headers, *ACTION_HELPER_HEADERS)),
            ("fixtures", (ACTION_HELPER_HEADERS[-1], CELL_LINK_HEADER, EPOCH_HEADER)),
        )
        for directory, names in groups:
            entries = [f'path.join({directory}, "{name}"),' for name in names]
            for entry in entries[1:]:
                self.assertEqual(body.count(entry), 1)
                for replacement in ("", f"{entry}\n        {entry}"):
                    with self.subTest(entry=entry, replacement=replacement), self.assertRaises(AssertionError):
                        self.assert_fragment_contract(body.replace(entry, replacement, 1))
            for first, second in zip(entries, entries[1:]):
                adjacent = f"{first}\n        {second}"
                self.assertIn(adjacent, body)
                with self.subTest(order=(second, first)), self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(adjacent, f"{second}\n        {first}", 1))

    def test_linked_manifest_requires_ordered_provider_and_fixture_inputs(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        for directory, names in (
            ("world", (LINK_UNIT.name, *LINK_HEADERS[1:])),
            ("fixtures", LINK_FIXTURE_HEADERS),
        ):
            for name in names:
                entry = f'path.join({directory}, "{name}")'
                declaration = f"{entry},"
                self.assertEqual(body.count(declaration), 1)
                with self.subTest(omitted=name), self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(declaration, "", 1))

        for preceding, following in (
            ('path.join(world, "player_action.cpp"),', 'path.join(world, "cell_link.cpp"),'),
            ('path.join(world, "cell_link_values.h"),', 'path.join(world, "cell_link.h"),'),
            ('path.join(fixtures, "cell_link_inputs.h"),', 'path.join(fixtures, "cell_link_value_cases.h"),'),
        ):
            adjacent = f"{preceding}\n        {following}"
            self.assertEqual(body.count(adjacent), 1)
            first = preceding.rstrip(",")
            second = following.rstrip(",")
            swapped = f"{second},\n        {first}" + ("," if following.endswith(",") else "")
            with self.subTest(order=(following, preceding)), self.assertRaises(AssertionError):
                self.assert_fragment_contract(body.replace(adjacent, swapped, 1))

    def test_manifest_tails_reject_missing_duplicate_or_reordered_inputs(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        self.assert_fragment_contract(body)
        sources = [f'path.join(world, "{name}.cpp")' for name in TIMED_PROVIDERS]
        headers = [f'path.join(world, "{name}.h")' for name in TIMED_PROVIDERS]
        fixtures = [f'path.join(fixtures, "{name}")' for name in (*TIMED_FIXTURE_HEADERS, *ROLE_EDIT_HEADERS)]
        trip_sources = [f'path.join(world, "{name}.cpp")' for name in TRIP_PROVIDERS]
        trip_headers = [f'path.join(world, "{name}.h")' for name in TRIP_HEADERS]
        trip_fixtures = [f'path.join(fixtures, "{name}")' for name in TRIP_FIXTURE_HEADERS]
        arrival_unit = f'path.join(world, "{ARRIVAL_PROVIDER}.cpp")'
        arrival_header = f'path.join(world, "{ARRIVAL_PROVIDER}.h")'
        arrival_fixtures = [f'path.join(fixtures, "{name}")' for name in ARRIVAL_FIXTURE_HEADERS]
        for entry in (
            *sources, *headers, *fixtures, *trip_sources, *trip_headers, *trip_fixtures,
            arrival_unit, arrival_header, *arrival_fixtures,
        ):
            self.assertEqual(body.count(entry), 1)
            if entry == arrival_fixtures[-1]:
                declaration = f",\n        {entry}"
                duplicate = f"{declaration}{declaration}"
            else:
                declaration = f"{entry},"
                duplicate = f"{declaration}\n        {declaration}"
            self.assertEqual(body.count(declaration), 1)
            for replacement in ("", duplicate):
                with self.subTest(entry=entry, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(declaration, replacement, 1))
        for block in (
            ('path.join(world, "cell_link.cpp")', *sources, *trip_sources, arrival_unit,
             'path.join(fixtures, "references.cpp")'),
            ('path.join(world, "document_migration.h")', *trip_headers, arrival_header,
             'path.join(fixtures, "authoring_reference_cases.h")'),
            ('path.join(world, "fixed_step.h")', *headers, 'path.join(world, "type_registry.h")'),
            (f'path.join(fixtures, "{LINK_FIXTURE_HEADERS[-1]}")', *fixtures, *trip_fixtures, *arrival_fixtures),
        ):
            for first, second in zip(block, block[1:]):
                adjacent = f"{first},\n        {second}"
                self.assertEqual(body.count(adjacent), 1)
                with self.subTest(order=(second, first)), self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(adjacent, f"{second},\n        {first}", 1))

    def test_marker_manifest_requires_separator_and_closing_parenthesis(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        self.assert_fragment_contract(body)
        previous, final = (f'path.join(fixtures, "{name}")' for name in ARRIVAL_FIXTURE_HEADERS[-2:])
        tail = f"{previous},\n        {final})"
        self.assertEqual(body.count(tail), 1)
        for replacement in (f"{previous}\n        {final})", f"{previous},\n        {final},)",
                            f"{previous},\n        {final}"):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_fragment_contract(body.replace(tail, replacement, 1))

    def test_role_edit_dispatch_requires_its_include_callback_and_success(self):
        driver = world_graph.cpp(DRIVER)
        self.assert_driver_contract(driver)
        header = f'#include "{ROLE_EDIT_HEADERS[-1]}"'
        call = 'run_suite("character_role_edit", ::run_character_role_edit_cases)'
        outcome = "&& character_role_edit_passed"
        for original, replacement in (
            (header, ""),
            (header, header + "\n" + header),
            (call, 'run_suite("character_role_edit", run_link_authoring)'),
            (call, f"cell_link_authoring_passed && {call}"),
            (outcome, "&& true"),
        ):
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(driver.count(original), 1)
                with self.assertRaises(AssertionError):
                    self.assert_driver_contract(driver.replace(original, replacement, 1))

        timed, role = (f'#include "{name}"' for name in (TIMED_FIXTURE_HEADERS[-1], ROLE_EDIT_HEADERS[-1]))
        adjacent = f"{timed}\n{role}"
        self.assertEqual(driver.count(adjacent), 1)
        with self.assertRaises(AssertionError):
            self.assert_driver_contract(driver.replace(adjacent, f"{role}\n{timed}", 1))

    def test_linked_wrapper_rejects_missing_reordered_or_ignored_cases(self):
        code = world_graph.cpp(DRIVER)
        for name in GROUPED_SUITES:
            entry = f"::run_{name}_cases,"
            self.assertEqual(code.count(entry), 1)
            with self.subTest(skipped=name), self.assertRaises(AssertionError):
                self.assert_driver_contract(code.replace(entry, "", 1))

        for header in (*TRIP_CASE_HEADERS, *ARRIVAL_CASE_HEADERS):
            include = f'#include "{header}"'
            self.assertEqual(code.count(include), 1)
            with self.subTest(omitted=header), self.assertRaises(AssertionError):
                self.assert_driver_contract(code.replace(include, "", 1))
        tail = (TIMED_SUITES[-1], *TRIP_SUITES, *ARRIVAL_SUITES)
        for first, second in zip(tail[:-1], tail[1:], strict=True):
            left, right = (f"::run_{name}_cases," for name in (first, second))
            pair = f"{left}\n\t\t{right}"
            self.assertEqual(code.count(pair), 1)
            with self.subTest(order=(second, first)), self.assertRaises(AssertionError):
                self.assert_driver_contract(code.replace(pair, f"{right}\n\t\t{left}", 1))
        for name in ARRIVAL_SUITES[-2:]:
            check = "if (!run_case())"
            self.assertEqual(code.count(check), 1)
            with self.subTest(ignored=name), self.assertRaises(AssertionError):
                self.assert_driver_contract(code.replace(
                    check, f"if (!run_case() && run_case != ::run_{name}_cases)", 1,
                ))
        trip = "::run_character_trip_cases,"
        for added in (
            trip, "::run_character_arrival_cases,", "::run_character_authored_donor_cases,",
        ):
            with self.subTest(extra=added), self.assertRaises(AssertionError):
                self.assert_driver_contract(code.replace(trip, f"{trip}\n\t\t{added}", 1))

        for before, after in (
            ("::run_cell_link_value_cases,\n\t\t::run_cell_link_barrier_cases,",
             "::run_cell_link_barrier_cases,\n\t\t::run_cell_link_value_cases,"),
            ("::run_cell_link_cycle_cases,\n\t\t::run_cell_timer_contrast_cases,",
             "::run_cell_timer_contrast_cases,\n\t\t::run_cell_link_cycle_cases,"),
            ("::run_cell_timer_contrast_cases,\n\t\t::run_timed_level_cases,",
             "::run_timed_level_cases,\n\t\t::run_cell_timer_contrast_cases,"),
            ("::run_timed_level_cases,\n\t\t::run_timed_level_rejection_cases,",
             "::run_timed_level_rejection_cases,\n\t\t::run_timed_level_cases,"),
            ("passed = false;", "passed = true;"),
            ("std::rethrow_exception(first_exception);", ""),
            ('"cell_link_authoring", run_link_authoring', '"cell_link_authoring", ::run_cell_link_authoring_cases'),
        ):
            self.assertEqual(code.count(before), 1)
            with self.subTest(changed=before), self.assertRaises(AssertionError):
                self.assert_driver_contract(code.replace(before, after, 1))

    def test_missing_resolver_cross_target_and_duplicate_provider_rejected(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        resolver = 'path.join(world, "authoring_reference.cpp"),'
        provider = 'path.join(world, "authoring_availability.cpp"),'
        dependency = 'add_deps("egp-world")'
        transfer = 'path.join(world, "persistent_transfer.cpp"),'
        sibling_header = 'path.join(fixtures, "replacement_sibling_cases.h"),'
        transfer_header = 'path.join(fixtures, "persistent_transfer_cases.h"),'
        for name, original, replacement in (
            ("omitted resolver", resolver, ""),
            ("omitted publisher", 'path.join(world, "authoring_publication.cpp"),', ""),
            ("omitted epoch header", f'path.join(fixtures, "{EPOCH_HEADER}"),', ""),
            ("omitted resume header", 'path.join(fixtures, "resume_publication_cases.h"),', ""),
            ("omitted edited header", 'path.join(fixtures, "edited_resume_cases.h"),', ""),
            ("omitted transfer provider", transfer, ""),
            ("omitted transfer header", 'path.join(world, "persistent_transfer.h"),', ""),
            ("omitted sibling wrapper", sibling_header, ""),
            ("omitted transfer wrapper", transfer_header, ""),
            ("omitted transfer helper", f'path.join(fixtures, "{TRANSFER_HELPER.name}"),', ""),
            ("omitted persistent link helper", f'path.join(fixtures, "{LINK_HELPER_HEADER}"),', ""),
            ("omitted abandon helper", f'path.join(fixtures, "{ABANDON_HELPER_HEADER}"),', ""),
            ("omitted travel wrapper", 'path.join(fixtures, "player_travel_cases.h"),', ""),
            ("omitted transition owner wrapper", 'path.join(fixtures, "transition_owner_cases.h"),', ""),
            ("omitted player provider", f'path.join(world, "{PLAYER_UNIT.name}"),', ""),
            ("omitted player header", f'path.join(world, "{PLAYER_UNIT.with_suffix(".h").name}"),', ""),
            ("omitted player binding wrapper", 'path.join(fixtures, "player_binding_cases.h"),', ""),
            ("duplicated transfer provider", transfer, f"{transfer}\n        {transfer}"),
            ("cross-target dependency", dependency, dependency + '\n    add_deps("egp-world-authoring-edits")'),
            ("duplicated provider", provider, f"{provider}\n        {provider}"),
            ("direct archive recompile", provider, f'{provider}\n        path.join(world, "world.cpp"),'),
        ):
            with self.subTest(name=name):
                self.assertEqual(body.count(original), 1)
                with self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(original, replacement, 1))
        swapped = body.replace(sibling_header, "SWAP", 1).replace(transfer_header, sibling_header, 1)
        swapped = swapped.replace("SWAP", transfer_header, 1)
        self.assertNotEqual(swapped, body)
        with self.assertRaises(AssertionError):
            self.assert_fragment_contract(swapped)


if __name__ == "__main__":
    unittest.main()
