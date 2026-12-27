"""Source contracts for the ordinary and selected desktop engine graphs."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
WORLD = ENGINE / "core/egp_world"
LEAF = ENGINE / "xmake/main_providers.lua"
OPTION = "egp_selected_desktop"
DEFINE = "EGP_SELECTED_DESKTOP"
OBJECTS = "egp-selected-world-objects"
CONSUMERS = ("main/main.cpp", "platform/windows/os_windows.cpp", "platform/linuxbsd/os_linuxbsd.cpp")
CALLER = "core/egp_world/bridge/caller"
CALLER_INCLUDE = f'target:add("includedirs", path.join(p.source, "{CALLER}"))'
INCLUDE = re.compile(r'(?m)^\s*#\s*include\s+"([^"]+)"')
GUARDED_INCLUDE = f'#ifdef {DEFINE}\n#include "editor_mixed.h"\n#endif'
GUARDED_CPP = re.compile(
    rf"^#ifdef {DEFINE}\n((?:(?!^#(?:if|else|endif)).*\n)*)"
    r"(?:#else\n((?:(?!^#(?:if|else|endif)).*\n)*))?#endif\n",
    re.M,
)


def text(path):
    return path.read_text(encoding="utf-8")


class SelectedDesktopGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entry = text(ENGINE / "xmake.lua")
        cls.graph = text(ENGINE / "xmake/graph.lua")
        cls.cpp = {path: text(ENGINE / path) for path in (*CONSUMERS, "main/main.h")}
        markers = (
            OPTION in cls.entry, OPTION in cls.graph, LEAF.is_file(),
            *(DEFINE in source for source in cls.cpp.values()),
        )
        if any(markers) and not all(markers):
            raise AssertionError("partial selected desktop attachment")
        cls.selected = all(markers)

    def check_ordinary_engine(self, entry, graph):
        body = entry.split('target("egp-engine")', 1)[1].split("target_end()", 1)[0]
        for statement in (
            'set_default(false)', 'set_languages("c17", "cxx17")',
            'target:set("languages", "gnuxx17")', 'add_deps("egp-engine-generated")',
            'graph.firstparty(p.original, target:plat())', 'for _, file in ipairs(spec.sources) do',
            'target:set("runtimes", "MT")',
        ):
            self.assertIn(statement, body)
        self.assertIn('and not relative:find("^core/egp_world/")', graph)
        self.assertIn('profile().directory', graph)
        self.assertNotRegex(entry + graph, rf'{OPTION}|{DEFINE}|{OBJECTS}|main_providers\.lua|engine-selected-desktop')
        self.assertNotIn(CALLER, body)

    def check_attachment(self, entry, graph):
        # Each selected insertion has a distinct consumer and guard.
        blocks = (
            f'option("{OPTION}")\n    set_default(false)\n'
            '    set_description("Isolated editor with guarded World providers")\noption_end()\n\n'
            f'local selected_desktop = has_config("{OPTION}")\n',
            'if selected_desktop then\n    includes(path.join(helper_root, "main_providers.lua"))\nend\n',
            f'    if selected_desktop then\n        add_deps("{OBJECTS}")\n'
            f'        add_defines("{DEFINE}")\n'
            '        if is_plat("linux") then add_ldflags("-pthread", {force = true}) end\n    end\n',
            f'        if selected_desktop then\n            {CALLER_INCLUDE}\n        end\n',
        )
        layout = (
            f'    if config.get("{OPTION}") then\n'
            '        assert(profile().name == "editor" and profile().tools and not config.get("egp_engine_tests"),\n'
            '            "Selected desktop requires the editor profile without internal tests")\n'
            '        variant = "engine-selected-desktop"\n    end\n'
        )
        ordinary = entry
        for block in blocks:
            self.assertEqual(ordinary.count(block), 1)
            ordinary = ordinary.replace(block, "", 1)
        self.assertEqual(graph.count(layout), 1)
        self.check_ordinary_engine(ordinary, graph.replace(layout, "", 1))
        self.assertIn('includes(path.join(helper_root, "vendors.lua"))\n' + blocks[1], entry)
        body = entry.split('target("egp-engine")', 1)[1].split("target_end()", 1)[0]
        self.assertIn('    add_deps("egp-engine-generated")\n' + blocks[2], body)
        self.assertIn('        local vendors = import("vendor", {rootdir = helper_root})\n' + blocks[3], body)

    def test_ordinary_and_selected_declaration_routes(self):
        root = text(ROOT / "xmake.lua")
        inactive = text(ENGINE / "xmake/native_product_sources.lua")
        self.assertNotRegex(root + inactive, rf'{OPTION}|{DEFINE}|{OBJECTS}|main_providers\.lua')
        self.assertIn('and not rel:find("^core/egp_world/")', inactive)
        if not self.selected:
            self.check_ordinary_engine(self.entry, self.graph)
            return
        self.check_attachment(self.entry, self.graph)
        for before, after in (
            (f'has_config("{OPTION}")', "true"),
            ('    includes(path.join(helper_root, "main_providers.lua"))\n', ""),
            (f'        add_deps("{OBJECTS}")\n', ""),
            (f'            {CALLER_INCLUDE}\n', ""),
        ):
            with self.subTest(removed_or_changed=before):
                self.assertEqual(self.entry.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.check_attachment(self.entry.replace(before, after, 1), self.graph)

    def provider_units(self, leaf):
        block = re.search(r"(?ms)^local units = \{\n(.*?)^\}\n", leaf)
        self.assertIsNotNone(block)
        units = []
        for line in block[1].splitlines():
            entry = re.fullmatch(r'    "(core/egp_world/[a-zA-Z0-9_/]+\.cpp)",', line)
            self.assertIsNotNone(entry, line)
            units.append(ENGINE / entry[1])
        self.assertEqual(len(units), 30)
        self.assertEqual(len(set(units)), 30)
        return units

    def provider_headers(self, units):
        seen = set()
        pending = list(units)
        outside = set()
        while pending:
            path = pending.pop()
            if path in seen:
                continue
            seen.add(path)
            for name in INCLUDE.findall(text(path)):
                candidates = (path.parent / name, ENGINE / name, ENGINE / CALLER / name)
                header = next((candidate for candidate in candidates if candidate.is_file()), None)
                self.assertIsNotNone(header, f"{path.name}: missing {name}")
                if header.is_relative_to(WORLD):
                    pending.append(header)
                else:
                    outside.add((path.relative_to(WORLD).as_posix(), header.relative_to(ENGINE).as_posix()))
        self.assertEqual(outside, {("bridge/provider/project_entry.cpp", "main/main.h")})
        return seen - set(units)

    def test_selected_object_unit_and_header_closure(self):
        if not self.selected:
            self.assertFalse(LEAF.exists())
            return
        leaf = text(LEAF)
        self.assertEqual(re.findall(r'(?m)^target\("([^"]+)"\)', leaf), [OBJECTS])
        self.assertEqual(re.findall(r'\badd_deps\("([^"]+)"\)', leaf), ["egp-engine-generated"])
        self.assertIn(f'    set_kind("object")\n    set_default(false)\n', leaf)
        self.assertEqual(leaf.count(f'    add_defines("{DEFINE}")'), 1)
        self.assertEqual(leaf.count(CALLER_INCLUDE), 1)
        self.assertNotRegex(leaf, r"(?m)^\s*(?:includes|add_files|add_links|add_packages)\s*\(")
        self.assertEqual(re.findall(r'\bset_languages\("([^"]+)"\)', leaf), ["cxx23", "gnuxx23"])
        self.assertIn('    if is_plat("windows") then\n        set_languages("cxx23")\n'
                      '        set_runtimes("MT")\n        add_defines("_HAS_EXCEPTIONS=0")', leaf)
        self.assertIn('    else\n        set_languages("gnuxx23")\n'
                      '        add_cxxflags("-pipe", "-fno-exceptions", "-fPIE"', leaf)
        self.assertIn('assert(os.host() == plat and ((plat == "windows" and arch == "x64")\n'
                      '            or (plat == "linux" and arch == "x86_64"))', leaf)
        self.assertIn('assert(graph.profile().tools and not config.get("egp_engine_tests"),', leaf)
        self.assertIn('local p = graph.layout(target)', leaf)
        self.assertIn('assert(p.generated == p.source,', leaf)
        self.assertIn('local spec = platform.describe(plat, graph.architecture(target), p.source, p.generated, {', leaf)
        self.assertIn('target:add("defines", graph.definitions(plat), spec.defines)', leaf)
        self.assertIn('target:add("includedirs", graph.includes(p.source), spec.includedirs)', leaf)
        self.assertEqual(leaf.count("paths.add_source("), 1)
        self.assertIn("for _, rel in ipairs(units) do\n"
                      "            paths.add_source(target, path.join(p.source, rel), "
                      "graph.file_options(rel, p.source, plat))\n        end", leaf)
        units = self.provider_units(leaf)
        headers = self.provider_headers(units)
        self.assertEqual(len(headers), 47)
        self.assertTrue(all(path.suffix == ".h" for path in headers))
        # Implementations with a reached paired header must be owned by this group.
        paired = {path.with_suffix(".cpp") for path in headers if path.with_suffix(".cpp").exists()}
        self.assertEqual(set(units) - paired, {
            WORLD / "bridge/provider/editor_mixed.cpp",
            WORLD / "bridge/provider/session_bridge.cpp",
        })
        # These headers are consumed without their separate implementations.
        self.assertEqual(paired - set(units), {
            WORLD / "behavior_player.cpp",
            WORLD / "field_migration.cpp",
            WORLD / "scene_operations.cpp",
        })
        unit = units[0].relative_to(ENGINE).as_posix()
        line = f'    "{unit}",\n'
        for replacement in ("", line * 2):
            with self.subTest(unit=unit, replacement=replacement):
                self.assertEqual(leaf.count(line), 1)
                with self.assertRaises(AssertionError):
                    self.provider_units(leaf.replace(line, replacement, 1))

    def check_consumer(self, source):
        self.assertEqual(source.count(GUARDED_INCLUDE), 1)
        self.assertEqual([name for name in INCLUDE.findall(source) if name.endswith("editor_mixed.h")],
                         ["editor_mixed.h"])

    def test_cpp17_caller_boundary_and_platform_ownership(self):
        spec = text(ROOT / "egp-tools/xmake/platforms/spec.lua")
        linux, windows = spec.split('    if plat == "linux" then\n', 1)[1].split('    elseif plat == "windows" then\n', 1)
        for branch, current, other in ((linux, "os_linuxbsd.cpp", "os_windows.cpp"),
                                       (windows, "os_windows.cpp", "os_linuxbsd.cpp")):
            self.assertEqual(branch.count(f'"{current}"'), 1)
            self.assertNotIn(f'"{other}"', branch)
        if not self.selected:
            for consumer in self.cpp.values():
                self.assertNotIn("editor_mixed.h", consumer)
                self.assertNotIn("Main::desktop_iteration(", consumer)
            return
        for path in CONSUMERS:
            with self.subTest(consumer=path):
                source = self.cpp[path]
                self.check_consumer(source)
                disabled = GUARDED_CPP.sub(lambda match: match[2] or "", source)
                self.assertNotRegex(disabled, rf"{DEFINE}|editor_mixed\.h|Main::desktop_iteration\(|Main::end_selected\(")
                if path in CONSUMERS[1:]:
                    self.assertEqual(disabled.count("if (Main::iteration()) {"), 1)
                    self.assertEqual(source.count("Main::desktop_iteration(status)"), 1)
                for replacement in ("", '#include "editor_mixed.h"', GUARDED_INCLUDE * 2):
                    with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                        self.check_consumer(source.replace(GUARDED_INCLUDE, replacement, 1))
        name = "editor_mixed.h"
        reached = []
        while name:
            self.assertNotIn(name, reached)
            self.assertEqual(Path(name).name, name)
            reached.append(name)
            includes = INCLUDE.findall(text(ENGINE / CALLER / name))
            self.assertLessEqual(len(includes), 1)
            name = next(iter(includes), None)
        self.assertEqual(reached, ["editor_mixed.h", "play_owner.h", "session_loop.h", "session_bridge.h"])
