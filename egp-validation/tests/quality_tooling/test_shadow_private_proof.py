"""Portable source checks for independent Forward+ private shader identity."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FORWARD = (Path(__file__).resolve().parents[3] /
           "egp-engine/servers/rendering/renderer_rd/forward_clustered")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)"


class ShadowPrivateProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proof = compact((FORWARD / "egp_shadow_private_proof.h").read_text(encoding="utf-8"))
        cls.inventory = compact((FORWARD / "egp_shadow_material_inventory.h").read_text(encoding="utf-8"))

    def check_control(self, source, verify, *changes):
        verify(source)
        for old, new in changes:
            with self.subTest(mutation=old):
                needle = compact(old)
                replacement = compact(new)
                self.assertNotEqual(needle, replacement)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, replacement, 1))

    def test_private_class_is_distinct_and_activation_stays_off(self):
        def verify(source):
            self.assertTrue(source.startswith(compact(
                "#pragma once" + GUARD + '#include "egp_shadow_material_inventory.h"')))
            self.assertEqual(re.findall(r"#(pragma|if|include|endif)", source),
                             ["pragma", "if", "include", "endif"])
            self.assertTrue(source.endswith("}#endif"))
            require_order(source,
                          "class SceneForwardClusteredShaderRD;", "class SceneForwardClusteredValidationShaderRD;",
                          "namespace RendererSceneRenderImplementation::ShadowValidation {",
                          "const SceneForwardClusteredShaderRD *stock_owner = nullptr;",
                          "const SceneForwardClusteredValidationShaderRD *private_owner = nullptr;",
                          "static constexpr bool activation_enabled = false;")
            for marker in ("receiver_label_available(", "RECEIVER_LABEL_VERSION", "version_get_shader(",
                           "stock_owner->", "private_owner->", "RD::get_singleton("):
                self.assertNotIn(marker, source)

        self.check_control(self.proof, verify, (GUARD, GUARD.replace(" && defined(TOOLS_ENABLED)", "")),
                           ("const SceneForwardClusteredValidationShaderRD *private_owner",
                            "const SceneForwardClusteredShaderRD *private_owner"),
                           ("activation_enabled = false;", "activation_enabled = true;"))

    def test_variant_is_local_zero_and_mask_is_live_and_exact(self):
        def verify(source):
            require_order(source,
                          "return p_material.matches(producer, input) && producer.matches(p_live.producer) && "
                          "input.matches(p_live.input) && material_generation == p_material.material_generation && "
                          "material_generation == p_live.material_generation && "
                          "stock_shader_generation == p_material.shader_generation && "
                          "stock_shader_generation == p_live.stock_shader_generation && "
                          "stock_version.is_valid() && stock_version == p_live.stock_version && "
                          "stock_shader.is_valid() && stock_shader == p_live.stock_shader && "
                          "private_version.is_valid() && private_version == p_live.private_version && "
                          "private_shader.is_valid() && private_shader == p_live.private_shader && "
                          "local_variant == 0 && p_live.local_variant == 0 && vertex_mask && vertex_mask == p_live.vertex_mask;")

        self.check_control(body(self.proof, "bool matches(const ShadowMaterialBinding"), verify,
                           ("local_variant == 0 && p_live.local_variant == 0",
                            "local_variant == 50 && p_live.local_variant == 50"),
                           ("local_variant == 0 && p_live.local_variant == 0", "local_variant == p_live.local_variant"),
                           ("vertex_mask && vertex_mask == p_live.vertex_mask", "vertex_mask == p_live.vertex_mask"),
                           ("vertex_mask == p_live.vertex_mask", "(vertex_mask & p_live.vertex_mask) == vertex_mask"),
                           ("private_shader == p_live.private_shader", "private_shader == stock_shader"),
                           ("material_generation == p_live.material_generation", "true"),
                           ("stock_shader_generation == p_live.stock_shader_generation", "true"))

    def test_pair_rejects_owner_substitution_stale_generation_and_rid_aliases(self):
        def verify(source):
            require_order(source,
                          "if (!stock_owner || !private_owner || "
                          "static_cast<const void *>(stock_owner) == static_cast<const void *>(private_owner) || "
                          "stock_owner != p_live.stock_owner || private_owner != p_live.private_owner || "
                          "!private_generation || private_generation != p_live.private_generation || "
                          "!camera.matches(p_materials.camera) || !camera.matches(p_live.camera) || "
                          "device_generation != p_materials.device_generation || device_generation != p_live.device_generation || "
                          "specialization_generation != p_materials.specialization_generation || "
                          "specialization_generation != p_live.specialization_generation || "
                          "inventory_generation != p_materials.generation || inventory_generation != p_live.inventory_generation || "
                          "recipe != p_materials.recipe || recipe != p_live.recipe || "
                          "resolved_header == ShadowMaterialInput::Digest{} || resolved_header != p_live.resolved_header || "
                          "abi != 1 || p_live.abi != 1 || variant_count != 1 || p_live.variant_count != 1 || "
                          "version_count != p_live.version_count) { return false; }",
                          "for (uint32_t i = 0; i < 2; ++i) { const auto &binding = draws[i]; "
                          "if (!binding.matches(p_materials.draws[i], p_live.draws[i])) { return false; }",
                          "for (const auto &other : draws) {",
                          "if (binding.private_version == other.private_shader || binding.stock_version == other.stock_shader) "
                          "{ return false; }",
                          "if (binding.private_version == other.stock_version || binding.private_shader == other.stock_shader || "
                          "binding.private_version == other.stock_shader || binding.private_shader == other.stock_version) "
                          "{ return false; }",
                          "const bool shared = a.input.compiler_input == b.input.compiler_input;",
                          "return version_count == (shared ? 1u : 2u) && (a.private_version == b.private_version) == shared && "
                          "(a.private_shader == b.private_shader) == shared && (!shared || a.vertex_mask == b.vertex_mask);")

        self.check_control(body(self.proof, "bool matches(const ShadowMaterialObservation"), verify,
                           ("static_cast<const void *>(stock_owner) == static_cast<const void *>(private_owner)", "false"),
                           ("private_owner != p_live.private_owner", "false"),
                           ("private_generation != p_live.private_generation", "false"),
                           ("device_generation != p_live.device_generation", "false"),
                           ("specialization_generation != p_live.specialization_generation", "false"),
                           ("inventory_generation != p_live.inventory_generation", "false"),
                           ("resolved_header == ShadowMaterialInput::Digest{}", "false"),
                           ("variant_count != 1 || p_live.variant_count != 1", "variant_count != p_live.variant_count"),
                           ("binding.matches(p_materials.draws[i], p_live.draws[i])",
                            "binding.matches(p_materials.draws[i], p_live.draws[1 - i])"),
                           ("binding.private_shader == other.stock_version", "false"),
                           ("(a.private_shader == b.private_shader) == shared", "true"),
                           ("(!shared || a.vertex_mask == b.vertex_mask)", "true"))

    def test_both_owner_orders_are_allowed_but_rebinding_is_terminal(self):
        def verify_inventory(source):
            require_order(source,
                          "const auto &a = p_live.draws[0]; const auto &b = p_live.draws[1];",
                          "if (stage != Stage::FRESH || !manifest.valid()",
                          "!((a.matches(r, manifest.receiver) && b.matches(c, manifest.caster)) || "
                          "(a.matches(c, manifest.caster) && b.matches(r, manifest.receiver)))) { return reject(); }",
                          "held = p_live; stage = Stage::BOUND; return true;")

        self.check_control(body(self.inventory, "bool bind("), verify_inventory,
                           (" || (a.matches(c, manifest.caster) && b.matches(r, manifest.receiver))", ""),
                           ("stage != Stage::FRESH ||", ""),
                           ("stage = Stage::BOUND;", "stage = Stage::FRESH;"))

        def verify_proof(source):
            self.assertEqual(source, compact(
                "if (!inventory.bind(p_arm, p_materials) || !created.matches(p_materials, p_live)) "
                "{ return reject(); } bound = true; return true;"))

        self.check_control(body(self.proof, "bool bind("), verify_proof,
                           ("!inventory.bind(p_arm, p_materials) ||", ""),
                           ("!created.matches(p_materials, p_live)", "false"))

    def test_retirement_refuses_reuse_and_rechecks_fresh_rows(self):
        def verify_proof(source):
            self.assertEqual(body(source, "bool reject()"), compact("retire(); return false;"))
            self.assertEqual(body(source, "bool recheck("), compact(
                "if (!bound || !inventory.recheck(p_materials) || !created.matches(p_materials, p_live)) "
                "{ return reject(); } return true;"))
            self.assertEqual(body(source, "void retire()"), compact("bound = false; inventory.retire();"))

        self.check_control(self.proof, verify_proof, ("retire(); return false;", "return false;"),
                           ("!bound ||", ""), ("!inventory.recheck(p_materials) ||", ""),
                           ("bound = false; inventory.retire();", "bound = false;"))

        def verify_inventory(source):
            self.assertEqual(body(source, "void retire()"), compact("stage = Stage::RETIRED; held = {};"))
            require_order(body(source, "bool recheck("), "if (stage != Stage::BOUND ||",
                          "const auto &before = held.draws[i]; const auto &now = p_live.draws[i];",
                          "now.material_generation != before.material_generation || "
                          "now.shader_generation != before.shader_generation")

        self.check_control(self.inventory, verify_inventory,
                           ("stage = Stage::RETIRED; held = {};", "stage = Stage::FRESH; held = {};"),
                           ("const auto &now = p_live.draws[i];", "const auto &now = held.draws[i];"))


if __name__ == "__main__":
    unittest.main()
