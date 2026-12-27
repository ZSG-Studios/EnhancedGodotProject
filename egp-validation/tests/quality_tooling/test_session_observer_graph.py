"""Source checks for the enrolled nondefault Session Observer graph in an ordinary-path view."""
import argparse
from pathlib import Path, PurePosixPath
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
ENGINE = PurePosixPath("egp-engine")
WORLD = ENGINE / "core/egp_world"
FIXTURES = PurePosixPath("egp-validation/tests/native_world")
GRAPH = PurePosixPath("egp-tools/xmake")
MANIFEST = GRAPH / "native_world_session_observer.lua"
DRIVER = FIXTURES / "session_observer_main.cpp"
ARCHIVE = GRAPH / "native_world.lua"
PUMP_GRAPH = GRAPH / "native_world_session_pump.lua"
PUMP_DRIVER = FIXTURES / "session_pump_main.cpp"

UNITS = """
dedicated_runtime standalone documents world_runtime tag_snapshot sparse_tags fixed_step
lifecycle system_graph type_registry component_store presentation change_set transform query
runtime_timers timers runtime_restore checkpoint component_snapshot
""".split()
HEADERS = """
dedicated_runtime standalone behavior_player cooked_scene document_history documents
field_migration world_runtime physics_participant runtime_tag_policy tag_snapshot sparse_tags
fixed_step lifecycle system_graph type_registry component_store component_state presentation
change_set transform query runtime_timers timers step_timeline runtime_restore tick_schedule
checkpoint component_snapshot
""".split()
OUTCOMES = ("session_multitick", "session_observer_edge")
PUMP_OUTCOMES = (
    "session_pump", "session_pump_failure", "session_host", "session_host_60",
    "session_batch", "session_host_terminal", "session_host_batch",
)
DIRECT = [WORLD / f"{unit}.cpp" for unit in UNITS] + [DRIVER]
INHERITED = [WORLD / "world.cpp", WORLD / "scheduler.cpp"]
DECLARED = [WORLD / f"{header}.h" for header in HEADERS] + [
    FIXTURES / f"{outcome}_cases.h" for outcome in OUTCOMES
]
IMPLICIT = {WORLD / f"{name}.h" for name in ("world", "scheduler", "terrain_identity")}

PREFIX = '''
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")
target("egp-world-session-observer")
set_kind("binary")
set_default(false)
set_group("native/world")
set_languages("cxx23")
set_exceptions("cxx")
add_includedirs(engine)
add_deps("egp-world")
'''
SUFFIX = '''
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
target_end()
'''
ENTRY = r'path\.join\((world|fixtures), "([A-Za-z0-9_]+\.(?:cpp|h))"\)'
ROOTS = {"world": WORLD, "fixtures": FIXTURES}


def normalized(code):
    return " ".join(code.split())


