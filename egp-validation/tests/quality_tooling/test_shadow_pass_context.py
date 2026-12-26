"""Static checks of the Forward+ admission header with in-memory mutations."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = (Path(__file__).resolve().parents[3] /
          "egp-engine/servers/rendering/renderer_rd/forward_clustered/egp_shadow_validation.h")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"
CAMERA_IDS = ("session", "serial", "frame", "viewport_pass", "draw_token")
CAMERA_HANDLES = ("viewport", "target", "camera", "viewport_object", "camera_object")
PRODUCER_FIELDS = ("instance", "object", "mesh", "material")
SURFACE_READY = """
live_opaque_and_depth no_alpha_stencil_fade_or_exclusion no_lightmap_override_or_extra_pass
ordinary_direct_mesh shader_depth_test_and_draw_opaque no_discard_or_depth_override
specialized_label_pipeline_ready greater_equal_test_and_depth_write color_and_label_writes
""".split()
PASS_READY = """
forward_plus_camera_no_xr_or_reflection native_scale_no_vrs_or_resolve plain_depth_valid_buffers
no_stencil no_ssao no_ssr no_sscs no_ssil no_gi_or_normal_request no_motion_or_separate_specular
no_pre_opaque_effect_or_dependency no_streaming_feedback zero_color_flags
no_temporal_reconstruction_or_overlays private_scene_color_r32_uint_depth_ready
full_color_clear_zero_label_and_depth
""".split()


def conjunction(parts):
    return " && ".join(parts)


class ShadowPassContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = HEADER.read_text(encoding="utf-8")

    def assert_control(self, check, *mutations):
        check(compact(self.source))
        for old, new in mutations:
            with self.subTest(mutation=old, replacement=new):
                self.assertIn(old, self.source)
                mutant = compact(self.source.replace(old, new, 1))
                self.assertNotEqual(mutant, compact(self.source))
                with self.assertRaises(AssertionError):
                    check(mutant)

    def test_dual_guard_encloses_includes_and_types(self):
        def check(source):
            self.assertTrue(source.startswith(compact("#pragma once" + GUARD + "#include")))
            self.assertTrue(source.endswith("}#endif"))
            self.assertEqual(source.count("#"), source.count("#include") + 3)
            require_order(source, "namespace RendererSceneRenderImplementation::ShadowValidation {",
                          "class ArmedPass {", "#endif")

        self.assert_control(check,
                            (GUARD, "#if defined(TESTS_ENABLED)"),
                            (GUARD, "#if defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                            ("&& defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)",
                             "|| defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                            ("namespace RendererSceneRenderImplementation::ShadowValidation {",
                             "#endif\nnamespace RendererSceneRenderImplementation::ShadowValidation {"),
                            (GUARD, '#include "core/math/rect2i.h"\n' + GUARD))

    def test_scope_identity(self):
        def check(source):
            for kind, fields, required in (
                ("CameraScope", CAMERA_IDS + CAMERA_HANDLES + ("phase", "view"),
                 (*CAMERA_IDS, *(field + ".is_valid()" for field in CAMERA_HANDLES),
                  "viewport_object != camera_object", "view == 0",
                  "(phase == Phase::OFF || phase == Phase::ON || phase == Phase::RESTORED)")),
                ("Producer", PRODUCER_FIELDS,
                 tuple(field + ".is_valid()" for field in PRODUCER_FIELDS)),
            ):
                match = body(body(source, "struct " + kind), f"bool matches(const {kind} &p_live) const")
                comparisons = (f"{field} == p_live.{field}" for field in fields)
                self.assertEqual(match, compact("return " + conjunction((*required, *comparisons)) + ";"))

        self.assert_control(check, *((f"{field} == p_live.{field}", "true")
                                     for field in CAMERA_IDS + CAMERA_HANDLES + ("phase", "view") +
                                     PRODUCER_FIELDS))

    def test_spending_and_cancellation(self):
        def check(source):
            arm = body(source[source.index("classArmedPass{"):], "class ArmedPass")
            require_order(arm, "const Scope expected;", "bool armed = true;",
                          "std::optional<PassContext> context;",
                          "ArmedPass(const Scope &p_scope) : expected(p_scope) {}",
                          "ArmedPass(const ArmedPass &) = delete;",
                          "ArmedPass &operator=(const ArmedPass &) = delete;")
            self.assertEqual(body(arm, "void cancel()"), compact("armed = false;"))
            self.assertEqual(body(arm, "const PassContext *consume(const Preflight &p_facts)"), compact("""
                if (!armed) { return nullptr; }
                armed = false;
                if (!p_facts.eligible(expected)) { return nullptr; }
                return &context.emplace(PassContext::Admission{}, expected, p_facts);
            """))
            context = body(source, "class PassContext")
            require_order(context, "class Admission { friend class ArmedPass; Admission() {} };",
                          "const Scope scope;", "const Preflight facts;",
                          "PassContext(const PassContext &) = delete;",
                          "PassContext &operator=(const PassContext &) = delete;",
                          "scope(p_scope), facts(p_facts) {}")

        self.assert_control(check,
                            ("void cancel() { armed = false; }", "void cancel() {}"),
                            ("if (!armed)", "if (false)"),
                            ("armed = false;\n\t\tif (!p_facts.eligible(expected))",
                             "if (!p_facts.eligible(expected))"),
                            ("return &context.emplace", "armed = true;\n\t\treturn &context.emplace"),
                            ("const Scope expected;", "Scope expected;"),
                            ("const Preflight facts;", "const Preflight &facts;"))

    def test_camera_and_observed_features(self):
        def check(source):
            preflight = body(source, "struct Preflight")
            require_order(preflight, *(f"Observed {field} = Observed::UNKNOWN;" for field in
                                       ("light_shadows", "contact_enabled", "allowed_directional_pass_zero")))
            eligible = body(preflight, "bool eligible(const Scope &p_scope) const")
            self.assertEqual(eligible.count("return"), 5)
            require_order(eligible, """
                const Size2i size(384, 288);
                if (!p_scope.camera.matches(camera) || views != 1 || samples != 1 ||
                    target_size != size || internal_size != size || region != Rect2i(0, 0, 384, 288) ||
                    light_shadows != (camera.phase == Phase::ON ? Observed::ENABLED : Observed::DISABLED)) {
                    return false;
                }
                const auto known = [](Observed p_value) {
                    return p_value == Observed::DISABLED || p_value == Observed::ENABLED;
                };
                if (!known(contact_enabled) || !known(allowed_directional_pass_zero) ||
                    (contact_enabled == Observed::ENABLED && allowed_directional_pass_zero == Observed::ENABLED)) {
                    return false;
                }
            """)

        self.assert_control(check,
                            ("const Size2i size", "return true; const Size2i size"),
                            ("!p_scope.camera.matches(camera)", "false"),
                            ("samples != 1", "samples > 1"),
                            ("Rect2i(0, 0, 384, 288)", "Rect2i(1, 0, 383, 288)"),
                            ("camera.phase == Phase::ON ?", "camera.phase == Phase::OFF ?"),
                            ("!known(contact_enabled)", "false"),
                            ("!known(allowed_directional_pass_zero)", "false"),
                            ("contact_enabled == Observed::ENABLED &&", "contact_enabled == Observed::ENABLED ||"),
                            ("contact_enabled = Observed::UNKNOWN", "contact_enabled = Observed::DISABLED"))

    def test_two_exact_owners_in_either_order(self):
        def check(source):
            eligible = body(source, "bool eligible(const Scope &p_scope) const")
            require_order(eligible, """
                const Producer &receiver = p_scope.receiver;
                const Producer &caster = p_scope.caster;
                const SurfaceFacts &a = surfaces[0];
                const SurfaceFacts &b = surfaces[1];
                if (opaque_count != 2 || !a.eligible() || !b.eligible() || b.slot <= a.slot || b.slot - a.slot != 1 ||
                    receiver.instance == caster.instance || receiver.object == caster.object ||
                    receiver.mesh == caster.mesh || receiver.material == caster.material ||
                    !((receiver.matches(a.owner) && caster.matches(b.owner)) ||
                      (caster.matches(a.owner) && receiver.matches(b.owner)))) {
                    return false;
                }
            """)

        self.assert_control(check,
                            ("b = surfaces[1]", "b = surfaces[0]"),
                            ("b.slot <= a.slot || b.slot - a.slot != 1", "b.slot != a.slot + 1"),
                            ("caster.matches(a.owner) && receiver.matches(b.owner)", "false"),
                            ("caster.matches(b.owner)", "caster.matches(a.owner)"),
                            ("receiver.material == caster.material", "false"))

    def test_forced_inputs_and_missing_specialized_variant(self):
        def check(source):
            surface = body(source, "struct SurfaceFacts")
            for contents, flags in ((surface, SURFACE_READY), (body(source, "struct Preflight"), PASS_READY)):
                for flag in flags:
                    self.assertIn(f"bool{flag}=false;", contents)
            self.assertEqual(body(surface, "bool eligible() const"), compact(
                "return " + conjunction(("slot != UINT32_MAX", "instances == 1", "pipeline.is_valid()",
                                         *SURFACE_READY)) + ";"))
            eligible = body(source, "bool eligible(const Scope &p_scope) const")
            self.assertTrue(eligible.endswith(compact("return " + conjunction((
                "ordinary_depth_framebuffer.is_valid()", "label_framebuffer.is_valid()",
                "ordinary_depth_framebuffer != label_framebuffer", *PASS_READY)) + ";")))

        self.assert_control(check,
                            *((f"bool {flag} = false;", f"bool {flag} = true;")
                              for flag in SURFACE_READY + PASS_READY),
                            *((f"{flag} &&", "true &&") for flag in (
                                "specialized_label_pipeline_ready", "greater_equal_test_and_depth_write",
                                "no_sscs", "no_pre_opaque_effect_or_dependency", "no_streaming_feedback")),
                            ("ordinary_depth_framebuffer != label_framebuffer", "true"),
                            ("slot != UINT32_MAX", "true"),
                            ("instances == 1", "instances >= 1"))


if __name__ == "__main__":
    unittest.main()
