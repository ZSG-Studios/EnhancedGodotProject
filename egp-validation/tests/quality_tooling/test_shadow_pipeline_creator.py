"""Portable controls for the private Forward+ creation evidence and ticket handoff."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FORWARD = (Path(__file__).resolve().parents[3] /
           "egp-engine/servers/rendering/renderer_rd/forward_clustered")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"


class ShadowPipelineCreatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.creator = compact((FORWARD / "egp_shadow_pipeline_creator.h").read_text(encoding="utf-8"))
        cls.cache = compact((FORWARD / "egp_shadow_pipeline_cache.h").read_text(encoding="utf-8"))

    def check_control(self, source, verify, *changes):
        verify(source)
        for old, new in changes:
            with self.subTest(mutation=old):
                needle = compact(old)
                replacement = compact(new)
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, replacement, 1))

    def test_creator_remains_guarded_and_does_not_make_device_calls(self):
        def verify(source):
            self.assertTrue(source.startswith(compact(
                "#pragma once" + GUARD + '#include "egp_shadow_pipeline_cache.h"')))
            self.assertTrue(source.endswith("}#endif"))
            self.assertEqual(re.findall(r"#(pragma|if|include|endif)", source),
                             ["pragma", "if", "include", "endif"])
            require_order(source, "struct PrivateFramebufferEvidence {",
                          "struct PrivateCreationParameters {", "class PrivatePipelineTicket {", "#endif")
            for call in ("render_pipeline_create(", "RD::get_singleton(", "pipeline_hash_map", "free_rid("):
                self.assertNotIn(call, source)

        self.check_control(self.creator, verify, (GUARD, "#if defined(TESTS_ENABLED)"),
                           ("&& defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)",
                            "|| defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                           ("class PrivatePipelineTicket {", "#endif\nclass PrivatePipelineTicket {"))

    def test_framebuffer_refuses_unknown_and_aliased_attachments(self):
        def verify(source):
            require_order(source,
                          "if (framebuffer != p_framebuffer || format != p_format || extent != Size2i(384, 288) || "
                          "views != 1 || vrs_attachment != RD::ATTACHMENT_UNUSED || passes.size() != 1 || "
                          "attachments.size() != 4 || textures.size() != 4 || owners.size() != 4) { return false; }",
                          "const auto &pass = passes[0]; const auto &colors = pass.color_attachments;",
                          "if (colors.size() != 3 || colors[0] != 0 || colors[1] != 1 || colors[2] != RD::ATTACHMENT_UNUSED || "
                          "pass.depth_attachment != 3 || pass.depth_resolve_attachment != RD::ATTACHMENT_UNUSED || "
                          "!pass.input_attachments.is_empty() || !pass.resolve_attachments.is_empty() || "
                          "!pass.preserve_attachments.is_empty() || "
                          "attachments[2].usage_flags != RD::AttachmentFormat::UNUSED_ATTACHMENT || "
                          "textures[2].is_valid() || owners[2].is_valid()) { return false; }",
                          "if (textures[i].is_null() || owners[i].is_null() || "
                          "attachments[i].samples != RD::TEXTURE_SAMPLES_1) { return false; }",
                          "textures[i] == textures[j] || owners[i] == owners[j] || "
                          "owners[i] == textures[j] || textures[i] == owners[j]",
                          "(i == 1 ? RD::TEXTURE_USAGE_CAN_COPY_FROM_BIT : RD::TEXTURE_USAGE_SAMPLING_BIT);",
                          "if ((usage & required) != required || (usage & forbidden) != 0) { return false; }",
                          "return attachments[0].format == RD::DATA_FORMAT_R16G16B16A16_SFLOAT && "
                          "attachments[1].format == RD::DATA_FORMAT_R32_UINT && "
                          "(attachments[3].format == RD::DATA_FORMAT_D24_UNORM_S8_UINT || "
                          "attachments[3].format == RD::DATA_FORMAT_D32_SFLOAT_S8_UINT);")

        self.check_control(body(self.creator, "bool matches(RID"), verify,
                           ("format != p_format", "false"), ("colors[1] != 1", "colors[1] != 2"),
                           ("owners[2].is_valid()", "false"), ("owners[i].is_null()", "false"),
                           ("owners[i] == owners[j]", "false"), ("owners[i] == textures[j]", "false"),
                           ("attachments[i].samples != RD::TEXTURE_SAMPLES_1", "false"),
                           ("(usage & forbidden) != 0", "false"),
                           ("attachments[1].format == RD::DATA_FORMAT_R32_UINT", "true"))

    def test_specialization_and_blend_use_actual_creation_parameters(self):
        def verify(source):
            require_order(body(source, "bool specialized()"),
                          "const auto &key = live.key;", "const auto &spec = key.shader_specialization;",
                          "return pipeline.is_valid() && shader == live.shader && "
                          "reflection.pipeline_type == RD::PIPELINE_TYPE_RASTERIZATION && "
                          "!reflection.has_multiview && reflection.vertex_input_mask == live.input_mask && "
                          "reflection.fragment_output_mask == 3 && format == key.framebuffer_format_id && "
                          "vertex == key.vertex_format_id && primitive == RD::RENDER_PRIMITIVE_TRIANGLES && "
                          "pass_index == 0 && dynamic_flags.is_empty() && raster.cull_mode == key.cull_mode &&",
                          "!raster.wireframe && !raster.depth_bias_enabled && samples.sample_count == RD::TEXTURE_SAMPLES_1 &&",
                          "constants.size() == 3 && constants[0].constant_id == 0 && "
                          "constants[0].type == RD::PIPELINE_SPECIALIZATION_CONSTANT_TYPE_INT && "
                          "constants[0].int_value == spec.packed_0 && constants[1].constant_id == 1 && "
                          "constants[1].type == RD::PIPELINE_SPECIALIZATION_CONSTANT_TYPE_INT && "
                          "constants[1].int_value == spec.packed_1 && constants[2].constant_id == 2 && "
                          "constants[2].type == RD::PIPELINE_SPECIALIZATION_CONSTANT_TYPE_BOOL && !constants[2].bool_value;")
            require_order(body(source, "bool unblended()"),
                          "if (blend.enable_logic_op || blend.attachments.size() != 3) { return false; }",
                          "const auto &color = blend.attachments[0]; const auto &label = blend.attachments[1];",
                          "return !color.enable_blend && color.write_r && color.write_g && color.write_b && color.write_a && "
                          "!label.enable_blend && label.write_r && !blend.attachments[2].enable_blend;")

        self.check_control(self.creator, verify, ("shader == live.shader", "true"),
                           ("reflection.pipeline_type == RD::PIPELINE_TYPE_RASTERIZATION", "true"),
                           ("reflection.fragment_output_mask == 3", "true"),
                           ("reflection.vertex_input_mask == live.input_mask", "true"),
                           ("constants[1].int_value == spec.packed_1", "true"),
                           ("blend.enable_logic_op", "false"), ("!label.enable_blend", "true"),
                           ("label.write_r", "true"))

    def test_ticket_forwards_actual_evidence_without_rewriting_request(self):
        def verify(source):
            require_order(body(source, "bool finish("),
                          "if (!pending) { return false; } pending = false; PrivatePipelineCreation created;",
                          "if (p_actual.specialized() && p_frame.matches(framebuffer, p_actual.format)) {",
                          "created.identity = p_actual.live; created.pipeline = p_actual.pipeline;",
                          "created.depth = p_actual.depth; created.samples = p_actual.samples.sample_count;",
                          "created.output_mask = p_actual.reflection.fragment_output_mask;",
                          "created.unblended_color_and_label = p_actual.unblended();",
                          "created.result = PipelineResult::SPECIALIZED; } return cache.finish(request, created);")

        self.check_control(self.creator, verify, ("p_frame.matches(framebuffer, p_actual.format)", "true"),
                           ("created.identity = p_actual.live;", "created.identity = request;"),
                           ("created.depth = p_actual.depth;", "created.depth = {};"),
                           ("created.unblended_color_and_label = p_actual.unblended();",
                            "created.unblended_color_and_label = true;"),
                           ("cache.finish(request, created)", "cache.finish(p_actual.live, created)"),
                           ("pending = false;", "pending = true;"))

    def test_reservation_and_retired_completion_remain_fail_closed(self):
        source = self.creator + self.cache

        def verify(text):
            require_order(text, "cache(p_cache), request(p_request), framebuffer(p_framebuffer), "
                          "pending(framebuffer.is_valid() && cache.begin(request)) {}")
            self.assertEqual(body(text, "~PrivatePipelineTicket()"),
                             compact("if (pending) { (void)cache.finish(request, {}); }"))
            cache = body(text, "class ShadowPipelineCache")
            require_order(body(cache, "bool eligible("),
                          "return !retired && generation && p_id.generation == generation",
                          "owner.depth_draw == Data::DEPTH_DRAW_OPAQUE && Data::receiver_label_available();")
            require_order(body(cache, "bool finish("),
                          "if (entry.state != PipelineResult::PENDING || !same(entry.request, p_ticket)) { continue; }",
                          "entry.state = PipelineResult::FAILED;",
                          "if (!eligible(p_ticket) || !same(entry.request, p_created.identity) || "
                          "p_created.result != PipelineResult::SPECIALIZED || !p_created.pipeline.is_valid() || "
                          "p_created.samples != RD::TEXTURE_SAMPLES_1 || p_created.output_mask != 3 || "
                          "!p_created.unblended_color_and_label || !depth.enable_depth_test || !depth.enable_depth_write || "
                          "depth.depth_compare_operator != RD::COMPARE_OP_GREATER_OR_EQUAL || depth.enable_stencil || "
                          "depth.enable_depth_range) { return false; }",
                          "entry.creation = p_created; entry.state = PipelineResult::SPECIALIZED; return true;")
            require_order(body(cache, "bool drained()"), "if (entry.state == PipelineResult::PENDING) { return false; }")

        self.check_control(source, verify, ("framebuffer.is_valid() && cache.begin(request)", "true"),
                           ("(void)cache.finish(request, {});", ""),
                           ("&& Data::receiver_label_available();", ";"),
                           ("p_id.generation == generation", "true"),
                           ("!same(entry.request, p_ticket)", "false"),
                           ("!same(entry.request, p_created.identity)", "false"),
                           ("!depth.enable_depth_write", "false"),
                           ("!eligible(p_ticket) ||", ""),
                           ("entry.state = PipelineResult::FAILED;", "entry.state = PipelineResult::PENDING;"))


if __name__ == "__main__":
    unittest.main()
