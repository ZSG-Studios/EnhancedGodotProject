"""Source contract for the opt-in ordinary Session Pump proof."""

from pathlib import Path
import re
import unittest

import test_native_world_graph as world_graph


TARGET = "egp-world-session-pump"
FRAGMENT = world_graph.graph("session_pump")
DRIVER = world_graph.FIXTURES / "session_pump_main.cpp"
FIXTURE = world_graph.FIXTURES / "session_pump_cases.h"
FAILURE_FIXTURE = world_graph.FIXTURES / "session_pump_failure_cases.h"
HOST_FIXTURE = world_graph.FIXTURES / "session_host_cases.h"
HOST_60_FIXTURE = world_graph.FIXTURES / "session_host_60_cases.h"
BATCH_FIXTURE = world_graph.FIXTURES / "session_batch_cases.h"
TERMINAL_FIXTURE = world_graph.FIXTURES / "session_host_terminal_cases.h"
HOST_BATCH_FIXTURE = world_graph.FIXTURES / "session_host_batch_cases.h"
WORLD = world_graph.WORLD
BATCH_SOURCES = ("runtime_timers", "timers", "runtime_restore", "checkpoint", "component_snapshot", "document_history")
BATCH_HEADERS = (
    "session_batch_timers", "runtime_timers", "timers", "step_timeline", "runtime_restore",
    "tick_schedule", "checkpoint", "component_snapshot", "scene_operations",
)
SOURCES = [
    WORLD / f"{name}.cpp" for name in (
        "session_pump", "session_host", "session_host_60", "standalone", "documents", "world_runtime", "tag_snapshot",
        "sparse_tags", "fixed_step", "lifecycle", "system_graph", "type_registry",
        "component_store", "presentation", "change_set", "transform", "query",
        *BATCH_SOURCES,
    )
] + [DRIVER]
HEADERS = [
    WORLD / f"{name}.h" for name in (
        "session_pump", "session_host", "session_host_60", "standalone", "behavior_player", "cooked_scene", "document_history",
        "documents", "field_migration", "world_runtime", "physics_participant", "runtime_tag_policy",
        "tag_snapshot", "sparse_tags", "fixed_step", "lifecycle", "system_graph", "type_registry",
        "component_store", "component_state", "presentation", "change_set", "transform", "query",
        *BATCH_HEADERS,
    )
] + [FIXTURE, FAILURE_FIXTURE, HOST_FIXTURE, HOST_60_FIXTURE, BATCH_FIXTURE, TERMINAL_FIXTURE, HOST_BATCH_FIXTURE]
ARCHIVE = [WORLD / "world.cpp", WORLD / "scheduler.cpp"]
IMPLICIT = {WORLD / "world.h", WORLD / "scheduler.h", WORLD / "terrain_identity.h"}
INCLUDE = f'includes("{FRAGMENT.as_posix()}")'
TRANSITION = 'includes("egp-tools/xmake/native_world_transition.lua")'
EDITOR_INPUT = 'includes("egp-tools/xmake/native_world_editor_input.lua")'
ARCHIVE_INCLUDE = 'includes("egp-tools/xmake/native_world.lua")'
REGISTRATION = r"egp-world-session-pump|native_world_session_pump|session_pump_main\.cpp"
SETTINGS = """
    set_kind("binary")
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    add_deps("egp-world")
    if is_plat("linux") then
        add_cxxflags("-pthread")
        add_ldflags("-pthread")
    elseif is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "World proof requires native Windows x64 or Linux x86_64")
    end)
"""


class SessionPumpManifestTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def target_body(self):
        return self.graph.targets("session_pump", [TARGET])[TARGET]

    def assert_contract(self, body, archive_body):
        direct = self.graph.entries(body, "add_files", SOURCES)
        declared = self.graph.entries(body, "add_headerfiles", HEADERS)
        archive = self.graph.entries(archive_body, "add_files", ARCHIVE)
        self.assertEqual(direct, SOURCES)
        self.assertEqual(declared, HEADERS)
        self.assertEqual(archive, ARCHIVE)
        self.assertEqual(re.findall(r'\bset_kind\("([^"]+)"\)', archive_body), ["static"])
        self.assertFalse(set(direct).intersection(archive))
        self.assertEqual((len(direct), len(archive), len(declared)), (24, 2, 40))
        self.assertEqual(len({p.name for p in direct + archive}), 26)
        manifest_lists = r'\badd_(?:files|headerfiles)\s*\((?:\s*path\.join\([^)]*\)\s*,?)+\s*\)'
        settings, lists = re.subn(manifest_lists, "", body)
        self.assertEqual(lists, 2)
        self.assertEqual(" ".join(settings.split()), " ".join(SETTINGS.split()))

    def assert_root_isolation(self, root):
        world = re.search(
            r'^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n'
            r'(.*?)^[ \t]*return[ \t]*\nend\b',
            root, re.M | re.S,
        )
        self.assertIsNotNone(world)
        self.assertLess(world.end(), root.index('add_rules("egp.pathmap")'))
        self.assertNotRegex(root[:world.start()] + root[world.end():], REGISTRATION)
        branch = world[1]
        self.assertEqual(len(re.findall(REGISTRATION, branch)), 1)
        includes = re.findall(r'^[ \t]*(includes\("[^"]+"\))[ \t]*$', branch, re.M)
        self.assertEqual(re.sub(r'^[ \t]*includes\("[^"]+"\)[ \t]*$', "", branch, flags=re.M).strip(), "")
        self.assertEqual(includes.count(INCLUDE), 1)
        slot = includes.index(INCLUDE)
        self.assertGreater(slot, 0)
        self.assertEqual(includes[slot - 1:slot + 2], [TRANSITION, INCLUDE, EDITOR_INPUT])
        self.assertIn(ARCHIVE_INCLUDE, includes[:slot])

    def assert_driver_includes(self, driver):
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, driver, re.M),
                         [FIXTURE.name, FAILURE_FIXTURE.name, HOST_FIXTURE.name, HOST_60_FIXTURE.name,
                          BATCH_FIXTURE.name, TERMINAL_FIXTURE.name, HOST_BATCH_FIXTURE.name])

    def test_exact_provider_archive_and_quoted_header_closure(self):
        self.assertNotRegex(world_graph.lua(FRAGMENT), r"\b(?:includes|import)\s*\(")
        body = self.target_body()
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assert_contract(body, archive)
        driver = world_graph.cpp(DRIVER)
        self.assert_driver_includes(driver)
        calls = re.findall(r'run_suite\("([^"]+)",\s*::(run_\w+)\)', driver)
        self.assertEqual(calls, [("session_pump", "run_session_pump_cases"),
                                 ("session_pump_failure", "run_session_pump_failure_cases"),
                                 ("session_host", "run_session_host_cases"),
                                 ("session_host_60", "run_session_host_60_cases"),
                                 ("session_batch", "run_session_batch_cases"),
                                 ("session_host_terminal", "run_session_host_terminal_cases"),
                                 ("session_host_batch", "run_session_host_batch_cases")])
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(FAILURE_FIXTURE), re.M),
                         ["core/egp_world/session_pump.h"])
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(FIXTURE), re.M),
                         ["core/egp_world/presentation.h", "core/egp_world/session_pump.h"])
        for path, includes in (
            (WORLD / "session_host.cpp", ["session_host.h"]),
            (WORLD / "session_host.h", ["session_pump.h"]),
            (HOST_FIXTURE, ["core/egp_world/session_host.h"]),
            (WORLD / "session_host_60.cpp", ["session_host_60.h"]),
            (WORLD / "session_host_60.h", ["session_host.h"]),
            (HOST_60_FIXTURE, ["core/egp_world/session_host_60.h"]),
            (BATCH_FIXTURE, ["core/egp_world/session_batch_timers.h"]),
            (TERMINAL_FIXTURE, ["core/egp_world/presentation.h", "core/egp_world/session_host.h"]),
            (HOST_BATCH_FIXTURE, ["core/egp_world/cooked_scene.h", "core/egp_world/session_host_60.h"]),
            (WORLD / "session_batch_timers.h", ["runtime_timers.h", "session_pump.h"]),
            (WORLD / "document_history.cpp", ["document_history.h", "scene_operations.h", "field_migration.h"]),
        ):
            self.assertEqual(re.findall(world_graph.CPP_INCLUDE, world_graph.cpp(path), re.M), includes)
        self.assertEqual(self.graph.headers(ARCHIVE), IMPLICIT)
        reached = self.graph.headers(SOURCES + ARCHIVE)
        self.assertEqual(reached, set(HEADERS) | IMPLICIT)
        self.assertEqual(len(reached), 43)

        provider = 'path.join(world, "session_pump.cpp")'
        header = 'path.join(world, "session_pump.h")'
        for original, replacement in (
            (provider + ",", ""),
            ('path.join(world, "session_host.cpp"),', ""),
            ('path.join(world, "session_host.cpp")', 'path.join(world, "session_pump.cpp")'),
            ('path.join(world, "session_host.h"),', ""),
            ('path.join(world, "session_host.h")', 'path.join(fixtures, "session_host_cases.h")'),
            (provider, 'path.join(world, "world.cpp")'),
            (provider, f"{provider}, {provider}"),
            ('path.join(fixtures, "session_pump_main.cpp")', 'path.join(fixtures, "session_pump.cpp")'),
            (header + ",", ""),
            (header, f"{header}, {header}"),
            ('path.join(world, "standalone.cpp")', 'path.join(world, "scheduler.cpp")'),
            ('add_deps("egp-world")', 'add_deps("egp-other")'),
        ):
            self.assertEqual(body.count(original), 1)
            with self.subTest(original=original, replacement=replacement), self.assertRaises(AssertionError):
                self.assert_contract(body.replace(original, replacement, 1), archive)
        with self.assertRaises(AssertionError):
            self.assert_contract(body, archive.replace('"scheduler.cpp"', '"session_pump.cpp"', 1))

    def test_requires_failure_fixture_after_the_original_fixture(self):
        body = self.target_body()
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assert_contract(body, archive)
        first, second = (f'path.join(fixtures, "{fixture.name}")' for fixture in (FIXTURE, FAILURE_FIXTURE))
        tail = rf"({re.escape(first)})(,\s*)({re.escape(second)})"
        removed, removed_count = re.subn(tail, r"\1", body)
        swapped, swapped_count = re.subn(tail, r"\3\2\1", body)
        self.assertEqual((removed_count, swapped_count), (1, 1))
        with self.assertRaisesRegex(AssertionError, "add_headerfiles"):
            self.assert_contract(removed, archive)
        with self.assertRaises(AssertionError):
            self.assert_contract(swapped, archive)

        driver = world_graph.cpp(DRIVER)
        self.assert_driver_includes(driver)
        includes = (f'#include "{FIXTURE.name}"', f'#include "{FAILURE_FIXTURE.name}"')
        original = "\n".join(includes)
        self.assertEqual(driver.count(original), 1)
        for replacement in (includes[0], "\n".join(reversed(includes))):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_driver_includes(driver.replace(original, replacement, 1))

    def test_requires_host_paths_and_driver_include_after_the_original_pair(self):
        body = self.target_body()
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assert_contract(body, archive)
        first, second = (f'path.join(fixtures, "{fixture.name}")' for fixture in (FAILURE_FIXTURE, HOST_FIXTURE))
        tail = rf"({re.escape(first)})(,\s*)({re.escape(second)})"
        for replacement in (r"\1", r"\3\2\1"):
            changed, count = re.subn(tail, replacement, body)
            self.assertEqual(count, 1)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_contract(changed, archive)
        for extension in ("cpp", "h"):
            pump = f'path.join(world, "session_pump.{extension}")'
            host = f'path.join(world, "session_host.{extension}")'
            pair = rf"({re.escape(pump)})(,\s*)({re.escape(host)})"
            changed, count = re.subn(pair, r"\3\2\1", body)
            self.assertEqual(count, 1)
            with self.subTest(extension=extension), self.assertRaises(AssertionError):
                self.assert_contract(changed, archive)

        driver = world_graph.cpp(DRIVER)
        self.assert_driver_includes(driver)
        includes = (f'#include "{FAILURE_FIXTURE.name}"', f'#include "{HOST_FIXTURE.name}"')
        original = "\n".join(includes)
        self.assertEqual(driver.count(original), 1)
        for replacement in (includes[0], "\n".join(reversed(includes)),
                            "\n".join((includes[0], '#include "core/egp_world/session_host.h"'))):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_driver_includes(driver.replace(original, replacement, 1))

    def test_requires_sixty_provider_and_both_headers_in_order(self):
        body = self.target_body()
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assert_contract(body, archive)
        for scope, older, added in (
            ("world", "session_host.cpp", "session_host_60.cpp"),
            ("world", "session_host.h", "session_host_60.h"),
            ("fixtures", HOST_FIXTURE.name, HOST_60_FIXTURE.name),
        ):
            first = f'path.join({scope}, "{older}")'
            second = f'path.join({scope}, "{added}")'
            pair = rf"({re.escape(first)})(,\s*)({re.escape(second)})"
            for replacement in (r"\1", r"\3\2\1", r"\1\2\1"):
                changed, count = re.subn(pair, replacement, body)
                self.assertEqual(count, 1)
                with self.subTest(path=added, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_contract(changed, archive)

        driver = world_graph.cpp(DRIVER)
        older, newer = (f'#include "{fixture.name}"' for fixture in (HOST_FIXTURE, HOST_60_FIXTURE))
        pair = "\n".join((older, newer))
        self.assertEqual(driver.count(pair), 1)
        for replacement in (older, "\n".join((newer, older)), "\n".join((older, older))):
            with self.subTest(include=replacement), self.assertRaises(AssertionError):
                self.assert_driver_includes(driver.replace(pair, replacement, 1))

    def test_requires_batch_units_and_declarations_once(self):
        body = self.target_body()
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assert_contract(body, archive)
        entries = [
            *(("world", f"{name}.cpp", "add_files") for name in BATCH_SOURCES),
            *(("world", f"{name}.h", "add_headerfiles") for name in BATCH_HEADERS),
            *(("fixtures", path.name, "add_headerfiles")
              for path in (BATCH_FIXTURE, TERMINAL_FIXTURE, HOST_BATCH_FIXTURE)),
        ]
        for scope, name, command in entries:
            entry = f'path.join({scope}, "{name}")'
            self.assertEqual(body.count(entry), 1)
            for defect, changed in (
                ("missing", re.sub(re.escape(entry) + ",?", "", body, count=1)),
                ("duplicate", body.replace(entry, f"{entry}, {entry}", 1)),
            ):
                with self.subTest(path=name, defect=defect), self.assertRaisesRegex(AssertionError, command):
                    self.assert_contract(changed, archive)

    def test_rejects_missing_batch_driver_header(self):
        driver = world_graph.cpp(DRIVER)
        self.assert_driver_includes(driver)
        for fixture in (BATCH_FIXTURE, TERMINAL_FIXTURE, HOST_BATCH_FIXTURE):
            include = f'#include "{fixture.name}"'
            self.assertEqual(driver.count(include), 1)
            with self.subTest(fixture=fixture.name), self.assertRaises(AssertionError):
                self.assert_driver_includes(driver.replace(include, "", 1))

    def test_requires_exact_nondefault_native_configuration(self):
        body = self.target_body()
        archive = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assert_contract(body, archive)
        for original, replacement in (
            ('set_default(false)', 'set_default(true)'),
            ('set_languages("cxx23")', 'set_languages("cxx20")'),
            ('set_exceptions("cxx")', ''),
            ('add_cxxflags("-pthread")', ''),
            ('add_ldflags("-pthread")', ''),
            ('"MDd" or "MD"', '"MTd" or "MT"'),
            ('{tools = "cl"}', '{tools = "gcc"}'),
            ('os.host() == plat and', ''),
            ('arch == "x64"', 'arch == "arm64"'),
            ('arch == "x86_64"', 'arch == "arm64"'),
        ):
            self.assertEqual(body.count(original), 1)
            with self.subTest(original=original), self.assertRaises(AssertionError):
                self.assert_contract(body.replace(original, replacement, 1), archive)

    def test_root_excludes_target_from_default_product_and_validation_graphs(self):
        root = world_graph.lua(Path("xmake.lua"))
        self.assert_root_isolation(root)
        for suffix in ("validation/xmake.lua", "validation/quality.lua", "native_product_plan.lua",
                       "packaging/xmake.lua"):
            self.assertNotRegex(world_graph.lua(world_graph.GRAPHS / suffix), REGISTRATION)
        for suffix in ("xmake.lua", "xmake/native_product_plan.lua", "xmake/native_product_sources.lua",
                       "xmake/native_dedicated_plan.lua"):
            self.assertNotRegex(world_graph.lua(world_graph.ENGINE / suffix), REGISTRATION)

    def test_rejects_missing_duplicate_reordered_or_misrouted_root_include(self):
        root = world_graph.lua(Path("xmake.lua"))
        self.assert_root_isolation(root)
        line = f"    {INCLUDE}\n"
        slot = f"    {TRANSITION}\n{line}    {EDITOR_INPUT}\n"
        self.assertEqual(root.count(slot), 1)
        without_include = root.replace(line, "", 1)
        mutations = [
            ("omitted", without_include),
            ("duplicated", root.replace(line, line + line, 1)),
            ("before transition", root.replace(slot, f"{line}    {TRANSITION}\n    {EDITOR_INPUT}\n", 1)),
            ("after editor input", root.replace(slot, f"    {TRANSITION}\n    {EDITOR_INPUT}\n{line}", 1)),
            ("default duplicate", root + "\n" + INCLUDE + "\n"),
        ]
        for sibling in ("native_guest_scalar_choice", "native_jolt_smoke", "native_product_plan"):
            anchor = f'    includes("egp-tools/xmake/{sibling}.lua")\n'
            self.assertEqual(without_include.count(anchor), 1)
            mutations.append((sibling, without_include.replace(anchor, anchor + line, 1)))
        default = 'add_rules("egp.pathmap")'
        self.assertEqual(without_include.count(default), 1)
        mutations.append(("default route", without_include.replace(default, line + default, 1)))
        for label, changed in mutations:
            with self.subTest(route=label):
                self.assertNotEqual(changed, root)
                with self.assertRaises(AssertionError):
                    self.assert_root_isolation(changed)


if __name__ == "__main__":
    unittest.main()
