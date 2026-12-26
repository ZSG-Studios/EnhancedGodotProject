"""Portable controls for the non-admitting local Forward+ readiness adapter."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FORWARD = (Path(__file__).resolve().parents[3] /
           "egp-engine/servers/rendering/renderer_rd/forward_clustered")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)"


class ShadowLocalReadinessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.local = compact((FORWARD / "egp_shadow_local_readiness.h").read_text(encoding="utf-8"))
        cls.validation = compact((FORWARD / "egp_shadow_validation.h").read_text(encoding="utf-8"))
        cls.creator = compact((FORWARD / "egp_shadow_pipeline_creator.h").read_text(encoding="utf-8"))

    def check_control(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, compact(after))
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(after), 1))

    def test_guard_and_both_output_types_remain_unverified(self):
        def verify(source):
            self.assertTrue(source.startswith(compact("#pragma once" + GUARD + "#include")))
            self.assertTrue(source.endswith("}#endif"))
            self.assertEqual(re.findall(r"#(pragma|if|include|endif)", source),
                             ["pragma", "if", "include", "include", "include", "endif"])
            require_order(source, "enum class Result { REJECTED, OUTPUT_TYPES_UNVERIFIED };",
                          "static constexpr bool activation_enabled = false;")
            inspect = body(source, "Result inspect(")
            self.assertEqual(re.findall(r"returnResult::(\w+);", inspect),
                             ["REJECTED", "REJECTED", "OUTPUT_TYPES_UNVERIFIED"])
            for forbidden in ("RECEIVER_LABEL_VERSION", "receiver_label_available(", "shadow_pipeline_get_facts(",
                              "RD::get_singleton(", "PassContext", "render_pipeline_create("):
                self.assertNotIn(forbidden, source)

        self.check_control(self.local, verify,
                           (GUARD, GUARD.replace(" && defined(TOOLS_ENABLED)", "")),
                           ("activation_enabled = false;", "activation_enabled = true;"),
                           ("REJECTED, OUTPUT_TYPES_UNVERIFIED", "REJECTED, OUTPUT_TYPES_UNVERIFIED, READY"),
                           ("return Result::OUTPUT_TYPES_UNVERIFIED;", "return Result::READY;"))

    def test_inspection_retires_before_rejection_and_rechecks_material_order(self):
        def verify(source):
            require_order(source, "const Scope scope; ShadowPrivateProof proof;",
                          "using DeviceFacts = std::array<std::optional<RD::ShadowPipelineFacts>, 2>;",
                          "scope(p_scope), proof(p_manifest, p_created) {}")
            self.assertEqual(body(source, "bool bind("), compact("return proof.bind(scope, p_materials, p_live);"))
            self.assertEqual(body(source, "void retire()"), compact("proof.retire();"))
            require_order(body(source, "Result inspect("),
                          "const bool current = proof.recheck(p_materials, p_live); retire();",
                          "if (!current || !p_facts.eligible(scope) || !p_lighting.eligible() || p_target.format < 0 || "
                          "!p_target.matches(p_facts.label_framebuffer, p_target.format)) { return Result::REJECTED; }",
                          "for (uint32_t i = 0; i < 2; ++i) { "
                          "if (!p_devices[i] || !matches(p_live.draws[i], p_facts.surfaces[i], *p_devices[i], p_target)) "
                          "{ return Result::REJECTED; } }",
                          "return Result::OUTPUT_TYPES_UNVERIFIED;")

        self.check_control(self.local, verify, ("proof.recheck(p_materials, p_live);", "true;"),
                           ("p_live);\n\t\tretire();", "p_live);"),
                           ("proof.retire();", ""),
                           ("!p_devices[i] ||", ""), ("i < 2", "i < 1"),
                           ("p_live.draws[i], p_facts.surfaces[i]", "p_live.draws[1 - i], p_facts.surfaces[i]"),
                           ("*p_devices[i], p_target", "*p_devices[0], p_target"),
                           ("!p_target.matches(p_facts.label_framebuffer, p_target.format)", "false"))

    def test_local_zero_and_masks_belong_to_actual_private_shader(self):
        def verify(source):
            require_order(source, "const auto &reflection = p_device.reflection;",
                          "if (p_binding.local_variant != 0 || !p_binding.producer.matches(p_surface.owner) || "
                          "p_device.pipeline != p_surface.pipeline || p_device.shader != p_binding.private_shader || "
                          "reflection.pipeline_type != RD::PIPELINE_TYPE_RASTERIZATION || reflection.has_multiview || "
                          "reflection.vertex_input_mask != p_binding.vertex_mask || reflection.fragment_output_mask != 3 || "
                          "p_device.pass_index != 0 || p_device.format != p_target.format) { return false; }")

        self.check_control(body(self.local, "static bool matches("), verify,
                           ("p_binding.local_variant != 0", "p_binding.local_variant != 50"),
                           ("!p_binding.producer.matches(p_surface.owner)", "false"),
                           ("p_device.pipeline != p_surface.pipeline", "false"),
                           ("p_device.shader != p_binding.private_shader", "p_device.shader != p_binding.stock_shader"),
                           ("reflection.vertex_input_mask != p_binding.vertex_mask", "false"),
                           ("reflection.fragment_output_mask != 3", "(reflection.fragment_output_mask & 3) == 0"),
                           ("p_device.pass_index != 0", "false"))

    def test_resolved_layout_is_independent_of_expected_target_layout(self):
        def verify(source):
            require_order(source,
                          "const PrivateFramebufferEvidence resolved{ p_target.framebuffer, p_device.format, p_target.extent, "
                          "p_device.views, p_device.vrs_attachment, p_device.passes, p_device.attachments, "
                          "p_target.textures, p_target.owners };",
                          "if (!resolved.matches(p_target.framebuffer, p_target.format)) { return false; }",
                          "for (int i = 0; i < p_target.attachments.size(); ++i) { "
                          "const auto &a = p_target.attachments[i]; const auto &b = p_device.attachments[i]; "
                          "if (a.format != b.format || a.samples != b.samples || a.usage_flags != b.usage_flags) "
                          "{ return false; } }")

        self.check_control(body(self.local, "static bool matches("), verify,
                           ("p_device.passes, p_device.attachments", "p_target.passes, p_target.attachments"),
                           ("!resolved.matches(p_target.framebuffer, p_target.format)", "false"),
                           ("const auto &b = p_device.attachments[i];", "const auto &b = p_target.attachments[i];"),
                           ("a.format != b.format", "false"), ("a.samples != b.samples", "false"),
                           ("a.usage_flags != b.usage_flags", "false"))

    def test_phase_and_depth_evidence_are_independent_of_reflection(self):
        def verify(source):
            require_order(body(source, "Result inspect("),
                          "if (!current || !p_facts.eligible(scope) || !p_lighting.eligible() ||",
                          "!p_target.matches(p_facts.label_framebuffer, p_target.format))")
            preflight = body(body(source, "struct Preflight"), "bool eligible(")
            require_order(preflight, "!p_scope.camera.matches(camera)",
                          "light_shadows != (camera.phase == Phase::ON ? Observed::ENABLED : Observed::DISABLED)",
                          "ordinary_depth_framebuffer != label_framebuffer",
                          "plain_depth_valid_buffers", "full_color_clear_zero_label_and_depth")
            require_order(body(body(source, "struct SurfaceFacts"), "bool eligible()"),
                          "specialized_label_pipeline_ready && greater_equal_test_and_depth_write && color_and_label_writes;")
            target = body(source, "bool matches(RID p_framebuffer")
            require_order(target, "pass.depth_attachment != 3 || pass.depth_resolve_attachment != RD::ATTACHMENT_UNUSED",
                          "return attachments[0].format == RD::DATA_FORMAT_R16G16B16A16_SFLOAT && "
                          "attachments[1].format == RD::DATA_FORMAT_R32_UINT && "
                          "(attachments[3].format == RD::DATA_FORMAT_D24_UNORM_S8_UINT || "
                          "attachments[3].format == RD::DATA_FORMAT_D32_SFLOAT_S8_UINT);")

        self.check_control(self.local + self.validation + self.creator, verify,
                           ("!p_facts.eligible(scope) ||", ""), ("!p_lighting.eligible() ||", ""),
                           ("light_shadows != (camera.phase == Phase::ON ? Observed::ENABLED : Observed::DISABLED)", "false"),
                           ("ordinary_depth_framebuffer != label_framebuffer", "true"),
                           ("&& plain_depth_valid_buffers", ""), ("&& full_color_clear_zero_label_and_depth", ""),
                           ("&& greater_equal_test_and_depth_write", ""),
                           ("attachments[0].format == RD::DATA_FORMAT_R16G16B16A16_SFLOAT", "true"),
                           ("attachments[1].format == RD::DATA_FORMAT_R32_UINT", "true"),
                           ("pass.depth_attachment != 3", "false"))


    def test_typed_inspect_cannot_bypass_original_check_or_admit(self):
        def verify(source):
            base = body(source, "Result inspect(")
            self.assertEqual(re.findall(r"returnResult::(\w+);", base),
                             ["REJECTED", "REJECTED", "OUTPUT_TYPES_UNVERIFIED"])
            require_order(source, "struct OutputObservation { ShadowOutputSelection reservation; "
                          "PendingShadowOutputs pending{}; };",
                          "using OutputFacts = std::array<std::optional<OutputObservation>, 2>;")
            typed = body(source, "Diagnosis inspect(")
            self.assertTrue(typed.startswith(compact(
                "if (inspect(p_materials, p_live, p_facts, p_lighting, p_target, p_devices) == Result::REJECTED) "
                "{ return { Result::REJECTED, OutputIssue::BASE_REJECTED }; }")))
            self.assertEqual(re.findall(r"return\{Result::(\w+),OutputIssue::(\w+)", typed), [
                ("REJECTED", "BASE_REJECTED"),
                ("REJECTED", "SELECTION_MISMATCH"),
                ("REJECTED", "COLOR_MISMATCH"),
                ("REJECTED", "LABEL_MISMATCH"),
                ("OUTPUT_TYPES_UNVERIFIED", "DESCRIPTOR_MISSING"),
                ("REJECTED", "ATTEMPT_CONFLICT"),
                ("OUTPUT_TYPES_UNVERIFIED", "GENERATION_OWNER_UNVERIFIED"),
            ])
            self.assertTrue(typed.endswith(compact(
                "return { Result::OUTPUT_TYPES_UNVERIFIED, OutputIssue::GENERATION_OWNER_UNVERIFIED };")))

        self.check_control(self.local, verify,
                           ("p_target, p_devices) == Result::REJECTED", "p_target, p_devices) != Result::REJECTED"),
                           ("{ Result::REJECTED, OutputIssue::BASE_REJECTED }",
                            "{ Result::OUTPUT_TYPES_UNVERIFIED, OutputIssue::BASE_REJECTED }"),
                           ("return Result::OUTPUT_TYPES_UNVERIFIED;", "return Result::READY;"),
                           ("{ Result::OUTPUT_TYPES_UNVERIFIED, OutputIssue::GENERATION_OWNER_UNVERIFIED }",
                            "{ Result::READY, OutputIssue::GENERATION_OWNER_UNVERIFIED }"))

    def test_present_descriptors_are_joined_to_their_own_reservation_before_missing_result(self):
        def verify(source):
            require_order(source,
                          "for (uint32_t i = 0; i < p_outputs.size(); ++i) { if (!p_outputs[i]) { continue; }",
                          "const auto &observation = *p_outputs[i]; const auto &pending = observation.pending;",
                          "const auto &selection = pending.selection;",
                          "if (!observation.reservation.matches(selection) || "
                          "pending.stage != RenderingDeviceCommons::SHADER_STAGE_FRAGMENT || "
                          "selection.private_generation != p_live.private_generation || "
                          "selection.private_version != p_live.draws[i].private_version || "
                          "selection.local_variant != 0 || selection.local_variant != p_live.draws[i].local_variant) "
                          "{ return { Result::REJECTED, OutputIssue::SELECTION_MISMATCH, i }; }",
                          "if (!output_matches(pending.outputs[0], 0, selection)) "
                          "{ return { Result::REJECTED, OutputIssue::COLOR_MISMATCH, i }; }",
                          "if (!output_matches(pending.outputs[1], 1, selection)) "
                          "{ return { Result::REJECTED, OutputIssue::LABEL_MISMATCH, i }; } }",
                          "if (!p_outputs[0] || !p_outputs[1]) { return { Result::OUTPUT_TYPES_UNVERIFIED, "
                          "OutputIssue::DESCRIPTOR_MISSING, p_outputs[0] ? 1u : 0u }; }",
                          "const auto &a = p_outputs[0]->pending.selection;",
                          "const auto &b = p_outputs[1]->pending.selection;",
                          "if (a.private_version == b.private_version ? !a.matches(b) : a.attempt == b.attempt) "
                          "{ return { Result::REJECTED, OutputIssue::ATTEMPT_CONFLICT }; }")

        self.check_control(body(self.local, "Diagnosis inspect("), verify,
                           ("continue;", "return { Result::OUTPUT_TYPES_UNVERIFIED, OutputIssue::DESCRIPTOR_MISSING, i };"),
                           ("!observation.reservation.matches(selection)", "!selection.matches(selection)"),
                           ("pending.stage != RenderingDeviceCommons::SHADER_STAGE_FRAGMENT", "false"),
                           ("selection.private_generation != p_live.private_generation", "false"),
                           ("p_live.draws[i].private_version", "p_live.draws[1 - i].private_version"),
                           ("selection.local_variant != 0", "selection.local_variant != 50"),
                           ("pending.outputs[1], 1, selection", "pending.outputs[0], 1, selection"),
                           ("!a.matches(b)", "false"),
                           ("a.attempt == b.attempt", "false"))

    def test_descriptor_rows_refuse_wrong_entry_and_scalar_layout(self):
        def verify(source):
            require_order(source,
                          "if (p_location > 1 || p_row.location != p_location || "
                          "p_row.variable_id != p_selection.variable_ids[p_location] || "
                          "p_row.variable_id == p_selection.entry_id || p_row.component != 0 || "
                          "p_row.storage != SpvStorageClassOutput || p_row.built_in != -1 || "
                          "p_row.width != 32 || p_row.signedness != 0) { return false; }",
                          "if (p_location == 0) { return p_row.flags == (SPV_REFLECT_TYPE_FLAG_FLOAT | "
                          "SPV_REFLECT_TYPE_FLAG_VECTOR) && p_row.format == SPV_REFLECT_FORMAT_R32G32B32A32_SFLOAT && "
                          "p_row.vector_components == 4 && p_row.lanes == 4; }",
                          "return p_row.flags == SPV_REFLECT_TYPE_FLAG_INT && p_row.format == SPV_REFLECT_FORMAT_R32_UINT && "
                          "p_row.vector_components == 0 && p_row.lanes == 1;")

        self.check_control(body(self.local, "static bool output_matches("), verify,
                           ("p_location > 1", "false"),
                           ("p_row.variable_id != p_selection.variable_ids[p_location]", "false"),
                           ("p_row.variable_id == p_selection.entry_id", "false"),
                           ("p_row.component != 0", "false"),
                           ("p_row.width != 32", "p_row.width != 16"),
                           ("p_row.signedness != 0", "false"),
                           ("p_row.format == SPV_REFLECT_FORMAT_R32G32B32A32_SFLOAT", "true"),
                           ("p_row.format == SPV_REFLECT_FORMAT_R32_UINT", "p_row.format == SPV_REFLECT_FORMAT_R32_SINT"),
                           ("p_row.vector_components == 0 && p_row.lanes == 1", "p_row.vector_components == 1"))


if __name__ == "__main__":
    unittest.main()
