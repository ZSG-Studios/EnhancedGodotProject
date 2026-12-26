"""Portable source assertions only. Mutations never leave memory."""

import unittest

from test_forward_shadow_coverage import check_coverage, reject_if
from test_forward_shadow_writes import RENDERING, body, compact, require_order


FLAGS = ("stencil", "ssao", "ssr", "sscs", "ssil", "gi", "normal_roughness",
         "pre_opaque_depth_consumer", "vrs", "motion", "separate_specular",
         "scheduled_prepass", "executed_prepass")
PATH = ("forward_clustered_camera", "valid_depth_framebuffer", "plain_depth_mode",
        "native_scale", "scene_color_and_r32_uint_only", "full_render_region",
        "scene_color_clear", "label_clear_zero", "depth_clear_zero")


def check_gate(text):
    source = compact(text)
    require_order(source, '#include "forward_shadow_coverage.h"',
                  "std::array<OpaquePipelineObservation, 2> pipelines{};")
    gate = body(source, "std::optional<OpaqueCoverage> check_shadow_prepass(")
    require_order(
        gate, "const auto &request = observed.extent.pass.request;",
        reject_if("""observed.views != 1 || observed.samples != 1 ||
                  observed.internal_width != request.width || observed.internal_height != request.height ||
                  """ + " || ".join("!observed." + name for name in PATH)),
        "constexpr auto off = PrepassFlag::off;", "constexpr auto on = PrepassFlag::on;",
        reject_if("""(observed.contact_enabled != off && observed.contact_enabled != on) ||
                  (observed.allowed_directional_pass_zero != off && observed.allowed_directional_pass_zero != on) ||
                  (observed.contact_enabled == on && observed.allowed_directional_pass_zero == on)"""),
        "for (auto flag : std::array{" + ",".join("observed." + name for name in FLAGS) +
        "}) {" + reject_if("flag != off") + "}",
        "const auto coverage = check_opaque_coverage(observed.extent, receiver, caster, draws, rows);",
        reject_if("!coverage"),
        """for (std::size_t i = 0; i < observed.pipelines.size(); ++i) {
            const auto &pipeline = observed.pipelines[i];
            const auto &draw = coverage->draws[i];""",
        reject_if("""pipeline.scope != draw.scope || pipeline.scene_color != draw.scene_color ||
                  !pipeline.private_label_variant || pipeline.effective_prepass != off ||
                  pipeline.compare != OpaqueCompare::greater_or_equal || !pipeline.depth_test ||
                  !pipeline.depth_write || !pipeline.color_write || !pipeline.label_write"""),
        "} return coverage;",
    )
    if gate.count("return") != 6:
        raise AssertionError("Unexpected prepass return path")


