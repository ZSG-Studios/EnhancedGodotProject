"""Portable source and mutation controls for private fragment output descriptors."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = (Path(__file__).resolve().parents[3] /
          "egp-engine/servers/rendering/renderer_rd/forward_clustered/egp_shadow_output_types.h")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS) && defined(TOOLS_ENABLED)"


class ShadowOutputTypesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(HEADER.read_text(encoding="utf-8"))

    def check_control(self, source, verify, *changes):
        verify(source)
        for old, new in changes:
            needle = compact(old)
            replacement = compact(new)
            with self.subTest(mutation=old):
                self.assertNotEqual(needle, replacement)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, replacement, 1))

    def test_private_guard_and_value_only_result(self):
        def verify(source):
            self.assertTrue(source.startswith(compact("#pragma once" + GUARD + "#include")))
            self.assertTrue(source.endswith("}#endif"))
            self.assertEqual(re.findall(r"#(pragma|if|include|endif)", source),
                             ["pragma", "if"] + ["include"] * 7 + ["endif"])
            self.assertEqual(body(source, "struct PendingShadowOutputs"), compact(
                "ShadowOutputSelection selection; RenderingDeviceCommons::ShaderStage stage; "
                "std::array<ShadowOutputRow, 2> outputs;"))
            self.assertEqual(body(source, "void retire()"), "spent=true;")
            for forbidden in ("spvReflectCreateShaderModule(", "RD::get_singleton(",
                              "RECEIVER_LABEL_VERSION", "receiver_label_available("):
                self.assertNotIn(forbidden, source)

        self.check_control(self.source, verify,
                           (GUARD, GUARD.replace(" && defined(TOOLS_ENABLED)", "")),
                           ("std::array<ShadowOutputRow, 2> outputs;", "const ShadowOutputRow *outputs;"),
                           ("void retire() { spent = true; }", "void retire() { spent = false; }"))

    def test_fresh_owner_issued_local_zero_selection_must_match(self):
        def verify(source):
            conditions = (
                "attempt", "attempt == p_live.attempt", "private_generation",
                "private_generation == p_live.private_generation", "private_version.is_valid()",
                "private_version == p_live.private_version", "local_variant == 0",
                "p_live.local_variant == 0", "fresh_compile", "p_live.fresh_compile",
                "selected_main", "p_live.selected_main", "entry_id", "entry_id == p_live.entry_id",
                "variable_ids[0]", "variable_ids[1]", "variable_ids[0] != variable_ids[1]",
                "variable_ids == p_live.variable_ids", "single_source_verified", "p_live.single_source_verified",
            )
            self.assertEqual(source, compact("return " + " && ".join(conditions) + ";"))

        self.check_control(body(self.source, "bool matches(const ShadowOutputSelection"), verify,
                           ("attempt == p_live.attempt", "true"),
                           ("private_generation == p_live.private_generation", "true"),
                           ("private_version == p_live.private_version", "true"),
                           ("local_variant == 0 && p_live.local_variant == 0",
                            "local_variant == 50 && p_live.local_variant == 50"),
                           ("local_variant == 0 && p_live.local_variant == 0", "local_variant == p_live.local_variant"),
                           ("entry_id == p_live.entry_id", "true"),
                           ("variable_ids[0] != variable_ids[1]", "true"),
                           ("fresh_compile && p_live.fresh_compile", "fresh_compile"),
                           ("single_source_verified && p_live.single_source_verified", "single_source_verified"))

    def test_plain_color_and_label_have_distinct_exact_types(self):
        def verify(source):
            self.assertEqual(body(source, "static bool numeric("), compact(
                "return p_traits.scalar.width == 32 && p_traits.scalar.signedness == 0 && "
                "p_traits.vector.component_count == p_components && !p_traits.matrix.column_count && "
                "!p_traits.matrix.row_count && !p_traits.matrix.stride;"))
            require_order(body(source, "static bool plain("),
                          "if (!type || p_var.location > 1 || p_var.component != 0 || p_var.storage_class != SpvStorageClassOutput || "
                          "p_var.built_in != -1 || (p_var.decoration_flags & SPV_REFLECT_DECORATION_BUILT_IN) || "
                          "p_var.member_count || p_var.members || p_var.array.dims_count || type->traits.array.dims_count || "
                          "type->struct_type_description || type->member_count || type->members || type->struct_member_name) "
                          "{ return false; }",
                          "const bool color = p_var.location == 0; const uint32_t components = color ? 4u : 0u;",
                          "if (!numeric(p_var.numeric, components) || !numeric(type->traits.numeric, components)) { return false; }",
                          "if (color) { return type->op == SpvOpTypeVector && "
                          "type->type_flags == (SPV_REFLECT_TYPE_FLAG_FLOAT | SPV_REFLECT_TYPE_FLAG_VECTOR) && "
                          "p_var.format == SPV_REFLECT_FORMAT_R32G32B32A32_SFLOAT; }",
                          "return type->op == SpvOpTypeInt && type->type_flags == SPV_REFLECT_TYPE_FLAG_INT && "
                          "p_var.format == SPV_REFLECT_FORMAT_R32_UINT;")

        self.check_control(self.source, verify, ("p_traits.scalar.width == 32", "p_traits.scalar.width == 16"),
                           ("p_traits.scalar.signedness == 0", "true"),
                           ("p_var.component != 0", "false"),
                           ("p_var.built_in != -1", "false"),
                           ("type->traits.array.dims_count", "0"),
                           ("p_var.location == 0", "p_var.location == 1"),
                           ("color ? 4u : 0u", "color ? 4u : 1u"),
                           ("!numeric(type->traits.numeric, components)", "false"),
                           ("SPV_REFLECT_FORMAT_R32G32B32A32_SFLOAT", "SPV_REFLECT_FORMAT_R32G32_SFLOAT"),
                           ("SPV_REFLECT_FORMAT_R32_UINT", "SPV_REFLECT_FORMAT_R32_SINT"))

    def test_capture_requires_selected_unique_fragment_entry_and_spends_attempt(self):
        def verify(source):
            require_order(source,
                          "if (spent) { return std::nullopt; } spent = true; const auto &stages = p_reflection.shader_stages;",
                          "if (!expected.matches(p_live) || p_reflection.pipeline_type != Commons::PIPELINE_TYPE_RASTERIZATION || "
                          "p_reflection.has_multiview || p_reflection.fragment_output_mask != 3 || stages.size() != 2) "
                          "{ return std::nullopt; }",
                          "const uint32_t fragment = stages[0].shader_stage == Commons::SHADER_STAGE_FRAGMENT ? 0u : 1u;",
                          "if (stages[fragment].shader_stage != Commons::SHADER_STAGE_FRAGMENT || "
                          "stages[1 - fragment].shader_stage != Commons::SHADER_STAGE_VERTEX) { return std::nullopt; }",
                          "const SpvReflectShaderModule &module = stages[fragment].module();",
                          "if (module.entry_point_count != 1 || !module.entry_points || !module.entry_point_name || "
                          "std::string_view(module.entry_point_name) != \"main\" || module.entry_point_id != expected.entry_id || "
                          "module.shader_stage != SPV_REFLECT_SHADER_STAGE_FRAGMENT_BIT || "
                          "module.spirv_execution_model != SpvExecutionModelFragment) { return std::nullopt; }",
                          "const auto &entry = module.entry_points[0];",
                          "if (!entry.name || std::string_view(entry.name) != \"main\" || entry.id != expected.entry_id || "
                          "entry.shader_stage != module.shader_stage || entry.spirv_execution_model != module.spirv_execution_model || "
                          "entry.output_variable_count != 2 || !entry.output_variables) { return std::nullopt; }")

        self.check_control(body(self.source, "capture(const Reflection"), verify, ("spent = true;", ""),
                           ("!expected.matches(p_live)", "false"),
                           ("stages.size() != 2", "stages.size() < 2"),
                           ("module.entry_point_count != 1", "module.entry_point_count == 0"),
                           ("entry.id != expected.entry_id", "entry.id != module.entry_point_id"),
                           ("!entry.output_variables", "false"),
                           ("entry.spirv_execution_model != module.spirv_execution_model", "false"))

    def test_copy_orders_by_location_and_refuses_missing_or_duplicate_outputs(self):
        def verify(source):
            require_order(source,
                          "PendingShadowOutputs result{ expected, stages[fragment].shader_stage, {} };",
                          "for (uint32_t i = 0; i < 2; ++i) { const auto *v = entry.output_variables[i];",
                          "if (!v || !plain(*v) || v->spirv_id != expected.variable_ids[v->location] || "
                          "v->spirv_id == entry.id || result.outputs[v->location].variable_id) { return std::nullopt; }",
                          "const auto &n = v->numeric;",
                          "result.outputs[v->location] = { v->spirv_id, v->location, v->component, v->storage_class, "
                          "v->built_in, v->format, v->type_description->type_flags, n.scalar.width, n.scalar.signedness, "
                          "n.vector.component_count, v->location == 0 ? 4u : 1u }; } return result;")

        self.check_control(body(self.source, "capture(const Reflection"), verify,
                           ("!v || !plain(*v)", "!plain(*v)"),
                           ("expected.variable_ids[v->location]", "expected.variable_ids[i]"),
                           ("v->spirv_id == entry.id", "false"),
                           ("|| result.outputs[v->location].variable_id", ""),
                           ("result.outputs[v->location] =", "result.outputs[i] ="),
                           ("n.vector.component_count, v->location == 0 ? 4u : 1u",
                            "n.vector.component_count, n.vector.component_count"))


if __name__ == "__main__":
    unittest.main()
