"""Portable source-contract regression; no Lua, native build or guest execution."""
import os
from pathlib import Path
import re
import unittest

ROOT = Path(os.environ.get("EGP_PRIVATE_GUEST_SOURCE_ROOT", Path(__file__).resolve().parents[3]))


def read(relative):
    return (ROOT / relative).read_text(encoding="utf-8-sig")


class PrivateGuestSourceTests(unittest.TestCase):
    def setUp(self):
        self.graph = read("egp-engine/xmake/graph.lua")
        self.predicate = self.graph.split("local function authored_source(", 1)[1].split("\nend", 1)[0]

    def test_explicit_subtree_exclusion_is_unconditional(self):
        # Inspect the actual Lua predicate, not a separately maintained filter list.
        self.assertIn('and not relative:find("^core/egp_guest/")', self.predicate)
        self.assertIn('and not relative:find("^core/egp_world/")', self.predicate)
        self.assertIn('not relative:find("/%.scu/")', self.predicate)
        self.assertNotIn('if tools', self.predicate)
        prefixes = re.findall(r'not relative:find\("\^([^"%]+/)"\)', self.predicate)
        for name in ("core/egp_guest/wasmtime_scalar.cpp", "core/egp_guest/nested/future.cpp",
                     "core/egp_guest/.scu/generated.cpp"):
            self.assertTrue(any(name.startswith(prefix) for prefix in prefixes), name)
        for name in ("core/egp_guest_tools/keep.cpp", "core/object/object.cpp", "core/egp_guest.cpp"):
            self.assertFalse(any(name.startswith(prefix) for prefix in prefixes), name)

    def test_default_and_opt_in_collectors_share_filter(self):
        collector = self.graph.split("local function collect_firstparty(", 1)[1].split("\nfunction firstparty", 1)[0]
        self.assertIn('path.relative(file, original):gsub("\\\\", "/")', collector)
        self.assertIn('if authored_source(file, relative, tools) then', collector)
        self.assertIn('add(component .. "/**.cpp")', collector)
        self.assertIn('selected[module] and authored_source(rel, rel, tools)', collector)
        self.assertIn('return collect_firstparty(original, plat, profile().tools)', self.graph)
        self.assertIn('return collect_firstparty(original, plat, candidate.tools, selection)', self.graph)
        # No worker admission definition is injected into the default compilation.
        self.assertNotIn('EGP_PRIVATE_GUEST_WORKER', read("egp-engine/xmake.lua"))

    def test_real_consumers_use_filtered_lists(self):
        self.assertIn('graph.firstparty(p.original, target:plat())', read("egp-engine/xmake.lua"))
        self.assertIn('graph.native_firstparty(engine, plat, selection)', read("egp-engine/xmake/native_product_sources.lua"))
        self.assertIn('graph.native_firstparty(engine, plat, selection)', read("egp-engine/xmake/native_source_manifest.lua"))

    def test_scu_snapshot_is_not_an_alternate_authored_input(self):
        snapshot = read("egp-engine/xmake/snapshot.py")
        self.assertIn('".scu"', snapshot)
        self.assertIn('".xmake"', snapshot)
        self.assertIn('not relative:find("/%.scu/")', self.predicate)


if __name__ == "__main__":
    unittest.main()
