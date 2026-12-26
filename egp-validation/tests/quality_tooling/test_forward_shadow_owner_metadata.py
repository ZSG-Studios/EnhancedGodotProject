"""Inert source checks for the private-owner metadata fixture, without a renderer."""

import unittest

from test_forward_shadow_writes import RENDERING
from test_world_driver_contracts import tokens, without_comments


FIXTURE = RENDERING / "forward_shadow_owner_metadata.cpp"
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)"
PREFIX = f"""
    #include <cstdio>
    #include <cstdlib>
    {GUARD}
    #include "forward_shadow_material_cases.h"
    #include "servers/rendering/renderer_rd/forward_clustered/egp_shadow_private_proof.h"
    #include <cstddef>
    #include <utility>
    namespace {{
    using namespace RendererSceneRenderImplementation::ShadowValidation;
    namespace materials = egp::shadow::material_cases;
    static_assert(!ShadowMaterialInventory::generation_enabled && !ShadowPrivateProof::activation_enabled);
    bool check_owner_metadata(bool shared, bool caster_first) {{
"""
DRIVER = """
    }
    }
    int main() {
        bool passed = run_forward_shadow_material_cases();
        for (bool shared : { false, true }) {
            for (bool caster_first : { false, true }) {
                passed = check_owner_metadata(shared, caster_first) && passed;
            }
        }
        std::puts(passed ? "forward_shadow_owner_metadata: PASS" : "forward_shadow_owner_metadata: FAIL");
        return passed ? EXIT_SUCCESS : EXIT_FAILURE;
    }
    #else
    int main() {
        std::puts("forward_shadow_owner_metadata: GUARD_EXCLUDED");
        return EXIT_FAILURE;
    }
    #endif
"""


def owner(address):
    return f"p.private_owner = static_cast<Private>(static_cast<const void *>(&{address}));"


# Each change must participate in the failure expression, including local 50
# both as an invalid initial pair and as a changed live observation.
SLOT = "p.draws[0].local_variant = 50;"
VERSION_ALIAS = "p.draws[0].private_version = p.draws[1].stock_version;"
REFUSALS = (
    "p.stock_owner = nullptr;", "p.private_owner = nullptr;", owner("stock"),
    "p.draws[0].private_version = p.draws[1].stock_shader;",
    "p.draws[1].private_shader = p.draws[0].private_version;", SLOT,
    "p.resolved_header = {};", "std::swap(p.draws[0], p.draws[1]);",
    "p.version_count = shared ? 2 : 1;",
    "p.draws[1].private_version = shared ? RID::from_uint64(141) : p.draws[0].private_version;",
    "p.draws[1].private_shader = shared ? RID::from_uint64(142) : p.draws[0].private_shader;",
)
STALE = (
    owner("replacement"), "++p.private_generation;", "++p.draws[0].material_generation;",
    "++p.draws[1].stock_shader_generation;", SLOT, "++p.resolved_header.back();",
)


def call(name, change):
    capture = "&" if "&" in change or "shared" in change else ""
    return f"{name}([{capture}](auto &p) {{ {change} }})"


class OwnerMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")

    def check_source(self, text):
        source = without_comments(text)
        setup = PREFIX + """
            const auto scope = materials::arm(Phase::ON);
            const auto manifest = materials::expected(shared);
            const auto rows = materials::observe(scope.camera, shared, caster_first);
            std::max_align_t stock{}, separate{}, replacement{};
            using Stock = const SceneForwardClusteredShaderRD *;
            using Private = const SceneForwardClusteredValidationShaderRD *;
            ShadowPrivateShaderPair pair;
            pair.stock_owner = static_cast<Stock>(static_cast<const void *>(&stock));
            pair.private_owner = static_cast<Private>(static_cast<const void *>(&separate));
            pair.private_generation = 71;
            pair.camera = rows.camera;
            pair.inventory_generation = rows.generation;
            pair.device_generation = rows.device_generation;
            pair.specialization_generation = rows.specialization_generation;
            pair.recipe = rows.recipe;
            pair.resolved_header = materials::identity(72);
            pair.abi = 1;
            pair.variant_count = 1;
            pair.version_count = manifest.version_count;
            for (unsigned i = 0; i < 2; ++i) {
                const auto &row = rows.draws[i];
                const unsigned role = row.owner.matches(scope.receiver) ? 0 : 1;
                const unsigned version = shared ? 0 : role;
                pair.draws[i] = { row.owner, row.input, row.material_generation, row.shader_generation,
                    RID::from_uint64(100 + role), RID::from_uint64(110 + role),
                    RID::from_uint64(120 + version), RID::from_uint64(130 + version), 0, 7 };
            }
        """
        refusals = ["!" + call("refuses", change) for change in REFUSALS]
        refusals.append("(shared && !" + call("refuses", "++p.draws[1].vertex_mask;") + ")")
        # With distinct compilers the alias alone must invalidate the pair.
        refusals.append("(!shared && !" + call("refuses", VERSION_ALIAS) + ")")
        proof = """
            ShadowPrivateProof proof(manifest, pair);
            const auto observed = pair;
            if (!proof.bind(scope, rows, observed) || !proof.recheck(rows, observed)) { return false; }
            proof.retire();
            if (proof.recheck(rows, observed) || proof.bind(scope, rows, observed)) { return false; }
            const auto refuses = [&](auto change) {
                auto invalid = pair;
                change(invalid);
                ShadowPrivateProof attempt(manifest, invalid);
                return !attempt.bind(scope, rows, invalid);
            };
            if (""" + " || ".join(refusals) + """) { return false; }
            const auto stale = [&](auto change) {
                auto changed = observed;
                change(changed);
                ShadowPrivateProof attempt(manifest, pair);
                return attempt.bind(scope, rows, observed) && !attempt.recheck(rows, changed) &&
                    !attempt.recheck(rows, observed) && !attempt.bind(scope, rows, observed);
            };
            return """ + " && ".join(call("stale", change) for change in STALE) + ";"
        self.assertEqual(tokens(source), tokens(setup + proof + DRIVER))

    def test_guarded_metadata(self):
        self.check_source(self.source)

    def test_version_pair_controls(self):
        refusal = call("refuses", VERSION_ALIAS)
        self.reject_changes(
            ("const unsigned version = shared ? 0 : role;", "const unsigned version = 0;"),
            ("120 + version", "100 + role"),
            ("!proof.bind(scope, rows, observed)", "false"),
            ("!proof.recheck(rows, observed)", "false"),
            (VERSION_ALIAS, "p.draws[0].private_version = p.draws[0].stock_version;"),
            (VERSION_ALIAS, "p.draws[0].private_version = p.draws[1].stock_shader;"),
            ("!shared && !" + refusal, "shared && !" + refusal),
            ("!" + refusal, "false"),
            ("ShadowPrivateProof attempt(manifest, invalid);", "ShadowPrivateProof attempt(manifest, pair);"),
            ("return !attempt.bind(scope, rows, invalid);", "return !attempt.bind(scope, rows, observed);"),
            ("return !attempt.bind(scope, rows, invalid);", "return true;"),
            ("!" + refusal + ")) {", "!" + refusal + ")) { return true;"),
        )

    def test_rejects_mutations(self):
        self.reject_changes(
            (GUARD, "#if defined(TESTS_ENABLED)"),
            ("!ShadowPrivateProof::activation_enabled", "true"),
            ("&separate", "&stock"),
            (owner("stock"), owner("separate")),
            ("130 + version), 0, 7", "130 + version), 50, 7"),
            (call("refuses", SLOT), "true"),
            (call("stale", SLOT), "true"),
            ("!attempt.recheck(rows, changed)", "true"),
            ("run_forward_shadow_material_cases()", "true"),
            ("&& passed;", "|| passed;"),
            ("return EXIT_FAILURE;", "return EXIT_SUCCESS;"),
        )

    def reject_changes(self, *changes):
        for old, new in changes:
            with self.subTest(change=old):
                self.assertEqual(self.source.count(old), 1)
                with self.assertRaises(AssertionError):
                    self.check_source(self.source.replace(old, new))


if __name__ == "__main__":
    unittest.main()
