"""Portable checks for the guarded admission fixture's controls, not renderer behavior."""

import re
import unittest

from test_forward_shadow_writes import RENDERING, body, compact, require_order


FIXTURE = RENDERING / "forward_shadow_context_cases.h"
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"
FORCED = "no_stencil no_ssao no_ssr no_sscs no_ssil".split()
PASS_FLAGS = """
forward_plus_camera_no_xr_or_reflection native_scale_no_vrs_or_resolve plain_depth_valid_buffers
no_gi_or_normal_request no_motion_or_separate_specular no_pre_opaque_effect_or_dependency
no_streaming_feedback zero_color_flags no_temporal_reconstruction_or_overlays
private_scene_color_r32_uint_depth_ready full_color_clear_zero_label_and_depth
""".split()
SURFACE_FLAGS = """
live_opaque_and_depth no_alpha_stencil_fade_or_exclusion no_lightmap_override_or_extra_pass
ordinary_direct_mesh shader_depth_test_and_draw_opaque no_discard_or_depth_override
specialized_label_pipeline_ready greater_equal_test_and_depth_write color_and_label_writes
""".split()
REFUSALS = (
    "++p.camera.session;", "++p.camera.serial;", "++p.camera.frame;",
    "++p.camera.viewport_pass;", "++p.camera.draw_token;",
    "p.camera.viewport = RID::from_uint64(101);",
    "p.camera.target = RID::from_uint64(102);",
    "p.camera.camera = RID::from_uint64(103);",
    "std::swap(p.camera.viewport_object, p.camera.camera_object);",
    "p.camera.view = 1;",
    "p.camera.phase = p.camera.phase == Phase::OFF ? Phase::RESTORED : Phase::OFF;",
    "p.light_shadows = p.light_shadows == Observed::ENABLED ? Observed::DISABLED : Observed::ENABLED;",
    "p.contact_enabled = Observed::UNKNOWN;",
    "p.allowed_directional_pass_zero = Observed::UNKNOWN;",
    "p.contact_enabled = Observed::ENABLED;",
    "p.region = Rect2i(1, 0, 384, 288);", "p.region = Rect2i(0, 0, 383, 288);",
    "p.internal_size = Size2i(192, 144);", "p.target_size = Size2i(768, 576);",
    "p.views = 2;", "p.samples = 4;", "p.opaque_count = 3;",
    "p.surfaces[0].instances = 0;", "p.surfaces[1].instances = 2;",
    "p.surfaces[0].owner = p.surfaces[1].owner;",
    "std::swap(p.surfaces[0].owner.object, p.surfaces[1].owner.object);",
    "p.surfaces[1].owner.instance = RID::from_uint64(91);",
    "p.surfaces[0].owner.mesh = RID::from_uint64(92);",
    "p.surfaces[1].owner.material = RID::from_uint64(93);",
    "p.surfaces[1].slot = 2;", "p.surfaces[0].slot = UINT32_MAX; p.surfaces[1].slot = 0;",
    "p.surfaces[1].pipeline = RID{};",
    "p.label_framebuffer = p.ordinary_depth_framebuffer;",
    "p.label_framebuffer = RID{};", "p.ordinary_depth_framebuffer = RID{};",
)


def fields(owner, names):
    return ", ".join(f"&{owner}::{name}" for name in names)


class ShadowContextFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")

    def check_control(self, verify, *changes):
        verify(compact(self.source))
        for old, new in changes:
            with self.subTest(mutation=old):
                self.assertEqual(self.source.count(old), 1)
                with self.assertRaises(AssertionError):
                    verify(compact(self.source.replace(old, new, 1)))

    def test_fixture_and_wrapper_share_the_dual_guard(self):
        def verify(source):
            self.assertTrue(source.startswith(compact("#pragma once" + GUARD + "#include")))
            self.assertTrue(source.endswith("}#endif"))
            self.assertEqual(re.findall(r"#(pragma|if|include|endif)", source),
                             ["pragma", "if", "include", "include", "include", "include", "endif"])
            require_order(source, "namespace egp::shadow::context_cases {",
                          "inline bool run_forward_shadow_context_cases() {", "#endif")

        self.check_control(verify, (GUARD, "#if defined(TESTS_ENABLED)"),
                           ("&& defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)",
                            "|| defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                           ("inline bool run_forward_shadow_context_cases()",
                            "#endif\ninline bool run_forward_shadow_context_cases()"))

    def test_every_phase_and_both_cached_values_reach_the_fixture(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_forward_shadow_context_cases()"), compact("""
                using namespace RendererSceneRenderImplementation::ShadowValidation;
                for (Phase phase : { Phase::OFF, Phase::ON, Phase::RESTORED }) {
                    for (bool cached : { false, true }) {
                        if (!egp::shadow::context_cases::exercise(phase, cached)) { return false; }
                    }
                }
                return true;
            """))
            require_order(body(source, "bool stock_prepass("),
                          "const bool forced = " + " || ".join(f"!p.{flag}" for flag in FORCED) + ";",
                          "return (forced || cached) && p.ordinary_depth_framebuffer.is_valid();")
            require_order(body(source, "bool exercise("),
                          "if (stock_prepass(good, cached) != cached) { return false; }")

        self.check_control(verify, ("{ Phase::OFF, Phase::ON, Phase::RESTORED }", "{ Phase::OFF, Phase::ON }"),
                           ("for (bool cached : { false, true })", "for (bool cached : { true })"),
                           ("exercise(phase, cached)", "exercise(phase, true)"))

    def test_each_readiness_predicate_is_initialized_and_withdrawn(self):
        def verify(source):
            baseline = body(source, "Preflight ready(")
            exercise = body(source, "bool exercise(")
            for owner, flags, target in (
                ("Preflight", FORCED + PASS_FLAGS, "p"),
                ("SurfaceFacts", SURFACE_FLAGS, "surface"),
            ):
                self.assertEqual(set(re.findall(rf"{target}\.(\w+)=true;", baseline)), set(flags))
                self.assertEqual(set(re.findall(rf"&{owner}::(\w+)", exercise)), set(flags))
            require_order(exercise,
                          f"for (auto field : {{ {fields('Preflight', FORCED)} }}) {{",
                          "Preflight forced = good; forced.*field = false; ArmedPass arm(scope);",
                          "if (!stock_prepass(forced, cached) || arm.consume(forced) || arm.consume(good)) "
                          "{ return false; } }",
                          f"for (auto field : {{ {fields('Preflight', PASS_FLAGS)} }}) {{",
                          "if (!rejects([&](Preflight &p) { p.*field = false; })) { return false; } }",
                          f"for (auto field : {{ {fields('SurfaceFacts', SURFACE_FLAGS)} }}) {{",
                          "for (int i : { 0, 1 }) {",
                          "if (!rejects([&](Preflight &p) { p.surfaces[i].*field = false; })) { return false; } } }")

        self.check_control(verify, ("p.no_sscs = true;", "p.no_sscs = false;"),
                           ("&Preflight::no_sscs", "&Preflight::no_ssao"),
                           ("p.*field = false;", "p.*field = true;"),
                           ("for (int i : { 0, 1 })", "for (int i : { 0 })"),
                           ("surface.color_and_label_writes = true;", "surface.color_and_label_writes = false;"))

    def test_identity_and_shape_refusals_are_checked_in_the_return_chain(self):
        def verify(source):
            exercise = body(source, "bool exercise(")
            chain = " && ".join(f"rejects([](Preflight &p) {{ {change} }})" for change in REFUSALS)
            self.assertTrue(exercise.endswith(compact(f"return {chain};")))
            require_order(body(source, "Preflight ready("),
                          "p.light_shadows = p.camera.phase == Phase::ON ? Observed::ENABLED : Observed::DISABLED;",
                          "p.contact_enabled = Observed::DISABLED;",
                          "p.allowed_directional_pass_zero = Observed::ENABLED;")

        self.check_control(verify, ("++p.camera.viewport_pass;", "++p.camera.frame;"),
                           ("std::swap(p.camera.viewport_object, p.camera.camera_object);",
                            "p.camera.viewport_object = p.camera.viewport_object;"),
                           ("&&\n\t\t\trejects([](Preflight &p) { p.camera.view = 1;", "||\n\t\t\trejects([](Preflight &p) { p.camera.view = 1;"),
                           ("p.allowed_directional_pass_zero = Observed::ENABLED;",
                            "p.allowed_directional_pass_zero = Observed::DISABLED;"))

    def test_admissions_cancel_and_failed_attempts_are_one_use(self):
        def verify(source):
            require_order(body(source, "bool exercise("),
                          "for (bool reversed : { false, true }) { Scope expected = scope; ArmedPass arm(expected);",
                          "++expected.camera.serial; Preflight live = good;",
                          "if (reversed) { std::swap(live.surfaces[0].owner, live.surfaces[1].owner); }",
                          "const PassContext *context = arm.consume(live);",
                          "live.camera.frame++; live.surfaces[0].owner = Producer{};",
                          "if (!context || arm.consume(good) || !scope.camera.matches(context->scope.camera) || "
                          "!context->facts.eligible(scope) || "
                          "!(reversed ? scope.caster : scope.receiver).matches(context->facts.surfaces[0].owner)) "
                          "{ return false; } }",
                          "ArmedPass cancelled(scope); cancelled.cancel(); if (cancelled.consume(good)) { return false; }",
                          "const auto rejects = [&](auto change) { Preflight bad = good; change(bad); ArmedPass arm(scope); "
                          "return !arm.consume(bad) && !arm.consume(good); };")

        self.check_control(verify, ("++expected.camera.serial;", ""),
                           ("live.surfaces[0].owner = Producer{};", ""),
                           ("cancelled.cancel();", ""),
                           ("!arm.consume(bad) && !arm.consume(good)", "!arm.consume(bad)"))


if __name__ == "__main__":
    unittest.main()
