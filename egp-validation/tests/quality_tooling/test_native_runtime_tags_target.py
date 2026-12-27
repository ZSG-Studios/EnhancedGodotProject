"""Source-only contract for the opt-in runtime-tags World target."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact


ROOT = Path(__file__).resolve().parents[3]
ENGINE = Path("egp-engine")
WORLD = ENGINE / "core/egp_world"
FIXTURES = Path("egp-validation/tests/native_world")
GRAPH = Path("egp-tools/xmake/native_world_runtime_tags.lua")
BASE_GRAPH = GRAPH.with_name("native_world.lua")
DRIVER = FIXTURES / "runtime_tags.cpp"
PRIOR_SUITES = (
    "runtime_tag_start", "runtime_tag_restore", "runtime_tag_capture", "runtime_tag_retirement",
    "restored_participant",
    "restored_sequence", "navigation_request", "sequence_epoch", "sequence_sibling", "sequence_reservations",
    "sequence_capture", "sequence_capture_refusal", "behavior_target", "sequence_sharing",
)
HEARING_SUITES = ("hearing_feed", "hearing_feed_owner", "restored_hearing_combined")
TERRAIN_SUITE = "terrain_sequence"
TERRAIN_CONTINUATIONS = (
    "terrain_sibling",
    "terrain_bound_sibling",
    "terrain_restored",
    "terrain_shared_sequence",
)
SUITES = PRIOR_SUITES + HEARING_SUITES + (TERRAIN_SUITE,) + TERRAIN_CONTINUATIONS
TERRAIN_START = len(PRIOR_SUITES) + len(HEARING_SUITES)
RUNTIME_UNITS = (
    "type_registry", "lifecycle", "component_store", "component_snapshot", "fixed_step",
    "system_graph", "tag_snapshot", "sparse_tags", "world_runtime",
)
RESTORE_UNITS = ("checkpoint", "runtime_restore")
CONTINUATION_UNITS = (
    "documents", "document_history", "behavior_sequence", "behavior_sequence_state", "restored_sequence",
    "cell_lifecycle", "level_transition", "navigation_request", "standalone", "standalone_sequence",
)
CAPTURE_UNITS = ("sequence_capture", "behavior_player")
HEARING_UNITS = ("hearing", "hearing_feed", "standalone_hearing", "restored_hearing")
DIRECT = tuple(WORLD / f"{unit}.cpp" for unit in (
    *RUNTIME_UNITS, *RESTORE_UNITS, *CONTINUATION_UNITS, *CAPTURE_UNITS, *HEARING_UNITS,
)) + (DRIVER,)
ARCHIVE = (WORLD / "world.cpp", WORLD / "scheduler.cpp")
FIXTURE_HEADERS = tuple(FIXTURES / f"{suite}_cases.h" for suite in SUITES)
DEBT_HEADER = FIXTURES / "participant_debt_cases.h"
HEARING_HELPERS = tuple(FIXTURES / f"{stem}_cases.h" for stem in ("restored_hearing", "restored_hearing_order"))
COMBINED_HEADER = FIXTURES / "restored_hearing_combined_cases.h"
COMBINED_CALLS = (
    "const bool forked = attempt(::run_restored_hearing_cases);",
    "const bool retry = isolated(cases::retry_and_isolation);",
    "const bool cursor = with_registry(cases::invalid_cursor);",
    "const bool graph = with_registry(cases::failed_dispatch);",
    "const bool order = attempt(::run_restored_hearing_order_cases);",
)
COMBINED_RESULT = "return forked && retry && cursor && graph && order;"
COMBINED_RETHROW = "if (failure) { std::rethrow_exception(failure); }"
HEADERS = tuple(WORLD / f"{unit}.h" for unit in (
    *RUNTIME_UNITS, "physics_participant", *RESTORE_UNITS,
    "component_state", "runtime_tag_policy", "tick_schedule",
    *CONTINUATION_UNITS, "behavior_player", "cell_resume", "cell_link_values", "authoring_reference",
    "cooked_scene", "field_migration", "scene_operations",
    "sequence_capture", "behavior_target", "hearing", "hearing_feed", "restored_hearing",
)) + FIXTURE_HEADERS[:5] + (DEBT_HEADER,) + FIXTURE_HEADERS[5:10] + (
    FIXTURES / "sequence_resume_cases.h", FIXTURES / "cell_cases.h",
) + FIXTURE_HEADERS[10:len(PRIOR_SUITES)] + (
    FIXTURES / "standalone_sequence_cases.h", FIXTURES / "behavior_sequence_cases.h",
) + FIXTURE_HEADERS[len(PRIOR_SUITES):TERRAIN_START] + HEARING_HELPERS + FIXTURE_HEADERS[TERRAIN_START:]
WORLD_HEADER = WORLD / "world.h"
TERRAIN_IDENTITY = WORLD / "terrain_identity.h"
ARCHIVE_HEADERS = tuple(path.with_suffix(".h") for path in ARCHIVE) + (TERRAIN_IDENTITY,)
ENTRY = r'path\.join\((?:world|root|fixtures),\s*"[^"\r\n]+"\)'
INCLUDE = r'^\s*#\s*include\s*"([^"]+)"'


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class RuntimeTagsTargetTests(unittest.TestCase):
    def target(self, source, name):
        matches = re.findall(rf'(?ms)^target\("{re.escape(name)}"\)\s*\n(.*?)^target_end\(\)', source)
        self.assertEqual(len(matches), 1, name)
        return matches[0]

    def paths(self, body, command):
        lists = re.findall(rf"(?m)^\s*{command}\(\s*({ENTRY}(?:\s*,\s*{ENTRY})*\s*,?)\s*\)", body)
        self.assertEqual(len(lists), 1, command)
        self.assertEqual(len(re.findall(rf"(?m)^\s*{command}\(", body)), 1, command)
        directories = {"world": WORLD, "root": Path(), "fixtures": FIXTURES}
        return tuple(directories[alias] / name for alias, name in
                     re.findall(r'path\.join\((world|root|fixtures),\s*"([^"]+)"\)', lists[0]))

    def assert_graph(self, source, archive_source):
        self.assertEqual(re.findall(r'(?m)^target\("([^"]+)"\)', source), ["egp-world-runtime-tags"])
        for alias, parent, relative in (
            ("engine", "root", "egp-engine"),
            ("world", "engine", "core/egp_world"),
            ("fixtures", "root", "egp-validation/tests/native_world"),
        ):
            self.assertIn(f'local {alias} = path.join({parent}, "{relative}")', source)
        self.assertIn('local root = path.absolute(path.join(os.scriptdir(), "../.."))', source)
        target = self.target(source, "egp-world-runtime-tags")
        self.assertEqual(re.findall(r'(?m)^\s*add_deps\("([^"]+)"\)', target), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", target)), 1)
        self.assertNotRegex(target, r"\b(?:add_packages|add_links|add_syslinks|includes)\(")
        self.assertIn('set_kind("binary")', target)

        archive = self.target(archive_source, "egp-world")
        self.assertIn('set_kind("static")', archive)
        self.assertIn("world_target()", archive)
        self.assertEqual(self.paths(archive, "add_files"), ARCHIVE)
        self.assertEqual(self.paths(target, "add_files"), DIRECT)
        self.assertEqual(self.paths(target, "add_headerfiles"), HEADERS)
        self.assertEqual(len(DIRECT), 28)
        self.assertEqual(len(set(DIRECT + ARCHIVE)), 30)
        self.assertEqual(len(set(HEADERS)), 66)

        for setting in (
            'set_default(false)', 'set_languages("cxx23")', 'set_exceptions("cxx")',
            'add_includedirs(engine)', 'add_cxxflags("-pthread")',
            'set_runtimes(is_mode("debug") and "MDd" or "MD")',
            'add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})',
        ):
            self.assertIn(setting, target)
            self.assertIn(setting, archive_source.split('target("egp-world")', 1)[0])
        self.assertIn('add_ldflags("-pthread")', target)

    def assert_driver(self, driver):
        self.assertEqual(tuple(re.findall(INCLUDE, driver, re.M)), tuple(path.name for path in FIXTURE_HEADERS))
        calls = re.findall(
            r'(?m)^\s*const bool ([a-z_]+) = run_suite\("([a-z_]+)", ::run_([a-z_]+)_cases\);$',
            driver,
        )
        self.assertEqual(calls, [(f"{suite}_passed", suite, suite) for suite in SUITES])
        self.assertEqual(re.findall(r"::run_([a-z_]+)_cases\b", driver), list(SUITES))
        self.assertEqual(len(re.findall(r"\brun_cases\(\)", driver)), 1)
        success = r"\s*&&\s*".join(f"{suite}_passed" for suite in SUITES)
        main = re.search(r"(?ms)^int main\s*\(\s*\)\s*\{(.*?)^\}", driver)
        self.assertIsNotNone(main)
        expected_calls = r"\s*".join(
            re.escape(f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);')
            for suite in SUITES
        )
        self.assertIsNotNone(re.fullmatch(
            rf"\s*{expected_calls}\s*return\s+{success}\s*\?\s*EXIT_SUCCESS\s*:\s*EXIT_FAILURE;\s*",
            main[1],
        ), "main must run all suites independently and return every result")
        self.assertEqual(
            re.findall(r'std::cout\s*<<\s*"([^"]+)"\s*<<\s*name\s*<<\s*": "', driver),
            ["native_world_runtime_tags: "],
        )
        self.assertRegex(driver, r"\bconst bool passed = run_cases\(\);")
        self.assertRegex(driver, r'passed \? "PASS" : "FAIL"[^;]*;\s*return passed;')
        self.assertRegex(driver, r'(?s)catch \(\.\.\.\) \{[^}]*: FAIL \(unexpected exception\)\\n";\s*return false;')

    def test_exact_graph_and_archive(self):
        self.assert_graph(read(GRAPH), read(BASE_GRAPH))

    def reached_headers(self, units, read_source):
        pending = list(units)
        visited = set()
        while pending:
            source = pending.pop()
            if source in visited:
                continue
            visited.add(source)
            for name in re.findall(INCLUDE, read_source(source), re.M):
                self.assertNotIn("\\", name)
                self.assertFalse(Path(name).is_absolute())
                self.assertNotIn("..", Path(name).parts)
                header = next((path for path in (source.parent / name, ENGINE / name)
                               if (ROOT / path).is_file()), None)
                self.assertIsNotNone(header, f"{source}: missing include {name}")
                self.assertTrue(header.is_relative_to(WORLD) or header.is_relative_to(FIXTURES))
                pending.append(header)
        return visited.difference(units)

    def assert_header_closure(self, read_source=read):
        reached = self.reached_headers(DIRECT + ARCHIVE, read_source)
        self.assertEqual(len(reached), 69)
        self.assertCountEqual(reached, HEADERS + ARCHIVE_HEADERS)
        self.assertCountEqual(self.reached_headers(ARCHIVE, read_source), ARCHIVE_HEADERS)
        self.assertNotIn(TERRAIN_IDENTITY, HEADERS)
        self.assertEqual(re.findall(INCLUDE, read_source(WORLD_HEADER), re.M).count(TERRAIN_IDENTITY.name), 1)
        self.assertCountEqual(
            re.findall(r'^\s*#\s*include\s*([<"][^>"\r\n]+[>"])', read_source(TERRAIN_IDENTITY), re.M),
            ["<array>", "<cstdint>"],
        )

    def test_listed_headers_match_actual_local_include_closure(self):
        self.assert_header_closure()

    def test_rejects_terrain_identity_omission_substitution_and_vendor_edge(self):
        world = read(WORLD_HEADER)
        edge = '#include "terrain_identity.h"'
        self.assertEqual(world.count(edge), 1)
        for replacement in ("", '#include "timers.h"', f"{edge}\n{edge}"):
            with self.subTest(replacement=replacement):
                mutated = world.replace(edge, replacement, 1)

                def read_mutated(path):
                    return mutated if path == WORLD_HEADER else read(path)

                if replacement == '#include "timers.h"':
                    self.assertEqual(len(self.reached_headers(DIRECT + ARCHIVE, read_mutated)), 69)
                with self.assertRaises(AssertionError):
                    self.assert_header_closure(read_mutated)

        def read_with_vendor(path):
            source = read(path)
            return source + "\n#include <FastNoise/FastNoise.h>\n" if path == TERRAIN_IDENTITY else source

        with self.assertRaises(AssertionError):
            self.assert_header_closure(read_with_vendor)

    def test_rejects_terrain_identity_as_a_direct_declaration(self):
        graph = read(GRAPH)
        self.assertEqual(graph.count("add_headerfiles("), 1)
        explicit = graph.replace("add_headerfiles(", 'add_headerfiles(path.join(world, "terrain_identity.h"),', 1)
        with self.assertRaises(AssertionError):
            self.assert_graph(explicit, read(BASE_GRAPH))

    def test_terrain_sequence_header_follows_the_hearing_driver_and_manifest_tails(self):
        driver = read(DRIVER)
        preceding = '#include "restored_hearing_combined_cases.h"'
        include = f'#include "{TERRAIN_SUITE}_cases.h"'
        tail = f"{preceding}\n{include}"
        self.assertEqual(driver.count(tail), 1)
        for replacement in (preceding, f"{include}\n{preceding}", f"{tail}\n{include}"):
            with self.subTest(driver_tail=replacement), self.assertRaises(AssertionError):
                self.assert_driver(driver.replace(tail, replacement, 1))

        graph, archive = read(GRAPH), read(BASE_GRAPH)
        helper = 'path.join(fixtures, "restored_hearing_order_cases.h")'
        header = f'path.join(fixtures, "{TERRAIN_SUITE}_cases.h")'
        tail = rf"{re.escape(helper)},\s*{re.escape(header)}"
        self.assertEqual(len(re.findall(tail, graph)), 1)
        for replacement in (helper, f"{header},\n        {helper}", f"{helper},\n        {header},\n        {header}"):
            with self.subTest(manifest_tail=replacement), self.assertRaises(AssertionError):
                self.assert_graph(re.sub(tail, lambda _: replacement, graph, count=1), archive)

    def test_rejects_thin_extra_or_reordered_terrain_suffix_headers(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        driver = read(DRIVER)
        previous_suite = TERRAIN_SUITE
        for suite in TERRAIN_CONTINUATIONS:
            for source, entry, separator, check in (
                (graph, 'path.join(fixtures, "{}_cases.h")', ",\n        ",
                 lambda text: self.assert_graph(text, archive)),
                (driver, '#include "{}_cases.h"', "\n", self.assert_driver),
            ):
                previous = entry.format(previous_suite)
                current = entry.format(suite)
                extra = entry.format("terrain_unregistered")
                self.assertEqual(source.count(previous), 1)
                self.assertEqual(source.count(current), 1)
                self.assertNotIn(extra, source)
                swapped = source.replace(previous, "__PREVIOUS__", 1).replace(current, previous, 1)
                for defect, mutated in (
                    ("missing", source.replace(separator + current, "", 1)),
                    ("extra", source.replace(current, current + separator + extra, 1)),
                    ("wrong fixture", source.replace(current, extra, 1)),
                    ("duplicate", source.replace(current, current + separator + current, 1)),
                    ("reordered", swapped.replace("__PREVIOUS__", current, 1)),
                ):
                    with self.subTest(suite=suite, entry=entry, defect=defect):
                        self.assertNotEqual(mutated, source)
                        with self.assertRaises(AssertionError):
                            check(mutated)
            previous_suite = suite

    def test_required_wrappers_and_ordered_markers(self):
        self.assert_driver(read(DRIVER))
        for suite, header in zip(SUITES, FIXTURE_HEADERS, strict=True):
            with self.subTest(suite=suite):
                wrappers = [f"run_{suite}_cases"]
                if suite == "restored_participant":
                    wrappers.insert(0, "run_original_cases")
                self.assertEqual(
                    re.findall(r"(?m)^inline bool (run_[a-z_]+_cases)\(\)\s*\{", read(header)),
                    wrappers,
                )

    def assert_combined_hearing_wrapper(self, source):
        self.assertEqual(tuple(re.findall(INCLUDE, source, re.M)), tuple(path.name for path in HEARING_HELPERS))
        wrapper = body(compact(source), "inline bool run_restored_hearing_combined_cases()")
        prefix = compact("""
            namespace cases = egp::native_world_test::restored_hearing_cases;
            namespace capture = egp::native_world_test::sequence_capture_cases;
            std::exception_ptr failure;
        """)
        attempt = "const auto attempt = [&](auto run)"
        isolated = "const auto isolated = [&](auto check)"
        with_registry = "const auto with_registry = [&](auto check)"
        self.assertEqual(body(wrapper, attempt), compact("""
            try { return run(); }
            catch (...) { if (!failure) { failure = std::current_exception(); } return false; }
        """))
        self.assertEqual(body(wrapper, isolated), compact("""
            return attempt([&] {
                egp::Standalone donor;
                if (!capture::launch(donor, capture::Route::Normal)) { return false; }
                const auto image = donor.capture_sequences();
                donor.stop();
                return image && check(*image);
            });
        """))
        self.assertEqual(body(wrapper, with_registry), compact("""
            return isolated([&](const egp::SequenceCapture &image) {
                egp::TypeRegistry types;
                return types.register_type(capture::marker) == egp::RegistrationResult::Added &&
                       types.register_type(capture::unused) == egp::RegistrationResult::Added &&
                       types.freeze() && check(types, image);
            });
        """))
        helpers = "".join(compact(signature) + "{" + body(wrapper, signature) + "};"
                          for signature in (attempt, isolated, with_registry))
        suffix = compact("".join((*COMBINED_CALLS, COMBINED_RETHROW, COMBINED_RESULT)))
        self.assertEqual(wrapper, prefix + helpers + suffix)

    def test_combined_hearing_requires_all_five_independent_checks(self):
        source = read(COMBINED_HEADER)
        self.assert_combined_hearing_wrapper(source)
        rethrow = "if (failure) {\n\t\tstd::rethrow_exception(failure);\n\t}"
        mutations = []
        for result, call in zip(("forked", "retry", "cursor", "graph", "order"), COMBINED_CALLS, strict=True):
            mutations.extend((
                (call, ""),
                (call, f"{call} if (!{result}) {{ return false; }}"),
                (COMBINED_RESULT, COMBINED_RESULT.replace(result, "true")),
            ))
        mutations.extend((
            (COMBINED_CALLS[1], "const bool retry = forked && isolated(cases::retry_and_isolation);"),
            (COMBINED_CALLS[4] + "\n\t" + rethrow, rethrow + "\n\t" + COMBINED_CALLS[4]),
            (rethrow, ""),
            ("return attempt([&] {", "return [&] {"),
            ("return isolated([&](const egp::SequenceCapture &image) {", "return [&] {"),
            ("return image && check(*image);", "return image && !failure && check(*image);"),
            ("types.freeze() && check(types, image)", "types.freeze() && !failure && check(types, image)"),
            ("failure = std::current_exception();", "std::rethrow_exception(std::current_exception());"),
        ))
        for before, after in mutations:
            with self.subTest(original=before, replacement=after):
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_combined_hearing_wrapper(source.replace(before, after, 1))

    def assert_public_participant(self, neutral, restore, fixture):
        self.assertRegex(neutral, r"(?m)^class PhysicsParticipant\s*\{")
        self.assertEqual(re.findall(INCLUDE, restore, re.M).count("physics_participant.h"), 1)
        self.assertNotRegex(restore, r"(?m)^class PhysicsParticipant\s*\{")
        self.assertCountEqual(re.findall(INCLUDE, fixture, re.M), ["core/egp_world/runtime_restore.h", DEBT_HEADER.name])
        self.assertRegex(fixture, r"(?m)^class Observer final\s*:\s*public\s+(?:egp::)?PhysicsParticipant\s*\{")

    def test_restored_fixture_derives_from_public_neutral_interface(self):
        self.assert_public_participant(
            read(WORLD / "physics_participant.h"),
            read(WORLD / "runtime_restore.h"),
            read(FIXTURES / "restored_participant_cases.h"),
        )

    def test_rejects_missing_neutral_declaration_or_public_derivation(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        entry = 'path.join(world, "physics_participant.h")'
        self.assertEqual(graph.count(entry), 1)
        for replacement in ("", f",\n{entry},\n{entry}"):
            changed = re.sub(r",\s*" + re.escape(entry), replacement, graph, count=1)
            self.assertNotEqual(changed, graph)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_graph(changed, archive)

        neutral = read(WORLD / "physics_participant.h")
        restore = read(WORLD / "runtime_restore.h")
        fixture = read(FIXTURES / "restored_participant_cases.h")
        direct = '#include "core/egp_world/runtime_restore.h"'
        public_edge = '#include "physics_participant.h"'
        for defect, sources in (
            ("restore stops including neutral header", (neutral, restore.replace(public_edge, "", 1), fixture)),
            ("restore redefines interface", (neutral, restore + "\nclass PhysicsParticipant {};\n", fixture)),
            ("fixture bypasses restore header",
             (neutral, restore, fixture.replace(direct, '#include "core/egp_world/physics_participant.h"', 1))),
            ("fixture derives privately",
             (neutral, restore, fixture.replace("public PhysicsParticipant", "private PhysicsParticipant", 1))),
            ("neutral definition missing",
             (neutral.replace("class PhysicsParticipant", "class OtherParticipant", 1), restore, fixture)),
        ):
            with self.subTest(defect=defect):
                self.assertNotEqual(sources, (neutral, restore, fixture))
                with self.assertRaises(AssertionError):
                    self.assert_public_participant(*sources)

    def assert_nested_debt_result(self, source):
        source = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
        wrapper = re.search(r"(?ms)^inline bool run_restored_participant_cases\(\)\s*\{(.*?)^\}", source)
        self.assertIsNotNone(wrapper)
        self.assertEqual(re.findall(INCLUDE, source, re.M).count(DEBT_HEADER.name), 1)
        self.assertIsNotNone(re.fullmatch(
            r"\s*const bool (\w+)\s*=\s*egp::native_world_test::restored_participant_cases::run_original_cases\(\);"
            r"\s*const bool (\w+)\s*=\s*::run_participant_debt_cases\(\);"
            r"\s*return\s+\1\s*&&\s*\2\s*;\s*",
            wrapper[1],
        ), "both restored and debt cases must execute independently and feed the fifth result")
        original = re.search(r"(?ms)^inline bool run_original_cases\(\)\s*\{(.*?)^\}", source)
        self.assertIsNotNone(original)
        self.assertEqual(re.findall(r"check\(Case::(\w+),", original[1]), [
            "attached", "absent", "zero_late", "paused_late", "reject_bind", "reject_graph",
            "throw_bind", "throw_commit", "reject_commit",
        ])

    def assert_debt_proof(self, source):
        code = re.sub(r"\s+", "", re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S))
        clock = ("returnclock.duration()==10&&clock.scheduled()==2&&clock.begun()==begun&&"
                 "clock.completed()==1&&clock.outstanding()==1&&clock.remainder()==7;")
        ordered = (
            clock,
            "trace.saw_retirement=",
            "tick==2&&clock&&!clock->paused()&&indebted(*clock,2)&&",
            "trace.jobs==1&&trace.input_valid&&!trace.worker.expired()&&",
            "world.size()==1&&world.alive(root)&&!world.alive(leaf)&&"
            "world.retired_ids()==std::vector<StableId>{20};returnfalse;",
            "++trace.releases;trace.released_after_join=",
            "trace.worker.expired()&&clock&&indebted(*clock,2)&&scene&&scene->alive(root)&&!scene->alive(leaf);",
            "std::make_unique<FixedStep>(10,1)",
            "!clock->advance(27)||clock->begin_tick()!=1",
            "pool.stop();clock->pause();",
            "saved=source.capture(clock->completed());",
            "RestoredRuntime::create(registry,*saved,clock,1,",
            "thread_localautolifetime=std::make_shared<int>(0);trace.worker=lifetime;",
            "input.tick==2&&input.delta==10&&input.snapshot==saved->records;"
            "returnCommands{Destroy{20}};",
            "&runtime->clock()!=identity||!runtime->world()||runtime->world()->alive(original)",
            "!runtime->advance(0)||!runtime->clock().paused()||!indebted(runtime->clock(),1)||"
            "trace.binds!=1||trace.jobs||trace.commits||trace.releases||runtime->capture()!=saved){returnfalse;}",
            "runtime->resume();if(runtime->advance(0)||!trace.saw_retirement||!trace.released_after_join||"
            "trace.releases!=1||runtime->running()||runtime->world()||runtime->components()||"
            "runtime->capture()||!indebted(runtime->clock(),2)){returnfalse;}",
            "if(runtime->advance(0)||runtime->advance(10)||runtime->capture()||"
            "!indebted(runtime->clock(),2)){returnfalse;}",
            "runtime.reset();returntrace.binds==1&&trace.jobs==1&&trace.commits==1&&trace.releases==1;",
            "inlineboolrun_participant_debt_cases(){"
            "if(!egp::native_world_test::participant_debt_cases::exercise())",
            "returnfalse;}returntrue;}",
        )
        for token in ordered:
            _, found, code = code.partition(token)
            self.assertTrue(found, f"missing or misordered debt guard: {token}")

    def test_graph_declares_the_nested_debt_header_once(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        self.assert_graph(graph, archive)
        entry = 'path.join(fixtures, "participant_debt_cases.h")'
        self.assertEqual(graph.count(entry), 1)
        for replacement in ("", f",\n{entry},\n{entry}"):
            changed = re.sub(r",\s*" + re.escape(entry), replacement, graph, count=1)
            self.assertNotEqual(changed, graph)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_graph(changed, archive)

    def test_debt_is_required_under_the_fifth_result(self):
        restored = read(FIXTURES / "restored_participant_cases.h")
        self.assert_nested_debt_result(restored)
        for before, after in (
            ('#include "participant_debt_cases.h"', ""),
            ("run_original_cases();", "run_original_cases() && false;"),
            ("::run_participant_debt_cases()", "true"),
            ("::run_participant_debt_cases()", "(::run_participant_debt_cases(), true)"),
            ("::run_participant_debt_cases()", "original_passed && ::run_participant_debt_cases()"),
            ("return original_passed && debt_passed;", "return original_passed;"),
            ('check(Case::reject_commit, "terminal commit refusal")', "true"),
        ):
            with self.subTest(after=after):
                self.assertEqual(restored.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_nested_debt_result(restored.replace(before, after, 1))

    def test_debt_rejection_and_guard_omissions_are_detected(self):
        source = read(DEBT_HEADER)
        self.assert_debt_proof(source)
        for before, after in (
            ("runtime->capture() != saved", "false"),
            ("return Commands{ Destroy{ 20 } };", "return Commands{};"),
            ("world.retired_ids() == std::vector<StableId>{ 20 }", "true"),
            ("return false; // Reject after", "return true; // Reject after"),
            ("trace.worker.expired() && clock && indebted(*clock, 2)", "clock && indebted(*clock, 2)"),
            ("!trace.saw_retirement || !trace.released_after_join", "false"),
            ("runtime->advance(0) || runtime->advance(10)", "runtime->advance(0)"),
            ("clock.outstanding() == 1 && clock.remainder() == 7", "clock.outstanding() == 1"),
            ("trace.commits == 1 && trace.releases == 1", "trace.commits == 1"),
            ("if (!egp::native_world_test::participant_debt_cases::exercise())", "if (false)"),
        ):
            with self.subTest(before=before):
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_debt_proof(source.replace(before, after, 1))

    def test_rejects_duplicate_missing_and_archived_direct_units(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        entry = 'path.join(world, "checkpoint.cpp"),'
        self.assertEqual(graph.count(entry), 1)
        for replacement in ("", f"{entry}\n{entry}", 'path.join(world, "world.cpp"),'):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_graph(graph.replace(entry, replacement, 1), archive)
        inherited = 'path.join(world, "scheduler.cpp")'
        self.assertEqual(archive.count(inherited), 1)
        world = 'path.join(world, "world.cpp")'
        swapped = archive.replace(world, "__WORLD_SOURCE__", 1).replace(inherited, world, 1)
        for defect, candidate in (
            ("duplicate", archive.replace(inherited, world, 1)),
            ("reordered", swapped.replace("__WORLD_SOURCE__", inherited, 1)),
        ):
            with self.subTest(archive=defect), self.assertRaises(AssertionError):
                self.assert_graph(graph, candidate)

    def test_rejects_missing_duplicate_and_reordered_retirement_header(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        capture = 'path.join(fixtures, "runtime_tag_capture_cases.h")'
        retirement = 'path.join(fixtures, "runtime_tag_retirement_cases.h")'
        self.assertIn(capture, graph)
        self.assertIn(retirement, graph)
        reordered = graph.replace(capture, "CAPTURE_HEADER", 1).replace(retirement, capture, 1)
        reordered = reordered.replace("CAPTURE_HEADER", retirement, 1)
        for defect, changed in (
            ("missing", re.sub(r',\s*' + re.escape(retirement), "", graph, count=1)),
            ("duplicate", graph.replace(retirement, f"{retirement},\n{retirement}", 1)),
            ("reordered", reordered),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_graph(changed, archive)

    def test_rejects_missing_duplicate_reordered_and_wrong_markers(self):
        driver = read(DRIVER)
        start = 'const bool runtime_tag_start_passed = run_suite("runtime_tag_start", ::run_runtime_tag_start_cases);'
        retirement = (
            'const bool runtime_tag_retirement_passed = '
            'run_suite("runtime_tag_retirement", ::run_runtime_tag_retirement_cases);'
        )
        self.assertEqual(driver.count(start), 1)
        self.assertEqual(driver.count(retirement), 1)
        reordered = driver.replace(start, "FIRST_SUITE", 1).replace(retirement, start, 1)
        reordered = reordered.replace("FIRST_SUITE", retirement, 1)
        for defect, changed in (
            ("missing", driver.replace(retirement, "", 1)),
            ("duplicate", driver.replace(retirement, f"{retirement}\n{retirement}", 1)),
            ("reordered", reordered),
            ("marker", driver.replace('"runtime_tag_retirement",', '"runtime_tag_capture",', 1)),
            ("retirement omitted from exit", driver.replace(" && runtime_tag_retirement_passed", "", 1)),
            ("throw treated as pass", driver.replace("return false;", "return true;", 1)),
        ):
            with self.subTest(defect=defect), self.assertRaises(AssertionError):
                self.assert_driver(changed)

    def test_rejects_missing_duplicate_and_reordered_participant_header(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        retirement = 'path.join(fixtures, "runtime_tag_retirement_cases.h")'
        participant = 'path.join(fixtures, "restored_participant_cases.h")'
        self.assertEqual(graph.count(retirement), 1)
        self.assertEqual(graph.count(participant), 1)
        reordered = graph.replace(retirement, "RETIREMENT_HEADER", 1).replace(participant, retirement, 1)
        for defect, changed in (
            ("missing", re.sub(r",\s*" + re.escape(participant), "", graph, count=1)),
            ("duplicate", graph.replace(participant, f"{participant},\n{participant}", 1)),
            ("reordered", reordered.replace("RETIREMENT_HEADER", participant, 1)),
        ):
            with self.subTest(defect=defect):
                self.assertNotEqual(changed, graph)
                with self.assertRaises(AssertionError):
                    self.assert_graph(changed, archive)

    def test_rejects_missing_misordered_or_ignored_participant_call(self):
        driver = read(DRIVER)
        include = '#include "restored_participant_cases.h"'
        retirement = (
            'const bool runtime_tag_retirement_passed = '
            'run_suite("runtime_tag_retirement", ::run_runtime_tag_retirement_cases);'
        )
        call = 'run_suite("restored_participant", ::run_restored_participant_cases)'
        participant = f"const bool restored_participant_passed = {call};"
        reordered = driver.replace(retirement, "RETIREMENT_CALL", 1).replace(participant, retirement, 1)
        self.assertNotEqual(reordered, driver)
        with self.assertRaises(AssertionError):
            self.assert_driver(reordered.replace("RETIREMENT_CALL", participant, 1))
        for before, after in (
            (include, ""),
            (include, f"{include}\n{include}"),
            (participant, ""),
            (participant, f"{participant}\n{participant}"),
            ("::run_restored_participant_cases", "::run_runtime_tag_retirement_cases"),
            ('"restored_participant",', '"runtime_tag_retirement",'),
            (participant, f"if (runtime_tag_retirement_passed) {{\n{participant}\n}}"),
            (call, f"({call}, true)"),
            (" && restored_participant_passed", ""),
            ("return passed;", "return true;"),
        ):
            with self.subTest(before=before, after=after):
                self.assertEqual(driver.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.assert_driver(driver.replace(before, after, 1))

    def test_rejects_missing_duplicate_or_reordered_continuation_paths(self):
        graph, archive = read(GRAPH), read(BASE_GRAPH)
        self.assert_graph(graph, archive)
        for first, second in (
            ('path.join(world, "behavior_sequence.cpp")', 'path.join(world, "behavior_sequence_state.cpp")'),
            ('path.join(fixtures, "restored_sequence_cases.h")', 'path.join(fixtures, "participant_debt_cases.h")'),
            ('path.join(fixtures, "sequence_resume_cases.h")', 'path.join(fixtures, "cell_cases.h")'),
            ('path.join(world, "sequence_capture.cpp")', 'path.join(world, "behavior_player.cpp")'),
            ('path.join(world, "behavior_player.cpp")', 'path.join(fixtures, "runtime_tags.cpp")'),
            ('path.join(world, "sequence_capture.h")', 'path.join(world, "behavior_target.h")'),
            ('path.join(world, "behavior_target.h")', 'path.join(fixtures, "runtime_tag_start_cases.h")'),
            ('path.join(world, "cell_link_values.h")', 'path.join(world, "authoring_reference.h")'),
            ('path.join(world, "authoring_reference.h")', 'path.join(world, "cooked_scene.h")'),
            ('path.join(fixtures, "sequence_capture_cases.h")', 'path.join(fixtures, "cell_cases.h")'),
            ('path.join(fixtures, "sequence_capture_refusal_cases.h")', 'path.join(fixtures, "sequence_capture_cases.h")'),
            ('path.join(fixtures, "behavior_target_cases.h")', 'path.join(fixtures, "sequence_capture_refusal_cases.h")'),
            ('path.join(fixtures, "sequence_sharing_cases.h")', 'path.join(fixtures, "behavior_target_cases.h")'),
            ('path.join(fixtures, "standalone_sequence_cases.h")', 'path.join(fixtures, "sequence_sharing_cases.h")'),
            ('path.join(fixtures, "behavior_sequence_cases.h")', 'path.join(fixtures, "standalone_sequence_cases.h")'),
        ):
            self.assertEqual(graph.count(first), 1)
            self.assertEqual(graph.count(second), 1)
            swapped = graph.replace(first, "__FIRST_PATH__", 1).replace(second, first, 1)
            for defect, changed in (
                ("missing", re.sub(r",\s*" + re.escape(first), "", graph, count=1)),
                ("duplicate", graph.replace(first, f"{first},\n{first}", 1)),
                ("reordered", swapped.replace("__FIRST_PATH__", second, 1)),
            ):
                with self.subTest(path=first, defect=defect):
                    self.assertNotEqual(changed, graph)
                    with self.assertRaises(AssertionError):
                        self.assert_graph(changed, archive)

    def test_behavior_target_and_sharing_fail_independently(self):
        driver = read(DRIVER)
        pair = r"behavior_target_passed\s*&&\s*sequence_sharing_passed"
        self.assertEqual(len(re.findall(pair, driver)), 1)
        for failing, other in (("behavior_target", "sequence_sharing"), ("sequence_sharing", "behavior_target")):
            for replacement in (
                f"({failing}_passed || {other}_passed)",
                f"(!{failing}_passed && {other}_passed)",
                f"{other}_passed",
            ):
                with self.subTest(failing=failing, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_driver(re.sub(pair, replacement, driver, count=1))

    def test_capture_helpers_keep_the_legacy_policy_link_path(self):
        helper = FIXTURES / "standalone_sequence_cases.h"
        for suite in ("sequence_capture", "sequence_capture_refusal"):
            with self.subTest(suite=suite):
                self.assertEqual(re.findall(INCLUDE, read(FIXTURES / f"{suite}_cases.h"), re.M).count(helper.name), 1)

        def assert_legacy_policy(source):
            policy = re.search(r"(?ms)^inline bool policies\(\) \{(.*?)^\}", source)
            self.assertIsNotNone(policy)
            self.assertRegex(policy[1], r"legacy\.start_cooked_with_players\([^;]*?\)\s*\|\|\s*!closed\(legacy\)")
            self.assertIn("metadata.start_cooked(", policy[1])

        source = read(helper)
        assert_legacy_policy(source)
        for replacement in ("false", "legacy.start_cooked(*product, settings(1, Route::Normal))"):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                assert_legacy_policy(source.replace(
                    "legacy.start_cooked_with_players(*product, settings(1, Route::Normal))", replacement, 1,
                ))

    def test_rejects_missing_duplicate_reordered_ignored_or_wrong_continuation_results(self):
        driver = read(DRIVER)
        self.assert_driver(driver)
        previous = "restored_participant"
        for suite in SUITES[5:]:
            wrapper = f"::run_{suite}_cases"
            call = f'run_suite("{suite}", {wrapper})'
            declaration = f"const bool {suite}_passed = {call};"
            prior = f'const bool {previous}_passed = run_suite("{previous}", ::run_{previous}_cases);'
            swapped = driver.replace(prior, "__PRIOR_SUITE__", 1).replace(declaration, prior, 1)
            for defect, changed in (
                ("missing", driver.replace(declaration, "", 1)),
                ("duplicate", driver.replace(declaration, f"{declaration}\n{declaration}", 1)),
                ("reordered", swapped.replace("__PRIOR_SUITE__", declaration, 1)),
                ("wrong wrapper", driver.replace(wrapper, f"::run_{previous}_cases", 1)),
                ("short-circuited", driver.replace(call, f"{previous}_passed && {call}", 1)),
                ("result forced true", driver.replace(call, f"({call}, true)", 1)),
                ("omitted from exit", re.sub(rf"\s+&&\s*{suite}_passed\b", "", driver, count=1)),
            ):
                with self.subTest(suite=suite, defect=defect):
                    self.assertNotEqual(changed, driver)
                    with self.assertRaises(AssertionError):
                        self.assert_driver(changed)
            previous = suite


if __name__ == "__main__":
    unittest.main()
