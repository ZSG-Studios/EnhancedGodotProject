"""Exercise the inactive ETCpak consumer and vendor export policy in Lua."""

import ctypes
import os
from pathlib import Path
import unittest

from test_native_wayland_helper import lua_literal, run_lua51


HERE = Path(__file__).resolve().parent
HELPERS = HERE.parents[2] / "egp-engine/xmake"
MODULES = ("graph", "paths", "native_product_sources", "native_product_vendors")


class NativeEtcpakPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("EGP_TEST_LUA51_LIBRARY")
        if not library:
            raise unittest.SkipTest("Requires the existing in-process EGP_TEST_LUA51_LIBRARY")
        cls.library = ctypes.CDLL(library)
        sources = {name: (HELPERS / f"{name}.lua").read_text(encoding="utf-8-sig") for name in MODULES}
        spec = (HERE / "native_etcpak_policy_spec.lua").read_text(encoding="utf-8-sig")
        cls.program = f"local authored = {lua_literal(sources)}\n{spec}"

    def test_editor_and_templates_keep_consumer_flags_and_exports_in_sync(self):
        for platform in ("linux", "windows"):
            for profile, mode in (
                ("editor", "debug"), ("editor", "release"),
                ("template_debug", "debug"), ("template_release", "release"),
            ):
                with self.subTest(platform=platform, profile=profile, mode=mode):
                    fixture = lua_literal({"platform": platform, "profile": profile, "mode": mode})
                    run_lua51(self.library, f"local fixture = {fixture}\n{self.program}")


if __name__ == "__main__":
    unittest.main()
