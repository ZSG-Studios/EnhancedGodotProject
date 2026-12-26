"""Run the dedicated product declaration in a local, data-only Lua fixture."""

import ctypes
import os
import re
from pathlib import Path
import shutil
import subprocess
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
SPEC = Path(__file__).with_name("native_dedicated_plan_spec.lua")


class NativeDedicatedPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library) if library else None
        cls.lua = shutil.which("lua") or shutil.which("luajit")
        if not cls.library and not cls.lua:
            raise unittest.SkipTest("No local Lua CLI or EGP_TEST_LUA51_LIBRARY")

    def exercise(self, case, platform="linux", **fields):
        fixture = {"engine": ENGINE.as_posix(), "case": case, "platform": platform, **fields}
        program = f"local fixture = {lua_literal(fixture)}\n{SPEC.read_text(encoding='utf-8')}"
        if self.library:
            run_lua51(self.library, program)
        else:
            result = subprocess.run(
                [self.lua, "-"], input=program, text=True, encoding="utf-8",
                capture_output=True, cwd=ROOT, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_release_declaration_on_both_platforms(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                self.exercise("release", platform)

    def test_wrong_profile_mode_host_or_arch(self):
        for case in ("desktop_profile", "debug", "wrong_host", "wrong_arch"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_no_desktop_or_diagnostic_substitution(self):
        for case in ("entry_override", "desktop_option"):
            with self.subTest(case=case):
                self.exercise(case)

    def test_missing_entry_and_world_inputs_are_distinct(self):
        self.exercise("missing_world")

    def test_stale_eleven_unit_inventory_remains_blocked(self):
        for platform in ("linux", "windows"):
            with self.subTest(platform=platform):
                self.exercise("stale_eleven_units", platform)

    def test_each_missing_tag_input_is_reported(self):
        for missing in ("tag_snapshot.cpp", "tag_snapshot.h", "sparse_tags.cpp", "sparse_tags.h",
                        "runtime_tag_policy.h", "field_migration.h"):
            with self.subTest(missing=missing):
                self.exercise("missing_tag_input", missing=missing)

    def test_authored_graph_and_plan_share_world_implementation_order(self):
        graph = (ROOT / "egp-tools/xmake/native_world_dedicated.lua").read_text(encoding="utf-8")
        plan = (ENGINE / "xmake/native_dedicated_plan.lua").read_text(encoding="utf-8")
        graph_units = re.findall(r'path.join\(world, "([a-z_]+)\.cpp"\)', graph)
        declared = re.search(r"local world_units = \{([^}]+)\}", plan)[1]
        product_units = re.findall(r'"([a-z_]+)"', declared)
        self.assertEqual(len(graph_units), 13)
        self.assertEqual(len(product_units), 13)
        self.assertEqual([unit for unit in graph_units if unit != "dedicated_main"],
                         [unit for unit in product_units if unit != "dedicated_runtime"])
        self.assertEqual(set(graph_units) - set(product_units), {"dedicated_main"})
        self.assertEqual(set(product_units) - set(graph_units), {"dedicated_runtime"})
        for name in ("tag_snapshot.cpp", "tag_snapshot.h", "sparse_tags.cpp", "sparse_tags.h",
                     "runtime_tag_policy.h", "field_migration.h"):
            self.assertTrue((ENGINE / "core/egp_world" / name).is_file(), name)

    def test_incomplete_and_inconsistent_provider_declarations(self):
        for case in ("missing_providers", "missing_vendor", "wrong_abi", "provider_enabled"):
            with self.subTest(case=case):
                self.exercise(case, "windows")


if __name__ == "__main__":
    unittest.main()
