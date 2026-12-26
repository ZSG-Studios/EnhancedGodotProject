"""Source assertions and mutation controls for trusted Forward+ readiness evidence."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = (Path(__file__).resolve().parents[3] /
          "egp-engine/servers/rendering/renderer_rd/forward_clustered/egp_shadow_readiness.h")
KEY_FIELDS = ("vertex_format_id", "framebuffer_format_id", "cull_mode", "primitive_type",
              "version", "color_pass_flags", "wireframe", "ubershader")
PACKED_WORDS = ("packed_0", "packed_1", "packed_2")


class ShadowReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = HEADER.read_text(encoding="utf-8")

    def assert_controls(self, check, *mutations):
        check(compact(self.source))
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(self.source.count(before), 1)
                mutant = compact(self.source.replace(before, after, 1))
                self.assertNotEqual(mutant, compact(self.source))
                with self.assertRaises(AssertionError):
                    check(mutant)

    def test_complete_typed_key_identity(self):
        def check(source):
            self.assertIn(compact("using LabelPipelineKey = SceneShaderForwardClustered::ShaderData::PipelineKey;"),
                          source)
            fields = [f"p_a.{field} == p_b.{field}" for field in KEY_FIELDS]
            fields.extend(f"a.{word} == b.{word}" for word in PACKED_WORDS)
            expected = """
                const auto &a = p_a.shader_specialization;
                const auto &b = p_b.shader_specialization;
            """ + "return " + " && ".join(fields) + ";"
            self.assertEqual(body(source, "static bool same_key("), compact(expected))

        self.assert_controls(check,
                             *((f"p_a.{field} == p_b.{field}", "true") for field in KEY_FIELDS),
                             *((f"a.{word} == b.{word}", "true") for word in PACKED_WORDS))

    def test_independent_creation_and_input_evidence(self):
        def check(source):
            observation = body(source, "struct PipelineObservation")
            require_order(observation, "uint64_t input_mask = 0;", "RD::VertexFormatID vertex_format = -1;",
                          "LabelPipelineKey requested{};", "LabelPipelineKey created{};",
                          "RID creation_shader;", "RID creation_pipeline;", "RD::PipelineDepthStencilState depth{};",
                          "PipelineResult result = PipelineResult::MISSING;", "uint32_t output_mask = 0;",
                          "bool unblended_color_and_label = false;")
            ready = body(source, "static bool ready(")
            self.assertEqual(ready, compact("""
                const auto &key = p_entry.requested;
                const auto &spec = key.shader_specialization;
                const auto &depth = p_entry.depth;
                return p_entry.result == PipelineResult::SPECIALIZED && p_surface.eligible() &&
                    p_surface.owner.matches(p_entry.owner) && p_surface.slot == p_entry.slot && p_entry.surface_index == 0 &&
                    p_entry.shader.is_valid() && p_entry.shader == p_entry.creation_shader &&
                    p_entry.pipeline == p_surface.pipeline && p_entry.pipeline == p_entry.creation_pipeline &&
                    p_entry.shader_version == Shader::ShaderData::RECEIVER_LABEL_VERSION &&
                    p_entry.input_mask != 0 && p_entry.vertex_format >= 0 && key.vertex_format_id == p_entry.vertex_format &&
                    key.framebuffer_format_id == p_format && key.version == Shader::PIPELINE_VERSION_COLOR_PASS &&
                    key.color_pass_flags == Shader::PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL &&
                    key.primitive_type == RSE::PRIMITIVE_TRIANGLES && static_cast<uint32_t>(key.cull_mode) < RD::POLYGON_CULL_MAX &&
                    !key.wireframe && !key.ubershader && !spec.bits_0.use_forward_gi &&
                    !spec.bits_0.use_directional_soft_shadows && !spec.bits_1.cluster_has_area_light &&
                    !spec.bits_1.multimesh && !spec.bits_1.multimesh_format_2d && !spec.bits_1.multimesh_has_color &&
                    !spec.bits_1.multimesh_has_custom_data && !spec.bits_1.use_lightmap_specular && !spec.bits_1.material_feedback &&
                    same_key(key, p_entry.created) && depth.enable_depth_test && depth.enable_depth_write &&
                    depth.depth_compare_operator == RD::COMPARE_OP_GREATER_OR_EQUAL && !depth.enable_stencil &&
                    !depth.enable_depth_range && p_entry.output_mask == 3 && p_entry.unblended_color_and_label;
            """))

        self.assert_controls(check,
                             ("p_entry.result == PipelineResult::SPECIALIZED",
                              "(p_entry.result == PipelineResult::SPECIALIZED || p_entry.result == PipelineResult::PENDING)"),
                             ("p_entry.result == PipelineResult::SPECIALIZED",
                              "(p_entry.result == PipelineResult::SPECIALIZED || p_entry.result == PipelineResult::FALLBACK)"),
                             ("p_entry.result == PipelineResult::SPECIALIZED",
                              "p_entry.result != PipelineResult::FAILED"),
                             ("p_entry.input_mask != 0", "true"),
                             ("key.vertex_format_id == p_entry.vertex_format", "true"),
                             ("same_key(key, p_entry.created)", "same_key(key, p_entry.requested)"),
                             ("p_entry.shader == p_entry.creation_shader", "true"),
                             ("p_entry.pipeline == p_entry.creation_pipeline", "true"),
                             ("depth.depth_compare_operator == RD::COMPARE_OP_GREATER_OR_EQUAL",
                              "depth.depth_compare_operator == RD::COMPARE_OP_EQUAL"),
                             ("p_entry.output_mask == 3", "p_entry.output_mask == 1"),
                             ("p_entry.unblended_color_and_label;", "true;"))

    def test_two_ordered_surfaces_and_exact_sharing(self):
        def check(source):
            light = body(body(source, "struct LightingFacts"), "bool eligible() const")
            self.assertEqual(light, compact("""
                return directional_light.is_valid() && submitted_lights == 1 && zero_angular_size &&
                    directional_soft == Observed::DISABLED && area_light == Observed::DISABLED;
            """))
            pair = body(source, "static bool ready_pair(")
            self.assertEqual(pair, compact("""
                const auto &a = p_pair.entries[0];
                const auto &b = p_pair.entries[1];
                if (a.pipeline == b.pipeline && (a.shader != b.shader || !same_key(a.requested, b.requested))) {
                    return false;
                }
                return p_pair.count == 2 && p_facts.camera.matches(p_pair.camera) && p_pair.lighting.eligible() &&
                    p_pair.framebuffer.is_valid() && p_pair.framebuffer == p_facts.label_framebuffer && p_pair.format >= 0 &&
                    ready(a, p_facts.surfaces[0], p_pair.format) &&
                    ready(b, p_facts.surfaces[1], p_pair.format);
            """))

        self.assert_controls(check, ("b = p_pair.entries[1]", "b = p_pair.entries[0]"),
                             ("ready(b, p_facts.surfaces[1], p_pair.format)", "true"),
                             ("ready(b, p_facts.surfaces[1], p_pair.format)", "ready(b, p_facts.surfaces[0], p_pair.format)"),
                             ("a.shader != b.shader || !same_key(a.requested, b.requested)",
                              "a.shader != b.shader && !same_key(a.requested, b.requested)"),
                             ("p_pair.framebuffer == p_facts.label_framebuffer", "true"),
                             ("submitted_lights == 1", "submitted_lights >= 1"),
                             ("area_light == Observed::DISABLED", "area_light != Observed::ENABLED"))

    def test_misses_and_cancellation_retire_admission(self):
        def check(source):
            self.assertEqual(body(source, "void cancel()"), compact("""
                arm.cancel();
                spent = true;
                context = nullptr;
            """))
            self.assertEqual(body(source, "const PassContext *consume("), compact("""
                if (spent || context || !ready_pair(p_facts, p_pair) || !Shader::ShaderData::receiver_label_available()) {
                    cancel();
                    return nullptr;
                }
                context = arm.consume(p_facts);
                if (!context) {
                    cancel();
                    return nullptr;
                }
                prepared = p_pair;
                return context;
            """))

        self.assert_controls(check,
                             ("arm.cancel();", ""),
                             ("spent || context || !ready_pair(p_facts, p_pair)", "spent || context"),
                             ("!ready_pair(p_facts, p_pair) || !Shader::ShaderData::receiver_label_available()",
                              "!ready_pair(p_facts, p_pair)"),
                             ("cancel();\n\t\t\treturn nullptr;\n\t\t}\n\t\tcontext = arm.consume",
                              "return nullptr;\n\t\t}\n\t\tcontext = arm.consume"),
                             ("prepared = p_pair;", ""))

    def test_submission_spent_and_reobserved(self):
        def check(source):
            self.assertEqual(body(source, "bool confirm("), compact("""
                if (spent || !context) {
                    cancel();
                    return false;
                }
                spent = true;
                const PipelinePair &actual = p_list.bindings;
                const auto &ordinals = p_list.ordinals;
                if (!p_list.sealed || !p_list.epoch || p_list.command < 0 || ordinals[0] < 0 ||
                    ordinals[1] <= ordinals[0] || ordinals[1] - ordinals[0] != 1 ||
                    !p_list.facts.eligible(context->scope) || !ready_pair(p_list.facts, actual) ||
                    p_list.facts.ordinary_depth_framebuffer != context->facts.ordinary_depth_framebuffer ||
                    p_list.facts.contact_enabled != context->facts.contact_enabled ||
                    p_list.facts.allowed_directional_pass_zero != context->facts.allowed_directional_pass_zero ||
                    actual.framebuffer != prepared.framebuffer || actual.format != prepared.format ||
                    actual.lighting.directional_light != prepared.lighting.directional_light ||
                    !Shader::ShaderData::receiver_label_available()) {
                    return false;
                }
                for (uint32_t i = 0; i < 2; ++i) {
                    const auto &a = actual.entries[i];
                    const auto &b = prepared.entries[i];
                    if (!a.owner.matches(b.owner) || a.slot != b.slot || a.shader != b.shader ||
                        a.pipeline != b.pipeline || a.input_mask != b.input_mask || !same_key(a.requested, b.requested)) {
                        return false;
                    }
                }
                return true;
            """))

        self.assert_controls(check, ("if (spent || !context)", "if (!context)"),
                             ("spent = true;\n\t\tconst PipelinePair", "const PipelinePair"),
                             ("actual = p_list.bindings", "actual = prepared"),
                             ("!p_list.sealed || !p_list.epoch || p_list.command < 0", "false"),
                             ("ordinals[1] <= ordinals[0] || ordinals[1] - ordinals[0] != 1",
                              "ordinals[1] != ordinals[0] + 1"),
                             ("!p_list.facts.eligible(context->scope)", "false"),
                             ("!ready_pair(p_list.facts, actual)", "false"),
                             ("actual.lighting.directional_light != prepared.lighting.directional_light", "false"),
                             ("i < 2; ++i", "i < 1; ++i"),
                             ("a = actual.entries[i]", "a = prepared.entries[i]"),
                             ("a.input_mask != b.input_mask", "false"),
                             ("a.pipeline != b.pipeline", "false"))


if __name__ == "__main__":
    unittest.main()