def check_cases(text):
    source = compact(text)
    require_order(source, '#include "forward_shadow_coverage_cases.h"', '#include "forward_shadow_prepass.h"',
                  *(f"constexpr auto {v} = PrepassFlag::{v};" for v in ("off", "on", "unknown")))
    inputs = body(source, "struct Inputs")
    require_order(
        inputs, "coverage_cases::Inputs coverage{};", ".extent = coverage.extent,",
        ".views = 1, .samples = 1, .internal_width = 384, .internal_height = 288,",
        *(f".{name} = true," for name in PATH[:6]),
        *(f".{name} = off," for name in (*FLAGS[:5], "contact_enabled", "allowed_directional_pass_zero", *FLAGS[5:])),
        *(f".{name} = true," for name in PATH[6:]),
        """Inputs() { for (std::size_t i = 0; i < observed.pipelines.size(); ++i) {
            const auto &draw = coverage.draws[i];
            observed.pipelines[i] = { draw.scope, draw.scene_color, off, OpaqueCompare::greater_or_equal,
                                      true, true, true, true, true }; } }""",
        """auto check() const { return check_shadow_prepass(observed, coverage_cases::receiver,
            coverage_cases::caster, coverage.draws, coverage.rows); }""",
    )
    require_order(source, """bool refuses(Change change) {
        Inputs input; change(input.observed); return !input.check(); }""")
    require_order(body(source, "inline bool accepts_contact_without_reliance("), """
        Inputs input; input.observed.contact_enabled = contact;
        input.observed.allowed_directional_pass_zero = light;
        const auto result = input.check();
        return result && result->extent.first == input.coverage.extent.first &&
            result->draws[0].scope == input.coverage.draws[0].scope &&
            result->draws[1].scope == input.coverage.draws[1].scope;""")
    require_order(body(source, "inline bool refuses_ineligible_list()"),
                  ",".join("&PrepassObservation::" + name for name in PATH),
                  "if (!refuses([&](auto &o) { o.*field = false; })) return false;",
                  """for (auto field : { &OpaqueExtent::sealed, &OpaqueExtent::whole_clear,
                     &OpaqueExtent::opaque_depth, &OpaqueExtent::stored, &OpaqueExtent::uninterrupted }) {
                     if (!refuses([&](auto &o) { o.extent.*field = false; })) return false; }""")
    require_order(body(source, "inline bool refuses_prepass_or_contact_reliance()"),
                  "for (auto field : {" + ",".join("&PrepassObservation::" + name for name in FLAGS) + """
                    }) { for (auto value : { unknown, on }) {
                    if (!refuses([&](auto &o) { o.*field = value; })) return false; } }
                    return refuses([](auto &o) { o.contact_enabled = unknown; }) &&
                        refuses([](auto &o) { o.allowed_directional_pass_zero = unknown; }) &&
                        refuses([](auto &o) { o.contact_enabled = on; o.allowed_directional_pass_zero = on; });""")
    require_order(body(source, "inline bool refuses_bound_pipeline_mismatches()"), """
        for (std::size_t i = 0; i < 2; ++i) {
            for (auto value : { unknown, on }) {
                if (!refuses([&](auto &o) { o.pipelines[i].effective_prepass = value; })) return false; }
            for (auto compare : { OpaqueCompare::unknown, OpaqueCompare::equal, OpaqueCompare::other }) {
                if (!refuses([&](auto &o) { o.pipelines[i].compare = compare; })) return false; }
            for (auto field : { &OpaquePipelineObservation::private_label_variant,
                &OpaquePipelineObservation::depth_test, &OpaquePipelineObservation::depth_write,
                &OpaquePipelineObservation::color_write, &OpaquePipelineObservation::label_write }) {
                if (!refuses([&](auto &o) { o.pipelines[i].*field = false; })) return false; }
            if (!refuses([&](auto &o) { o.pipelines[i].scope = o.pipelines[1 - i].scope; }) ||
                !refuses([&](auto &o) { ++o.pipelines[i].scene_color.backing; })) { return false; }
        } return true;""")
    require_order(body(source, "inline bool run_forward_shadow_prepass_cases()"), """
        const bool eligible = accepts_contact_without_reliance(off, off) &&
            accepts_contact_without_reliance(off, on) && accepts_contact_without_reliance(on, off);
        const bool list = refuses_ineligible_list();
        const bool prepass = refuses_prepass_or_contact_reliance();
        const bool pipelines = refuses_bound_pipeline_mismatches();
        return eligible && list && prepass && pipelines;""")


class ShadowPrepassTests(unittest.TestCase):
    def verify(self, header, check, mutations):
        text = (RENDERING / header).read_text(encoding="utf-8-sig")
        check(text)
        for original, replacement in mutations:
            with self.subTest(header=header, original=original):
                self.assertEqual(text.count(original), 1)
                with self.assertRaises(AssertionError):
                    check(text.replace(original, replacement, 1))

    def test_gate(self):
        self.verify("forward_shadow_prepass.h", check_gate, (
            ("observed.scheduled_prepass,", ""), ("observed.executed_prepass", "observed.motion"),
            ("observed.contact_enabled == on &&", "observed.contact_enabled == on ||"),
            ("observed.sscs,", ""), ("flag != off", "flag == on"),
            ("!observed.depth_clear_zero", "false"), ("if (!coverage)", "if (false)"),
            ("pipeline.effective_prepass != off", "false"), ("!pipeline.depth_write", "false"),
            ("OpaqueCompare::greater_or_equal", "OpaqueCompare::equal"),
            ("coverage->draws[i]", "coverage->draws[0]"),
        ))

    def test_stored_opaque_depth(self):
        self.verify("forward_shadow_coverage.h", check_coverage, (
            ("!extent.opaque_depth", "false"), ("!extent.stored", "false"),
        ))

    def test_fixture(self):
        self.verify("forward_shadow_prepass_cases.h", check_cases, (
            ("accepts_contact_without_reliance(off, on)", "true"),
            ("accepts_contact_without_reliance(on, off)", "true"),
            ("o.allowed_directional_pass_zero = on;", "o.allowed_directional_pass_zero = off;"),
            ("o.extent.*field = false;", "o.extent.*field = true;"),
            ("o.*field = value;", "o.*field = off;"),
            ("o.pipelines[i].effective_prepass = value;", "o.pipelines[i].effective_prepass = off;"),
            ("i < 2;", "i < 1;"), ("o.pipelines[i].*field = false;", "o.pipelines[0].*field = false;"),
            ("return !input.check();", "return true;"), ("&& pipelines;", ";"),
        ))


if __name__ == "__main__":
    unittest.main()
