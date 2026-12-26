"""Source controls for the guarded RenderingDevice shadow facts query."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


DEVICE = Path(__file__).resolve().parents[3] / "egp-engine/servers/rendering"
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"
SIGNATURE = "std::optional<RenderingDevice::ShadowPipelineFacts> RenderingDevice::shadow_pipeline_get_facts(RID p_pipeline)"
DECLARATION = "[[nodiscard]] std::optional<ShadowPipelineFacts> shadow_pipeline_get_facts(RID p_pipeline);"


class ShadowDeviceFactsTests(unittest.TestCase):
    def assert_controls(self, extension, check, *mutations):
        # Isolate the query so adjacent creation-state work cannot shift mutation anchors.
        source = (DEVICE / f"rendering_device.{extension}").read_text(encoding="utf-8")
        marker = "struct ShadowPipelineFacts" if extension == "h" else SIGNATURE
        start = source.rfind("#if", 0, source.index(marker))
        end = source.index("#endif", source.index(marker)) + len("#endif")
        self.assertGreaterEqual(start, 0)
        self.assert_segment_controls(source[start:end], check, *mutations)

    def assert_segment_controls(self, segment, check, *mutations):
        original = compact(segment)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(segment.count(before), 1)
                changed = compact(segment.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_dual_guard_and_owned_result(self):
        def check(segment):
            facts = """
                RID pipeline;
                RID shader;
                ShaderReflection reflection;
                FramebufferFormatID format;
                uint32_t pass_index;
                uint32_t views;
                int32_t vrs_attachment;
                Vector<FramebufferPass> passes;
                Vector<AttachmentFormat> attachments;
            """
            self.assertEqual(segment, compact(GUARD + "struct ShadowPipelineFacts {" + facts + "};" +
                                              DECLARATION + "#endif"))

        self.assert_controls("h", check, (GUARD, "#if defined(TESTS_ENABLED)"),
                             (GUARD, GUARD.replace(" && ", " || ")),
                             ("ShaderReflection reflection;", "const ShaderReflection &reflection;"),
                             ("Vector<FramebufferPass> passes;", "const Vector<FramebufferPass> &passes;"),
                             ("Vector<AttachmentFormat> attachments;", "const Vector<AttachmentFormat> &attachments;"))

    def test_live_pipeline_shader_and_reflection(self):
        def check(segment):
            query = body(segment, SIGNATURE)
            self.assertEqual(segment, compact(GUARD + SIGNATURE + "{") + query + "}#endif")
            self.assertTrue(query.startswith(compact("""
                _THREAD_SAFE_METHOD_
                const RenderPipeline *pipeline = render_pipeline_owner.get_or_null(p_pipeline);
                if (!pipeline || !pipeline->driver_id) { return std::nullopt; }
                const Shader *shader = shader_owner.get_or_null(pipeline->shader);
                if (!shader || !shader->driver_id || shader->driver_id != pipeline->shader_driver_id ||
                    shader->pipeline_type != PIPELINE_TYPE_RASTERIZATION ||
                    !pipeline->stage_bits.has_flag(RDD::PIPELINE_STAGE_FRAGMENT_SHADER_BIT) ||
                    !shader->stages_vector.has(SHADER_STAGE_FRAGMENT)) { return std::nullopt; }
            """)))
            self.assertTrue(query.endswith(compact("""
                return ShadowPipelineFacts{p_pipeline, pipeline->shader, static_cast<const ShaderReflection &>(*shader),
                    format, pass_index, key.view_count, key.vrs_attachment, key.passes, key.attachments};
            """)))
            self.assertEqual(re.findall(r"return(?:std::nullopt|ShadowPipelineFacts)", query),
                             ["returnstd::nullopt"] * 7 + ["returnShadowPipelineFacts"])
            self.assertEqual(query.count("return"), 8)

        self.assert_controls("cpp", check, (GUARD, "#if defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                             (GUARD, GUARD.replace(" && ", " || ")),
                             ("_THREAD_SAFE_METHOD_", ""),
                             ("!pipeline || !pipeline->driver_id", "!pipeline"),
                             ("shader_owner.get_or_null(pipeline->shader)", "shader_owner.get_or_null(p_pipeline)"),
                             ("shader->driver_id != pipeline->shader_driver_id", "false"),
                             ("!pipeline->stage_bits.has_flag(RDD::PIPELINE_STAGE_FRAGMENT_SHADER_BIT)", "false"),
                             ("!shader->stages_vector.has(SHADER_STAGE_FRAGMENT)", "false"),
                             ("static_cast<const ShaderReflection &>(*shader)", "ShaderReflection{}"))

    def test_selected_pass_and_entire_resolved_layout(self):
        def check(segment):
            require_order(body(segment, SIGNATURE), """
                const FramebufferFormatID format = pipeline->validation.framebuffer_format;
                const uint32_t pass_index = pipeline->validation.render_pass;
                const FramebufferFormat *resolved = framebuffer_formats.getptr(format);
                if (!resolved || !resolved->E || resolved->E->get() != format || !resolved->render_pass) {
                    return std::nullopt;
                }
                const FramebufferFormatKey &key = resolved->E->key();
                if (pass_index >= uint32_t(key.passes.size()) || key.attachments.is_empty() ||
                    !key.view_count || key.view_count != resolved->view_count) { return std::nullopt; }
                const FramebufferPass &pass = key.passes[pass_index];
            """, "format, pass_index, key.view_count, key.vrs_attachment, key.passes, key.attachments };")

        self.assert_controls("cpp", check,
                             ("pipeline->validation.framebuffer_format", "0"),
                             ("pipeline->validation.render_pass", "0"),
                             ("resolved->E->get() != format", "false"),
                             ("pass_index >= uint32_t(key.passes.size())", "false"),
                             ("key.view_count != resolved->view_count", "false"),
                             ("key.passes[pass_index]", "key.passes[0]"),
                             ("key.vrs_attachment, key.passes, key.attachments", "-1, {}, {}"))

    def test_missing_attachment_evidence_denies_facts(self):
        def check(segment):
            require_order(body(segment, SIGNATURE), """
                if (pass.color_attachments.is_empty() || pass.depth_attachment < 0 ||
                    pass.depth_attachment >= key.attachments.size() ||
                    key.attachments[pass.depth_attachment].usage_flags == AttachmentFormat::UNUSED_ATTACHMENT) {
                    return std::nullopt;
                }
                bool has_color = false;
                for (int32_t index : pass.color_attachments) {
                    if (index == ATTACHMENT_UNUSED) { continue; }
                    if (index < 0 || index >= key.attachments.size() ||
                        key.attachments[index].usage_flags == AttachmentFormat::UNUSED_ATTACHMENT) { return std::nullopt; }
                    has_color = true;
                }
                if (!has_color) { return std::nullopt; }
            """, "return ShadowPipelineFacts{")

        self.assert_controls("cpp", check,
                             ("pass.color_attachments.is_empty()", "false"),
                             ("pass.depth_attachment < 0", "false"),
                             ("pass.depth_attachment >= key.attachments.size()", "false"),
                             ("key.attachments[pass.depth_attachment].usage_flags == AttachmentFormat::UNUSED_ATTACHMENT", "false"),
                             ("if (index == ATTACHMENT_UNUSED) {\n\t\t\tcontinue;", "if (index == ATTACHMENT_UNUSED) {\n\t\t\treturn std::nullopt;"),
                             ("index < 0 || index >= key.attachments.size()", "false"),
                             ("key.attachments[index].usage_flags == AttachmentFormat::UNUSED_ATTACHMENT", "false"),
                             ("bool has_color = false;", "bool has_color = true;"),
                             ("if (!has_color)", "if (false)"))


    def test_retention_fields_keep_debug_precedence_and_dual_guard(self):
        header = (DEVICE / "rendering_device.h").read_text(encoding="utf-8")
        start = header.index("struct RenderPipeline {")
        end = header.index("RID_Owner<RenderPipeline, true> render_pipeline_owner;", start)
        dual_elif = GUARD.replace("#if ", "#elif ", 1)

        def check(source):
            pipeline = body(source, "struct RenderPipeline")
            self.assertTrue(pipeline.startswith(compact("""
                #ifdef DEBUG_ENABLED
                struct Validation {
                    FramebufferFormatID framebuffer_format;
                    uint32_t render_pass = 0;
                    uint32_t dynamic_state = 0;
                    VertexFormatID vertex_format;
                    bool uses_restart_indices = false;
                    uint32_t primitive_minimum = 0;
                    uint32_t primitive_divisor = 0;
                } validation;
            """ + dual_elif + """
                struct Validation {
                    FramebufferFormatID framebuffer_format;
                    uint32_t render_pass;
                } validation;
                #endif
                RID shader;
                RDD::ShaderID shader_driver_id;
            """)))
            self.assertEqual(pipeline.count("structValidation"), 2)

        self.assert_segment_controls(header[start:end], check,
                                     ("#ifdef DEBUG_ENABLED", "#if 0"),
                                     (dual_elif, "#else"),
                                     (dual_elif, "#elif defined(TESTS_ENABLED)"),
                                     ("uint32_t render_pass;", "uint32_t render_pass = 0;"),
                                     ("FramebufferFormatID framebuffer_format;\n\t\t\tuint32_t render_pass;",
                                      "FramebufferFormatID framebuffer_format = INVALID_ID;\n\t\t\tuint32_t render_pass;"))

    def test_creation_records_actual_resolved_format_pass_and_shader(self):
        implementation = (DEVICE / "rendering_device.cpp").read_text(encoding="utf-8")
        start = implementation.index("RID RenderingDevice::render_pipeline_create(")
        end = implementation.index("bool RenderingDevice::render_pipeline_is_valid(", start)
        dual_elif = GUARD.replace("#if ", "#elif ", 1)

        def check(source):
            creation = body(source, "RID RenderingDevice::render_pipeline_create(")
            require_order(creation, """
                Shader *shader = shader_owner.get_or_null(p_shader);
            """, """
                if (p_framebuffer_format == INVALID_ID) {
                    p_framebuffer_format = framebuffer_format_create(Vector<AttachmentFormat>());
                }
                ERR_FAIL_COND_V(!framebuffer_formats.has(p_framebuffer_format), RID());
                fb_format = framebuffer_formats[p_framebuffer_format];
            """, "ERR_FAIL_COND_V_MSG(p_for_render_pass >= uint32_t(fb_format.E->key().passes.size()), RID(),",
                "const FramebufferPass &pass = fb_format.E->key().passes[p_for_render_pass]; uint32_t output_mask = 0;",
                "const FramebufferPass &pass = fb_format.E->key().passes[p_for_render_pass];",
                "ERR_FAIL_COND_V(p_blend_state.attachments.size() < pass.color_attachments.size(), RID());",
                "pipeline.driver_id = driver->render_pipeline_create(shader->driver_id,",
                "fb_format.render_pass, p_for_render_pass, p_specialization_constants);",
                "ERR_FAIL_COND_V(!pipeline.driver_id, RID());", """
                pipeline.shader = p_shader;
                pipeline.shader_driver_id = shader->driver_id;
            """, """
                #ifdef DEBUG_ENABLED
                pipeline.validation.dynamic_state = p_dynamic_state_flags;
                pipeline.validation.framebuffer_format = p_framebuffer_format;
                pipeline.validation.render_pass = p_for_render_pass;
            """, dual_elif + """
                pipeline.validation = {p_framebuffer_format, p_for_render_pass};
                #endif
                RID id = render_pipeline_owner.make_rid(pipeline);
            """, "_add_dependency(id, p_shader);", "return id;")
            self.assertEqual(creation.count("pipeline.validation="), 1)

        self.assert_segment_controls(implementation[start:end], check,
                                     ("p_framebuffer_format = framebuffer_format_create(Vector<AttachmentFormat>());", ""),
                                     ("passes[p_for_render_pass];\n\t\tuint32_t output_mask", "passes[0];\n\t\tuint32_t output_mask"),
                                     ("passes[p_for_render_pass];\n\tERR_FAIL_COND_V(p_blend_state", "passes[0];\n\tERR_FAIL_COND_V(p_blend_state"),
                                     ("fb_format.render_pass,\n\t\t\tp_for_render_pass,", "fb_format.render_pass,\n\t\t\t0,"),
                                     ("ERR_FAIL_COND_V(!pipeline.driver_id, RID());", ""),
                                     ("pipeline.shader = p_shader;", "pipeline.shader = RID();"),
                                     ("pipeline.shader_driver_id = shader->driver_id;", "pipeline.shader_driver_id = {};"),
                                     ("pipeline.validation.render_pass = p_for_render_pass;", "pipeline.validation.render_pass = 0;"),
                                     (dual_elif, "#else"),
                                     ("pipeline.validation = { p_framebuffer_format, p_for_render_pass };", "pipeline.validation = {};"),
                                     ("pipeline.validation = { p_framebuffer_format, p_for_render_pass };",
                                      "pipeline.validation = { p_framebuffer_format, 0 };"),
                                     ("_add_dependency(id, p_shader);", "_add_dependency(id, RID());"),
                                     ("render_pipeline_owner.make_rid(pipeline)", "render_pipeline_owner.make_rid(RenderPipeline{})"))

    def test_owner_retires_pipeline_metadata_with_dependency(self):
        implementation = (DEVICE / "rendering_device.cpp").read_text(encoding="utf-8")
        start = implementation.index("void RenderingDevice::free_rid(RID p_rid)")
        end = implementation.index("} else if (compute_pipeline_owner.owns(p_id))", start)

        def check(source):
            require_order(body(source, "void RenderingDevice::free_rid("),
                          "_free_dependencies(p_rid);", "_free_internal(p_rid);")
            require_order(source, """
                else if (render_pipeline_owner.owns(p_id)) {
                    RenderPipeline *pipeline = render_pipeline_owner.get_or_null(p_id);
                    frames[frame].render_pipelines_to_dispose_of.push_back(*pipeline);
                    render_pipeline_owner.free(p_id);
            """)

        dependency_start = implementation.index("void RenderingDevice::_free_dependencies(RID p_id)")
        dependency_end = implementation.index("void RenderingDevice::_replace_dependency(", dependency_start)

        def check_dependency(source):
            require_order(body(source, "void RenderingDevice::_free_dependencies(RID p_id)"), """
                _THREAD_SAFE_METHOD_
                HashMap<RID, HashSet<RID>>::Iterator E = dependency_map.find(p_id);
                if (E) {
                    while (E->value.size()) { free_rid(*E->value.begin()); }
                    dependency_map.remove(E);
                }
            """)

        self.assert_segment_controls(implementation[dependency_start:dependency_end], check_dependency,
                                     ("free_rid(*E->value.begin());", "E->value.clear();"))
        self.assert_segment_controls(implementation[start:end], check,
                                     ("_free_dependencies(p_rid);", ""),
                                     ("render_pipeline_owner.get_or_null(p_id)", "render_pipeline_owner.get_or_null(RID())"),
                                     ("render_pipeline_owner.free(p_id);", ""),
                                     ("render_pipeline_owner.free(p_id);", "render_pipeline_owner.free(RID());"))


if __name__ == "__main__":
    unittest.main()