class SessionObserverGraphTests(unittest.TestCase):
    def read(self, path):
        return (ROOT / path).read_text(encoding="utf-8")

    def manifest(self, text):
        code = re.sub(r"(?m)^\s*--[^\n]*", "", text)
        entry = r'path\.join\((?:world|fixtures), "[A-Za-z0-9_]+\.(?:cpp|h)"\)'
        entries = rf"{entry}(?:\s*,\s*{entry})*"
        match = re.fullmatch(
            rf"(.*?)\badd_files\(\s*({entries})\s*\)\s*"
            rf"add_headerfiles\(\s*({entries})\s*\)(.*)", code, re.S,
        )
        self.assertIsNotNone(match, "expected literal source and header lists")
        prefix, sources, headers, suffix = match.groups()
        self.assertEqual(normalized(prefix), normalized(PREFIX), "observer target settings")
        self.assertEqual(normalized(suffix), normalized(SUFFIX), "observer platform settings")
        for entries, expected in ((sources, DIRECT), (headers, DECLARED)):
            actual = [ROOTS[base] / name for base, name in re.findall(ENTRY, entries)]
            self.assertEqual(actual, expected, "ordered manifest inventory")

    def closure(self, read):
        archive = read(ARCHIVE)
        target = archive.split('target("egp-world")', 1)[1].split("target_end()", 1)[0]
        settings = archive.split("local function world_target()", 1)[1].split(
            'target("egp-world")', 1
        )[0]
        self.assertIn('set_kind("static")', target)
        self.assertIn("world_target()", target)
        self.assertEqual(re.findall(r'\bset_languages\("([^"]+)"\)', settings), ["cxx23"])
        self.assertEqual(re.findall(r'\bset_exceptions\("([^"]+)"\)', settings), ["cxx"])
        self.assertEqual(
            [WORLD / name for name in re.findall(r'path\.join\(world, "([^"]+)"\)', target)],
            INHERITED,
        )
        self.assertFalse(set(DIRECT) & set(INHERITED))
        seen = set(DIRECT + INHERITED)
        pending = list(seen)
        while pending:
            origin = pending.pop()
            code = read(origin)
            for name in re.findall(r'(?m)^\s*#\s*include\s*"([^"]+)"', code):
                relative = PurePosixPath(name)
                self.assertFalse(relative.is_absolute() or ".." in relative.parts, (origin, name))
                for path in (origin.parent / relative, ENGINE / relative):
                    try:
                        read(path)
                    except FileNotFoundError:
                        continue
                    break
                else:
                    self.fail(f"{origin}: cannot resolve {name}")
                self.assertTrue(path.is_relative_to(WORLD) or path.is_relative_to(FIXTURES), path)
                if path not in seen:
                    seen.add(path)
                    pending.append(path)
        self.assertEqual(seen - set(DIRECT + INHERITED), set(DECLARED) | IMPLICIT)
        self.assertEqual(len(seen), 57)

    def test_optional_manifest_and_closure(self):
        self.manifest(self.read(MANIFEST))
        self.closure(self.read)

    def test_observer_driver_and_separate_pump(self):
        observer = self.read(DRIVER)
        self.assertRegex(
            observer,
            r"(?m)^#if !defined\(__cpp_exceptions\) && !defined\(_CPPUNWIND\)\n#error ",
        )
        self.assertEqual(
            re.findall(r'(?m)^#include "([^"]+)"', observer),
            [f"{outcome}_cases.h" for outcome in OUTCOMES],
        )
        main = observer.split("int main()", 1)[1]
        self.assertEqual(re.findall(r"\battempt\(run_(\w+)_cases\)", main), list(OUTCOMES))
        self.assertEqual(re.findall(r'\breport\("(\w+)",', main), list(OUTCOMES))
        self.assertLess(main.rindex("attempt("), main.index("report("))
        self.assertIn(
            "return multitick == Result::Passed && edges == Result::Passed ? EXIT_SUCCESS : EXIT_FAILURE;",
            normalized(main),
        )
        self.enrolled_root(self.read(PurePosixPath("xmake.lua")))
        pump = self.read(PUMP_GRAPH)
        self.assertIn('target("egp-world-session-pump")', pump)
        self.assertNotIn("session_observer", pump)
        self.assertEqual(
            re.findall(r'\brun_suite\("(\w+)",', self.read(PUMP_DRIVER)), list(PUMP_OUTCOMES)
        )

    def enrolled_root(self, text):
        code = re.sub(r"(?m)^\s*--[^\n]*", "", text)
        self.assertEqual(code.count(f'"{MANIFEST}"'), 1, "single observer hook across root")
        branch = re.search(
            r'(?m)^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n'
            r'(?P<includes>(?:[ \t]+includes\("[^"]+"\)[ \t]*\n)+)'
            r'[ \t]+return[ \t]*\nend[ \t]*$', code,
        )
        self.assertIsNotNone(branch, "flat World-only include block with early return")
        routes = re.findall(r'includes\("([^"]+)"\)', branch["includes"])
        self.assertEqual(routes[0], str(ARCHIVE))
        suffix = [str(GRAPH / f"native_world_{name}.lua") for name in (
            "transition", "session_pump", "editor_input", "mutations", "observers",
            "session_observer", "component_features", "component_switches", "authoring_storage",
            "dedicated_lifecycle", "roundtrip", "tags", "prefab", "parity", "runtime_tags",
            "authoring_edits", "references", "discard", "record", "scene_roles",
        )]
        self.assertEqual(routes[-len(suffix):], suffix, "observer hook at exact World-only suffix")
        self.assertEqual(len(routes), 28)
        self.assertEqual(len(set(routes)), len(routes))

    def test_enrolled_root_rejects_missing_duplicate_and_moved_hook(self):
        root = self.read(PurePosixPath("xmake.lua"))
        hook = f'    includes("{MANIFEST}")\n'
        next_route = f'    includes("{GRAPH / "native_world_component_features.lua"}")\n'
        anchor = hook + next_route
        self.assertEqual(root.count(anchor), 1)
        for label, candidate in (
            ("omitted", root.replace(hook, "", 1)),
            ("duplicated", root.replace(hook, hook + hook, 1)),
            ("moved within World", root.replace(anchor, next_route + hook, 1)),
            ("moved outside World", root.replace(hook, "", 1) + hook),
            ("duplicated outside World", root + hook),
            ("commented out", root.replace(hook, "    --" + hook.lstrip(), 1)),
        ):
            with self.subTest(label=label), self.assertRaises(AssertionError):
                self.enrolled_root(candidate)

    def test_manifest_rejects_loss_duplicates_order_and_incompatible_flags(self):
        manifest = self.read(MANIFEST)
        dedicated = 'path.join(world, "dedicated_runtime.cpp"),'
        standalone = 'path.join(world, "standalone.cpp"),'
        probes = (
            (dedicated, 'path.join(world, "standalone.cpp"),'),
            (dedicated, ""),
            ('path.join(world, "dedicated_runtime.h"),', ""),
            (f"{dedicated}\n        {standalone}", f"{standalone}\n        {dedicated}"),
            ('set_exceptions("cxx")', 'set_exceptions("none")'),
            ('set_languages("cxx23")', 'set_languages("cxx20")'),
            ('set_default(false)', 'set_default(true)'),
            ('add_ldflags("-pthread")', ""),
            ('add_deps("egp-world")', 'add_deps("egp-world-session-pump")'),
        )
        for before, after in probes:
            with self.subTest(before=before, after=after):
                self.assertIn(before, manifest)
                with self.assertRaises(AssertionError):
                    self.manifest(manifest.replace(before, after, 1))

    def test_missing_dedicated_provider_body_is_rejected(self):
        missing = WORLD / "dedicated_runtime.cpp"

        def read(path):
            if path == missing:
                raise FileNotFoundError(path)
            return self.read(path)

        with self.assertRaises(FileNotFoundError):
            self.closure(read)


def run(read):
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SessionObserverGraphTests)
    for case in suite:
        case.read = read
    return unittest.TextTestRunner(verbosity=2).run(suite)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="source projection with ordinary workspace paths")
    root = parser.parse_args().root
    raise SystemExit(not run(lambda path: (root / path).read_text(encoding="utf-8")).wasSuccessful())
