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
DIRECTIVE = re.compile(r"^\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b\s*(.*)")
HOST_CALLER = "bridge/caller/editor_document_host.h"
PROJECT_CALLER = "bridge/caller/editor_project.h"
QUIT_CALLER = "bridge/caller/editor_quit_policy.h"
QUIT_CONSUMERS = {
    "editor/editor_node.h": "using EGPExit = egp::bridge::editor_quit::Exit;",
    "editor/editor_node.cpp": "egp::bridge::editor_quit::current(",
    "main/main.cpp": "node->egp_exit_current()",
}
PROJECT_GUARD = "defined(TOOLS_ENABLED) && defined(EGP_SELECTED_DESKTOP)"
PROJECT_CONSUMERS = {
    "main/main.cpp": "auto *host = node->egp_documents();",
    "editor/editor_node.h": PROJECT_CALLER,
    "editor/editor_node.cpp": "case TOOLS_EGP_NEW_PROJECT:",
    "editor/run/editor_run_bar.cpp": "if (auto *host = node->egp_documents())",
}
HOST_UNIT = "bridge/provider/editor_document_host.cpp"
HOST_FILES = (
    HOST_CALLER, "bridge/caller/editor_release.h", HOST_UNIT, "bridge/provider/document_feed.h",
    "bridge/provider/editor_document.h", "bridge/provider/editor_start_intent.h",
)
HOST_CONSUMERS = {
    "main/main.cpp": "egp_documents()",
    "editor/editor_node.h": HOST_CALLER,
    "editor/editor_node.cpp": "egp_document_host.",
    "editor/run/editor_run_bar.cpp": "egp_documents()",
}
DESKTOP_UNITS = """
bridge/provider/project_entry bridge/provider/session_bridge bridge/provider/editor_mixed
change_set component_store document_history documents editor_session fixed_step hierarchy inspector
lifecycle manipulation play_session presentation query scheduler session_host_60 session_host session_pump
sparse_tags standalone system_graph tag_snapshot transform type_registry viewport_controller
viewport_selection world_runtime world
""".split()
CALLER_CLOSURE = {
    "editor_mixed.h": ("play_owner.h",),
    "play_owner.h": ("session_loop.h",),
    "session_loop.h": ("session_bridge.h",),
    "session_bridge.h": (),
}
HOST_CALLER_CLOSURE = {
    "editor_document_host.h": ("editor_release.h", "session_bridge.h"),
    "editor_release.h": (),
}


def disabled_projection(source, project_only=False):
    """Remove selected-branch tokens while preserving nested ordinary preprocessor regions."""
    branches = []
    result = []
    for line in source.splitlines(keepends=True):
        directive = DIRECTIVE.match(line)
        if directive:
            kind, argument = directive.groups()
            if kind in {"if", "ifdef", "ifndef"}:
                selected = kind == "ifdef" and argument.strip() == DEFINE
                selected_tools = kind == "if" and argument.strip() == PROJECT_GUARD
                if DEFINE in argument and not (selected or selected_tools):
                    raise AssertionError("unexpected selected desktop preprocessor condition")
                if selected_tools or (selected and not project_only):
                    branches.append(False)
                    continue
                branches.append(None)
            elif not branches:
                raise AssertionError("unmatched preprocessor directive")
            elif branches[-1] is not None:
                if kind == "endif":
                    branches.pop()
                elif kind == "else" and branches[-1] is False:
                    branches[-1] = True
                else:
                    raise AssertionError("unexpected selected desktop alternate branch")
                continue
            elif kind == "endif":
                branches.pop()
        if False not in branches:
            result.append(line)
    if branches:
        raise AssertionError("unclosed preprocessor directive")
    return "".join(result)


