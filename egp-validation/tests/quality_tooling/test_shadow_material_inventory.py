"""Portable source contracts for the private Forward+ material inventory."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


RENDERER = (Path(__file__).resolve().parents[3] /
            "egp-engine/servers/rendering/renderer_rd/forward_clustered")
HEADER = RENDERER / "egp_shadow_material_inventory.h"
OVERRIDES = ("surface_override", "instance_override", "overlay", "next_pass", "fallback")
OWNER_FIELDS = ("instance", "object", "mesh", "material")


class ShadowMaterialInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = HEADER.read_text(encoding="utf-8")

    def controls(self, check, *mutations):
        check(compact(self.source))
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(self.source.count(before), 1)
                with self.assertRaises(AssertionError):
                    check(compact(self.source.replace(before, after, 1)))

    def test_dual_guard_and_disabled_generation(self):
        def check(code):
            prefix = """
                #pragma once
                #if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)
                #include "egp_shadow_validation.h"
                namespace RendererSceneRenderImplementation::ShadowValidation {
            """
            self.assertTrue(code.startswith(compact(prefix)))
            self.assertTrue(code.endswith("}#endif"))
            self.assertEqual(code.count("#if"), 1)
            self.assertEqual(code.count("#endif"), 1)
            self.assertEqual(code.count("#include"), 1)
            self.assertIn(compact("static constexpr bool generation_enabled = false;"), code)

        self.controls(check,
                      ("defined(TESTS_ENABLED) && ", ""),
                      (" && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)", ""),
                      ("&& defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)", "|| defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                      ("generation_enabled = false", "generation_enabled = true"))

    def test_sealed_material_and_compiler_generation_identity(self):
        def check(code):
            data = body(code, "struct ShadowMaterialInput")
            self.assertEqual(body(data, "bool valid() const"),
                             compact("return compiler_input != Digest{} && material != Digest{};"))
            self.assertEqual(body(data, "bool matches(const ShadowMaterialInput &p_other) const"),
                             compact("return compiler_input == p_other.compiler_input && material == p_other.material;"))
            manifest = body(code, "struct ShadowMaterialManifest")
            self.assertEqual(body(manifest, "bool valid() const"), compact("""
                return sealed_editor_test && private_group_checked && generation && recipe != ShadowMaterialInput::Digest{} &&
                    receiver.valid() && caster.valid() && receiver.material != caster.material &&
                    version_count == (receiver.compiler_input == caster.compiler_input ? 1u : 2u);
            """))
            self.assertIn(compact("const ShadowMaterialManifest manifest;"), code)
            self.assertEqual(body(code, "bool eligible(const ShadowMaterialObservation &p_live) const"), compact("""
                return p_live.count == 2 && p_live.generation == manifest.generation && p_live.recipe == manifest.recipe &&
                    p_live.device_generation && p_live.specialization_generation;
            """))

        self.controls(check,
                      ("compiler_input == p_other.compiler_input", "true"),
                      ("material == p_other.material", "true"),
                      ("sealed_editor_test && private_group_checked", "sealed_editor_test"),
                      ("receiver.material != caster.material", "true"),
                      ("? 1u : 2u", "? 2u : 1u"),
                      ("p_live.count == 2", "p_live.count <= 2"),
                      ("p_live.generation == manifest.generation", "p_live.generation != 0"),
                      ("p_live.recipe == manifest.recipe", "true"),
                      ("p_live.device_generation && p_live.specialization_generation", "p_live.device_generation"))

    def test_binding_requires_exact_surface_owner_and_no_overrides(self):
        validation = compact((RENDERER / "egp_shadow_validation.h").read_text(encoding="utf-8"))
        producer_match = body(body(validation, "struct Producer"), "bool matches(const Producer &p_live) const")
        fields = [f"{field}.is_valid()" for field in OWNER_FIELDS]
        fields.extend(f"{field} == p_live.{field}" for field in OWNER_FIELDS)
        self.assertEqual(producer_match, compact("return " + " && ".join(fields) + ";"))

        def check(code):
            binding = body(code, "struct ShadowMaterialBinding")
            for flag in OVERRIDES:
                self.assertIn(compact(f"Observed {flag} = Observed::UNKNOWN;"), binding)
            match = body(binding, "bool matches(const Producer &p_expected, const ShadowMaterialInput &p_input) const")
            fields = ["p_expected.matches(owner)", "input.matches(p_input)", "surface_index == 0",
                      "mesh_material == owner.material", "effective_material == mesh_material",
                      "material_generation", "shader_generation"]
            fields.extend(f"{flag} == Observed::DISABLED" for flag in OVERRIDES)
            self.assertEqual(match, compact("return " + " && ".join(fields) + ";"))

        self.controls(check,
                      ("p_expected.matches(owner)", "p_expected.material == owner.material"),
                      ("surface_index == 0", "surface_index <= 1"),
                      ("mesh_material == owner.material", "mesh_material.is_valid()"),
                      ("effective_material == mesh_material", "effective_material.is_valid()"),
                      ("material_generation && shader_generation", "material_generation"),
                      *((f"{flag} == Observed::DISABLED", f"{flag} != Observed::ENABLED") for flag in OVERRIDES))

    def test_bind_and_recheck_invalidate_early_and_late(self):
        def check(code):
            require_order(code, "Stage stage = Stage::FRESH;", "bool reject()", "bool bind(", "bool recheck(")
            self.assertEqual(body(code, "bool reject()"), compact("retire(); return false;"))
            self.assertEqual(body(code, "void retire()"), compact("stage = Stage::RETIRED; held = {};"))
            bind = body(code, "bool bind(const Scope &p_arm, const ShadowMaterialObservation &p_live)")
            self.assertEqual(bind, compact("""
                const Producer &r = p_arm.receiver;
                const Producer &c = p_arm.caster;
                const auto &a = p_live.draws[0];
                const auto &b = p_live.draws[1];
                if (stage != Stage::FRESH || !manifest.valid() || !eligible(p_live) || !p_arm.camera.matches(p_live.camera) ||
                    r.instance == c.instance || r.object == c.object || r.mesh == c.mesh || r.material == c.material ||
                    !((a.matches(r, manifest.receiver) && b.matches(c, manifest.caster)) ||
                      (a.matches(c, manifest.caster) && b.matches(r, manifest.receiver)))) {
                    return reject();
                }
                held = p_live;
                stage = Stage::BOUND;
                return true;
            """))
            recheck = body(code, "bool recheck(const ShadowMaterialObservation &p_live)")
            self.assertEqual(recheck, compact("""
                if (stage != Stage::BOUND || !eligible(p_live) || !held.camera.matches(p_live.camera) ||
                    held.device_generation != p_live.device_generation ||
                    held.specialization_generation != p_live.specialization_generation) {
                    return reject();
                }
                for (uint32_t i = 0; i < 2; ++i) {
                    const auto &before = held.draws[i];
                    const auto &now = p_live.draws[i];
                    if (!now.matches(before.owner, before.input) || now.material_generation != before.material_generation ||
                        now.shader_generation != before.shader_generation) {
                        return reject();
                    }
                }
                return true;
            """))

        self.controls(check,
                      ("stage != Stage::FRESH", "stage == Stage::RETIRED"),
                      ("!p_arm.camera.matches(p_live.camera)", "false"),
                      *((f"r.{field} == c.{field}", "false") for field in OWNER_FIELDS),
                      ("b.matches(c, manifest.caster)", "b.matches(r, manifest.receiver)"),
                      ("(a.matches(c, manifest.caster) && b.matches(r, manifest.receiver))", "false"),
                      ("return reject();\n\t\t}\n\t\theld", "return false;\n\t\t}\n\t\theld"),
                      ("stage != Stage::BOUND", "stage == Stage::RETIRED"),
                      ("!held.camera.matches(p_live.camera)", "false"),
                      ("held.device_generation != p_live.device_generation", "false"),
                      ("held.specialization_generation != p_live.specialization_generation", "false"),
                      ("p_live.draws[i]", "p_live.draws[1 - i]"),
                      ("now.material_generation != before.material_generation", "!now.material_generation"),
                      ("now.shader_generation != before.shader_generation", "!now.shader_generation"),
                      ("return reject();\n\t\t\t}", "return false;\n\t\t\t}"),
                      ("stage = Stage::RETIRED;", "stage = Stage::FRESH;"),
                      ("held = {};", "held = held;"))


if __name__ == "__main__":
    unittest.main()
