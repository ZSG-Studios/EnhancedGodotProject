"""Static checks of selected desktop mirror dependencies and include boundary."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import compact, require_order

ROOT = Path(__file__).resolve().parents[3]
CALLER = "core/egp_world/bridge/caller/"
PROVIDER = "core/egp_world/bridge/provider/"
ENTRY = PROVIDER + "project_entry.cpp"
MAIN = "main/main.cpp"
WINDOWS = "platform/windows/os_windows.cpp"
LINUX = "platform/linuxbsd/os_linuxbsd.cpp"


def quoted(source):
    return re.findall(r'(?m)^\s*#\s*include\s*"([^"]+)"', source)


def lua(source):
    return compact(re.sub(r"(?m)^\s*--[^\n]*", "", source))


def target(source, name):
    match = re.search(rf'(?ms)^target\("{name}"\)(.*?)^target_end\(\)', source)
    assert match, name
    return lua(match.group(1))


class BoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine_paths = (
            "xmake.lua", "xmake/graph.lua", "xmake/main_providers.lua", "xmake/generate.py",
            "core/version.h", MAIN, "main/main.h", WINDOWS, LINUX, ENTRY, PROVIDER + "project_entry.h",
            *(CALLER + name for name in ("editor_mixed.h", "play_owner.h", "session_loop.h", "session_bridge.h")),
        )
        cls.sources = {
            path: (ROOT / "egp-engine" / path).read_text(encoding="utf-8")
            for path in engine_paths
        }
        platform_spec = "egp-tools/xmake/platforms/spec.lua"
        cls.sources[platform_spec] = (ROOT / platform_spec).read_text(encoding="utf-8")

    def check(self, verify, *mutations):
        verify(self.sources)
        for path, original, replacement in mutations:
            with self.subTest(file=path, mutation=original):
                start = self.sources[path]
                self.assertEqual(start.count(original), 1)
                changed = {**self.sources, path: start.replace(original, replacement, 1)}
                self.assertNotEqual(changed[path], start)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_consumer_and_provider_share_the_existing_fenced_mirror(self):
        def verify(data):
            root = data["xmake.lua"]
            self.assertEqual(root.count('target("egp-engine-generated")'), 1)
            generated = target(root, "egp-engine-generated")
            require_order(generated, 'set_policy("build.fence", true)', """
                os.vrunv(python, {path.join(helper_root, "snapshot.py"), "--source", p.original, "--output", p.source})
            """, 'path.join(helper_root,"generate.py"),"--source",p.source,"--output",p.generated',
                          '"--target",graph.profile().name,"--commit-source",p.original',
                          'os.vrunv(python,args',
                          'platform.generate_wayland(python, p.original, p.generated, {workspace = p.workspace})')
            engine = target(root, "egp-engine")
            objects = target(data["xmake/main_providers.lua"], "egp-selected-world-objects")
            for consumer in (engine, objects):
                self.assertEqual(consumer.count(compact('add_deps("egp-engine-generated")')), 1)
                require_order(consumer, "graph.layout(target)",
                              "platform.describe(", "p.source, p.generated", "input_root = p.original")
            require_order(objects, 'assert(p.generated == p.source, "World requires the generated engine mirror")',
                          "paths.add_source(target, path.join(p.source, rel), graph.file_options(rel, p.source, plat))")
            self.assertNotIn("generate.py", objects)
            self.assertNotIn("snapshot.py", objects)
            self.assertIn(compact('source = path.join(base, "source"), generated = path.join(base, "source")'),
                          lua(data["xmake/graph.lua"]))

        self.check(verify,
                   ("xmake.lua", 'set_policy("build.fence", true)', 'set_policy("build.fence", false)'),
                   ("xmake.lua", '"--output", p.source}', '"--output", p.original}'),
                   ("xmake.lua", '"--source",p.source,"--output",p.generated', '"--source",p.original,"--output",p.generated'),
                   ("xmake.lua", 'platform.generate_wayland(python, p.original, p.generated,', 'platform.generate_wayland(python, p.original, p.original,'),
                   ("xmake/main_providers.lua", 'add_deps("egp-engine-generated")', ''),
                   ("xmake/main_providers.lua", "paths.add_source(target, path.join(p.source, rel),", "paths.add_source(target, path.join(p.original, rel),"),
                   ("xmake/graph.lua", 'generated = path.join(base, "source")', 'generated = path.join(base, "other")'))

    def test_generated_products_match_real_consumers(self):
        def verify(data):
            gen = data["xmake/generate.py"]
            main = [name for name in quoted(data[MAIN]) if ".gen." in name]
            self.assertEqual(set(main), {"core/extension/gdextension_interface_dump.gen.h", "main/app_icon.gen.h",
                                         "main/splash.gen.h", "editor/doc/doc_data_class_path.gen.h",
                                         "modules/modules_enabled.gen.h", "main/splash_editor.gen.h"})
            self.assertIn('#if defined(TOOLS_ENABLED) && !defined(NO_EDITOR_SPLASH)\n#include "main/splash_editor.gen.h"',
                          data[MAIN])
            self.assertIn('"NO_EDITOR_SPLASH"', data["xmake/graph.lua"])
            self.assertIn("core/version_generated.gen.h", quoted(data[WINDOWS]))
            self.assertIn("core/io/certs_compressed.gen.h", quoted(data[LINUX]))
            self.assertIn("core/version_generated.gen.h", quoted(data["core/version.h"]))
            for literal in ("core/version_generated.gen.h", "core/io/certs_compressed.gen.h", "modules/modules_enabled.gen.h",
                            "editor/doc/doc_data_class_path.gen.h", "modules/register_module_types.gen.cpp",
                            "platform/register_platform_apis.gen.cpp"):
                self.assertIn(f'"{literal}"', gen)
            require_order(compact(gen),
                          '("gdextension_interface_dump", "make_interface_dumper")',
                          'add(kind, f"core/extension/{helper}.py", "run", f"core/extension/{kind}.gen.h"',
                          '[("splash","splash.png"), ("app_icon","app_icon.png")]',
                          '"main/"+name+".gen.h"')
            for file in ("modules/register_module_types.gen.cpp", "platform/register_platform_apis.gen.cpp"):
                self.assertIn(f'"{file}"', data["xmake/graph.lua"])
            self.assertIn(compact('for _, file in ipairs(spec.generated_sources) do paths.add_source(target,file) end'),
                          target(data["xmake.lua"], "egp-engine"))

        self.check(verify,
                   (MAIN, '#include "main/app_icon.gen.h"', ''),
                   (MAIN, '!defined(NO_EDITOR_SPLASH)\n#include "main/splash_editor.gen.h"',
                    'defined(NO_EDITOR_SPLASH)\n#include "main/splash_editor.gen.h"'),
                   (WINDOWS, '#include "core/version_generated.gen.h"', ''),
                   (LINUX, '#include "core/io/certs_compressed.gen.h"', ''),
                   ("xmake/generate.py", '"core/io/certs_compressed.gen.h"', '"core/io/certs_other.gen.h"'),
                   ("xmake/generate.py", '("gdextension_interface_dump", "make_interface_dumper")', '("missing", "make_interface_dumper")'),
                   ("xmake/generate.py", '"main/"+name+".gen.h"', '"main/"+name+".h"'),
                   ("xmake/graph.lua", '"platform/register_platform_apis.gen.cpp", ', ''),
                   ("xmake.lua", "for _, file in ipairs(spec.generated_sources) do paths.add_source(target,file) end", ""))

    def test_only_the_caller_headers_cross_into_the_ordinary_desktop_units(self):
        def verify(data):
            engine = target(data["xmake.lua"], "egp-engine")
            self.assertIn(compact('set_languages("c17", "cxx17")'), engine)
            self.assertIn(compact('if selected_desktop then target:add("includedirs", path.join(p.source, "core/egp_world/bridge/caller")) end'), engine)
            desktop_define = 'add_defines("EGP_SELECTED_DESKTOP")'
            self.assertIn(compact(
                'if selected_desktop then add_deps("egp-selected-world-objects") ' + desktop_define
            ), engine)
            self.assertEqual(engine.count(compact(desktop_define)), 1)
            self.assertIn(compact('if selected_desktop then includes(path.join(helper_root, "main_providers.lua")) end'),
                          lua(data["xmake.lua"]))
            self.assertNotIn("bridge/provider", engine)
            objects = target(data["xmake/main_providers.lua"], "egp-selected-world-objects")
            self.assertEqual(objects.count(compact(desktop_define)), 1)
            self.assertIn(compact('set_languages("cxx23")'), objects)
            self.assertIn(compact('set_languages("gnuxx23")'), objects)
            self.assertEqual(data["xmake/main_providers.lua"].count(f'"{ENTRY}"'), 1)
            self.assertNotIn('"main/main.cpp"', data["xmake/main_providers.lua"])
            self.assertIn('not relative:find("^core/egp_world/")', data["xmake/graph.lua"])
            for path in (MAIN, WINDOWS, LINUX):
                self.assertIn('#ifdef EGP_SELECTED_DESKTOP\n#include "editor_mixed.h"\n#endif', data[path])
                self.assertEqual(quoted(data[path]).count("editor_mixed.h"), 1)
                self.assertFalse(any("/bridge/provider/" in name or name == "project_entry.h" for name in quoted(data[path])))
            for parent, children in (
                ("editor_mixed.h", ["play_owner.h"]), ("play_owner.h", ["session_loop.h"]),
                ("session_loop.h", ["session_bridge.h"]), ("session_bridge.h", []),
            ):
                self.assertEqual(quoted(data[CALLER + parent]), children)
            main_header = data["main/main.h"]
            self.assertIn(
                "#ifdef EGP_SELECTED_DESKTOP\n\t[[nodiscard]] static egp::bridge::Status begin_selected(",
                main_header,
            )
            self.assertFalse(any("/bridge/provider/" in name or name == "project_entry.h"
                                 for name in quoted(main_header)))
            self.assertTrue(data[ENTRY].startswith("#ifdef EGP_SELECTED_DESKTOP\n"))
            self.assertTrue(data[PROVIDER + "project_entry.h"].startswith(
                "#pragma once\n\n#ifdef EGP_SELECTED_DESKTOP\n"
            ))
            self.assertEqual(quoted(data[ENTRY]), ["project_entry.h", "main/main.h"])
            self.assertEqual(quoted(data[PROVIDER + "project_entry.h"]), ["guarded_project.h"])
            self.assertEqual(data[ENTRY].count("Main::begin_selected"), 1)
            self.assertNotRegex(data[ENTRY], r"\b(?:int|void)\s+(?:main|wmain|WinMain|wWinMain)\s*\(")
            spec = data["egp-tools/xmake/platforms/spec.lua"]
            for os, entry in (("windows", "os_windows.cpp"), ("linuxbsd", "os_linuxbsd.cpp")):
                self.assertIn(f'files("platform/{os}",', spec)
                self.assertEqual(spec.count(f'"{entry}"'), 1)

        self.check(verify,
                   (MAIN, '#ifdef EGP_SELECTED_DESKTOP\n#include "editor_mixed.h"\n#endif', '#include "editor_mixed.h"'),
                   (WINDOWS, '#include "editor_mixed.h"', '#include "project_entry.h"'),
                   (LINUX, '#include "editor_mixed.h"', '#include "editor_mixed.h"\n#include "project_entry.h"'),
                   (CALLER + "session_bridge.h", "#include <cstdint>", '#include <cstdint>\n#include "guarded_project.h"'),
                   ("xmake.lua", '"core/egp_world/bridge/caller"', '"core/egp_world/bridge/provider"'),
                   ("xmake.lua", 'if selected_desktop then\n        add_deps("egp-selected-world-objects")',
                    'if true then\n        add_deps("egp-selected-world-objects")'),
                   ("xmake.lua", 'if selected_desktop then\n    includes(path.join(helper_root, "main_providers.lua"))',
                    'if true then\n    includes(path.join(helper_root, "main_providers.lua"))'),
                   ("xmake/main_providers.lua", 'set_languages("cxx23")', 'set_languages("cxx17")'),
                   ("xmake/main_providers.lua", f'"{ENTRY}",', f'"{ENTRY}", "{ENTRY}",'),
                   ("xmake/main_providers.lua", f'"{ENTRY}",', f'"{ENTRY}", "main/main.cpp",'),
                   ("xmake/graph.lua", 'and not relative:find("^core/egp_world/")', ''),
                   ("xmake.lua", 'add_defines("EGP_SELECTED_DESKTOP")', 'add_defines("EGP_SELECTED_MAIN")'),
                   ("xmake/main_providers.lua", 'add_defines("EGP_SELECTED_DESKTOP")', 'add_defines("EGP_SELECTED_PROVIDER")'),
                   ("main/main.h", "#ifdef EGP_SELECTED_DESKTOP\n\t[[nodiscard]] static egp::bridge::Status begin_selected(",
                    "#ifdef EGP_SELECTED_MAIN\n\t[[nodiscard]] static egp::bridge::Status begin_selected("),
                   ("main/main.h", "#ifdef EGP_SELECTED_DESKTOP\n\t[[nodiscard]] static egp::bridge::Status begin_selected(",
                    '#include "project_entry.h"\n#ifdef EGP_SELECTED_DESKTOP\n\t[[nodiscard]] static egp::bridge::Status begin_selected('),
                   (ENTRY, "#ifdef EGP_SELECTED_DESKTOP", "#ifdef EGP_SELECTED_PROVIDER"),
                   (PROVIDER + "project_entry.h", "#ifdef EGP_SELECTED_DESKTOP", "#ifdef EGP_SELECTED_PROVIDER"),
                   (ENTRY, '#include "main/main.h"', '#include "main/main.h"\nint main() { return 0; }'))


if __name__ == "__main__":
    unittest.main()