def host_version(has_unit, files_present, consumer_markers):
    markers = (has_unit, *files_present, *consumer_markers)
    if any(markers) and not all(markers):
        raise AssertionError("mixed or partial selected editor-host graph")
    return all(markers)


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
        cls.host_sources = {path: text(ENGINE / path) for path in HOST_CONSUMERS}
        project_markers = (
            (WORLD / PROJECT_CALLER).is_file(),
            *(marker in cls.host_sources[path] for path, marker in PROJECT_CONSUMERS.items()),
        )
        if any(project_markers) and not all(project_markers):
            raise AssertionError("mixed or partial selected editor-project graph")
        cls.project = all(project_markers)
        quit_markers = (
            (WORLD / QUIT_CALLER).is_file(),
            QUIT_CALLER in cls.host_sources["editor/editor_node.h"],
            *(marker in cls.host_sources[path] for path, marker in QUIT_CONSUMERS.items()),
        )
        if any(quit_markers) and not (cls.project and all(quit_markers)):
            raise AssertionError("mixed or partial assembled editor graph")
        cls.assembled = all(quit_markers)
        host_consumers = PROJECT_CONSUMERS if cls.project else HOST_CONSUMERS
        cls.host = host_version(
            cls.selected and f'    "core/egp_world/{HOST_UNIT}",' in text(LEAF),
            [(WORLD / path).is_file() for path in HOST_FILES],
            [marker in cls.host_sources[path] for path, marker in host_consumers.items()],
        )
        if cls.host and not cls.selected:
            raise AssertionError("editor-host graph without the selected desktop attachment")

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
            (f'option("{OPTION}")\n    set_default(false)', f'option("{OPTION}")\n    set_default(true)'),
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
        expected = [WORLD / f"{stem}.cpp" for stem in DESKTOP_UNITS]
        if self.host:
            expected.insert(3, WORLD / HOST_UNIT)
        self.assertEqual(units, expected, "exact selected provider inventory and order")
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
        self.assertEqual(len(headers), 53 if self.host else 47)
        # The project owner is a caller header, not a provider include or translation unit.
        self.assertNotIn(WORLD / PROJECT_CALLER, headers)
        self.assertNotIn(WORLD / QUIT_CALLER, headers)
        host_headers = {WORLD / path for path in HOST_FILES if path.endswith(".h")}
        self.assertEqual(host_headers & headers, host_headers if self.host else set())
        if self.host:
            self.assertIn(WORLD / "authoring_record.h", headers)
            self.assertEqual(INCLUDE.findall(text(WORLD / HOST_UNIT)).count("editor_document_host.h"), 1)
            self.assertFalse((WORLD / HOST_UNIT).with_suffix(".h").exists())
            self.assertTrue((WORLD / HOST_CALLER).is_file())
        self.assertTrue(all(path.suffix == ".h" for path in headers))
        # Implementations with a reached paired header must be owned by this group.
        paired = {path.with_suffix(".cpp") for path in headers if path.with_suffix(".cpp").exists()}
        exceptions = {
            WORLD / "bridge/provider/editor_mixed.cpp",
            WORLD / "bridge/provider/session_bridge.cpp",
        }
        if self.host:
            exceptions.add(WORLD / HOST_UNIT)
        self.assertEqual(set(units) - paired, exceptions)
        # These headers are consumed without their separate implementations.
        self.assertEqual(paired - set(units), {
            WORLD / "behavior_player.cpp",
            WORLD / "field_migration.cpp",
            WORLD / "scene_operations.cpp",
        })
        probes = [units[0]]
        host_line = f'    "core/egp_world/{HOST_UNIT}",\n'
        if self.host:
            probes.append(WORLD / HOST_UNIT)
            prior_line = '    "core/egp_world/bridge/provider/editor_mixed.cpp",\n'
            with self.assertRaisesRegex(AssertionError, "inventory and order"):
                self.provider_units(leaf.replace(prior_line + host_line, host_line + prior_line, 1))
        else:
            with self.assertRaisesRegex(AssertionError, "inventory and order"):
                self.provider_units(leaf.replace("local units = {\n", "local units = {\n" + host_line, 1))
        for unit in probes:
            line = f'    "{unit.relative_to(ENGINE).as_posix()}",\n'
            for replacement in ("", line * 2):
                with self.subTest(unit=unit.name, replacement=replacement):
                    self.assertEqual(leaf.count(line), 1)
                    with self.assertRaisesRegex(AssertionError, "inventory and order"):
                        self.provider_units(leaf.replace(line, replacement, 1))

    def check_consumer(self, source):
        self.assertEqual(source.count(GUARDED_INCLUDE), 1)
        self.assertEqual([name for name in INCLUDE.findall(source) if name.endswith("editor_mixed.h")],
                         ["editor_mixed.h"])

    def check_project_consumers(self):
        project_header = text(WORLD / PROJECT_CALLER)
        header = self.host_sources["editor/editor_node.h"]
        node = self.host_sources["editor/editor_node.cpp"]
        main = self.host_sources["main/main.cpp"]
        run_bar = self.host_sources["editor/run/editor_run_bar.cpp"]
        include = f'#include "core/egp_world/{PROJECT_CALLER}"'
        expected_includes = [include]
        if self.assembled:
            expected_includes.append(f'#include "core/egp_world/{QUIT_CALLER}"')
        block = "\n".join([f"#if {PROJECT_GUARD}", *expected_includes, "#endif"])
        self.assertEqual(header.count(block), 1, "ordered guarded editor caller header declarations")
        self.assertEqual(
            [name for name in INCLUDE.findall(header)
             if name in {f"core/egp_world/{PROJECT_CALLER}", f"core/egp_world/{QUIT_CALLER}"}],
            [f"core/egp_world/{name}" for name in
             ((PROJECT_CALLER, QUIT_CALLER) if self.assembled else (PROJECT_CALLER,))],
        )
        self.assertNotIn(HOST_CALLER, header)
        self.assertIn(f'#if {PROJECT_GUARD}\n\n#include "editor_document_host.h"', project_header)
        self.assertIn("return egp_project_key ? egp_project.resolve(*egp_project_key) : nullptr;", header)
        self.assertIn("EditorDocumentHost *egp_documents()", header)
        self.assertIn("egp::bridge::EditorProject egp_project;", header)
        registration = 'tool_menu->add_item(TTRC("New Native Project (In Memory)"), TOOLS_EGP_NEW_PROJECT);'
        initiation = "egp_project_key = egp_project.create_empty();"
        self.assertEqual(node.count(registration), 1)
        self.assertEqual(node.count(initiation), 1)
        self.assertRegex(node, r"case TOOLS_EGP_NEW_PROJECT: \{\s*if \(_can_create_egp_project\(\)\) \{\s*"
                              r"egp_project_key = egp_project\.create_empty\(\);")
        for path, markers in (
            (header, (include, "TOOLS_EGP_NEW_PROJECT", "EditorDocumentHost *egp_documents()")),
            (node, (registration, initiation)),
            (run_bar, (PROJECT_CONSUMERS["editor/run/editor_run_bar.cpp"],)),
        ):
            off = disabled_projection(path, project_only=True)
            for marker in markers:
                self.assertNotIn(marker, off, "project-only declaration must require tools and selected desktop")
        self.assertRegex(main, r"auto \*host = node->egp_documents\(\);\s*if \(!host\) \{\s*return true;")
        drain = "if (auto *host = drain_editor ? EditorNode::get_singleton()->egp_documents() : nullptr)"
        self.assertIn(drain, main)
        self.assertIn("host->drain_start()", main)
        self.assertNotIn(drain, disabled_projection(main))
        self.assertRegex(node, r"void EditorNode::_cancel_egp_start\(\) \{\s*"
                               r"if \(auto \*host = egp_documents\(\)\) \{\s*host->cancel_start\(\);")
        self.assertRegex(run_bar, r"if \(auto \*node = EditorNode::get_singleton\(\)\) \{\s*"
                                  r"if \(auto \*host = node->egp_documents\(\)\) \{\s*host->cancel_start\(\);")
        self.assertNotIn("egp_documents().", main + node + run_bar)

    def check_assembled_caller(self):
        declaration = text(WORLD / QUIT_CALLER)
        self.assertIn(f"#ifdef {DEFINE}\nnamespace egp::bridge::editor_quit {{", declaration)
        self.assertEqual(disabled_projection(declaration).strip(), "#pragma once")
        for name, pattern in (
            ("current", r"\bconstexpr bool current\("),
            ("Exit", r"\benum class Exit\s*\{"),
            ("Traversal", r"\bstruct Traversal\s*\{"),
            ("next_close", r"\bconstexpr NextClose next_close\("),
        ):
            with self.subTest(policy_declaration=name):
                self.assertRegex(declaration, pattern)
        for path, marker in QUIT_CONSUMERS.items():
            with self.subTest(quit_consumer=path):
                self.assertNotIn(marker, disabled_projection(self.host_sources[path]))
        self.assertIn("TOOLS_EGP_REVIEW_UNSAVED,", self.host_sources["editor/editor_node.h"])
        self.assertIn("case TOOLS_EGP_REVIEW_UNSAVED:", self.host_sources["editor/editor_node.cpp"])
        self.assertIn("host->drain_blocked_stop()", self.host_sources["main/main.cpp"])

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
                disabled = disabled_projection(source)
                self.assertNotRegex(disabled, rf"{DEFINE}|editor_mixed\.h|Main::desktop_iteration\(|Main::end_selected\(")
                if path in CONSUMERS[1:]:
                    self.assertEqual(disabled.count("if (Main::iteration()) {"), 1)
                    self.assertEqual(source.count("Main::desktop_iteration(status)"), 1)
                for replacement in ("", '#include "editor_mixed.h"', GUARDED_INCLUDE * 2):
                    with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                        self.check_consumer(source.replace(GUARDED_INCLUDE, replacement, 1))
        caller = dict(CALLER_CLOSURE)
        if self.host:
            caller.update(HOST_CALLER_CLOSURE)
            header = self.host_sources["editor/editor_node.h"]
            include = f'#include "core/egp_world/{HOST_CALLER}"'
            if self.project:
                caller["editor_project.h"] = ("editor_document_host.h",)
                self.check_project_consumers()
                if self.assembled:
                    caller["editor_quit_policy.h"] = ()
                    self.check_assembled_caller()
            else:
                self.assertEqual(header.count(f"#ifdef {DEFINE}\n{include}\n#endif"), 1)
            consumers = PROJECT_CONSUMERS if self.project else HOST_CONSUMERS
            for path, marker in consumers.items():
                with self.subTest(host_consumer=path):
                    self.assertNotIn(marker, disabled_projection(self.host_sources[path]))
        for name, includes in caller.items():
            with self.subTest(caller_header=name):
                self.assertEqual(INCLUDE.findall(text(ENGINE / CALLER / name)), list(includes))
