"""Source-only mutation controls for the isolated Forward+ pipeline cache."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = (Path(__file__).resolve().parents[3] /
          "egp-engine/servers/rendering/renderer_rd/forward_clustered/egp_shadow_pipeline_cache.h")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"
IDENTITY = ("owner", "generation", "version", "shader", "variant", "input_mask")
KEY = ("vertex_format_id", "framebuffer_format_id", "cull_mode", "primitive_type",
       "version", "color_pass_flags", "wireframe", "ubershader")
WORDS = ("packed_0", "packed_1", "packed_2")


class ShadowPipelineCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(HEADER.read_text(encoding="utf-8"))

    def check_control(self, verify, *changes):
        verify(self.source)
        for old, new in changes:
            needle = compact(old)
            replacement = compact(new)
            with self.subTest(mutation=old):
                self.assertEqual(self.source.count(needle), 1)
                self.assertNotEqual(needle, replacement)
                with self.assertRaises(AssertionError):
                    verify(self.source.replace(needle, replacement, 1))

    def test_cache_is_private_metadata(self):
        def verify(source):
            self.assertTrue(source.startswith(compact("#pragma once" + GUARD + '#include "egp_shadow_readiness.h"')))
            self.assertTrue(source.endswith("}#endif"))
            self.assertEqual(re.findall(r"#(pragma|if|include|endif)", source), ["pragma", "if", "include", "endif"])
            require_order(source, "class ShadowPipelineCache {", "std::array<Entry, 2> entries{};",
                          "ShadowPipelineCache(const ShadowPipelineCache &) = delete;",
                          "ShadowPipelineCache &operator=(const ShadowPipelineCache &) = delete;", "#endif")
            for forbidden in ("hash()", "pipeline_hash_map", "RD::get_singleton", "free_rid(", "wait_for_"):
                self.assertNotIn(forbidden, source)

        self.check_control(verify, (GUARD, "#if defined(TESTS_ENABLED)"),
                           ("&& defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)",
                            "|| defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"),
                           ("std::array<Entry, 2>", "std::array<Entry, 3>"))

    def test_complete_typed_identity_rejects_each_omission(self):
        terms = [f"p_a.{field} == p_b.{field}" for field in IDENTITY]
        terms.extend(f"a.{field} == b.{field}" for field in KEY)
        terms.extend(f"a.shader_specialization.{field} == b.shader_specialization.{field}" for field in WORDS)

        def verify(source):
            compare = body(source, "static bool same(")
            self.assertEqual(compare, compact(
                "const auto &a = p_a.key; const auto &b = p_b.key; return " + " && ".join(terms) + ";"))

        self.check_control(verify, *((term, "true") for term in terms))

    def test_admission_checks_live_generation_and_queues_only_one_exact_ticket(self):
        def verify(source):
            require_order(source, "const Data &owner; const RID version; const uint64_t generation;",
                          "owner(p_owner), version(p_owner.version), generation(p_generation) {}")
            require_order(body(source, "bool eligible("),
                          "return !retired && generation && p_id.generation == generation && p_id.owner == &owner && "
                          "version.is_valid() && p_id.version == version && owner.version == version &&",
                          "p_id.shader.is_valid() && p_id.variant == Data::RECEIVER_LABEL_VERSION && p_id.input_mask &&",
                          "key.version == Shader::PIPELINE_VERSION_COLOR_PASS && "
                          "key.color_pass_flags == Shader::PIPELINE_COLOR_PASS_FLAG_RECEIVER_LABEL &&",
                          "Data::receiver_label_available();")
            require_order(body(source, "const Entry *find("),
                          "if (eligible(p_id)) { for (const Entry &entry : entries) {",
                          "if (entry.state != PipelineResult::MISSING && same(entry.request, p_id)) { return &entry; }",
                          "return nullptr;")
            self.assertEqual(body(source, "PipelineResult status("), compact(
                "const Entry *entry = find(p_id); return entry ? entry->state : PipelineResult::MISSING;"))
            require_order(body(source, "bool begin("),
                          "if (!eligible(p_request)) { return false; }",
                          "if (entry.state == PipelineResult::MISSING) { free_entry = &entry; } "
                          "else if (same(entry.request, p_request)) { return false; }",
                          "if (!free_entry) { return false; }",
                          "free_entry->request = p_request; free_entry->state = PipelineResult::PENDING; return true;")

        self.check_control(verify, ("generation(p_generation)", "generation(1)"),
                           ("p_id.generation == generation", "true"),
                           ("owner.version == version", "true"),
                           ("p_id.owner == &owner", "true"),
                           ("same(entry.request, p_id)", "true"),
                           ("same(entry.request, p_request)", "false"),
                           ("free_entry->state = PipelineResult::PENDING;", "free_entry->state = PipelineResult::MISSING;"))

    def test_completion_publishes_only_independent_exact_creation(self):
        def verify(source):
            require_order(body(source, "bool finish("),
                          "for (Entry &entry : entries) {",
                          "if (entry.state != PipelineResult::PENDING || !same(entry.request, p_ticket)) { continue; }",
                          "entry.state = PipelineResult::FAILED; const auto &depth = p_created.depth;",
                          "if (!eligible(p_ticket) || !same(entry.request, p_created.identity) || "
                          "p_created.result != PipelineResult::SPECIALIZED || !p_created.pipeline.is_valid() || "
                          "p_created.samples != RD::TEXTURE_SAMPLES_1 || p_created.output_mask != 3 || "
                          "!p_created.unblended_color_and_label || !depth.enable_depth_test || !depth.enable_depth_write || "
                          "depth.depth_compare_operator != RD::COMPARE_OP_GREATER_OR_EQUAL || depth.enable_stencil || "
                          "depth.enable_depth_range) { return false; }",
                          "if (other.state == PipelineResult::SPECIALIZED && other.creation.pipeline == p_created.pipeline) "
                          "{ return false; }",
                          "entry.creation = p_created; entry.state = PipelineResult::SPECIALIZED; return true; } return false;")
            self.assertEqual(body(source, "std::optional<PrivatePipelineCreation> lookup("), compact(
                "const Entry *entry = find(p_live); if (!entry || entry->state != PipelineResult::SPECIALIZED) "
                "{ return std::nullopt; } return entry->creation;"))

        self.check_control(verify, ("!same(entry.request, p_ticket)", "false"),
                           ("!same(entry.request, p_created.identity)", "!same(entry.request, p_ticket)"),
                           ("entry.state = PipelineResult::FAILED;", "entry.state = PipelineResult::PENDING;"),
                           ("p_created.output_mask != 3", "false"),
                           ("other.creation.pipeline == p_created.pipeline", "false"),
                           ("return entry->creation;", "return PrivatePipelineCreation{};"))

    def test_retired_pending_records_drain_without_becoming_ready(self):
        def verify(source):
            self.assertEqual(body(source, "void invalidate()"), "retired=true;")
            require_order(body(source, "bool eligible("), "return !retired && generation &&")
            self.assertEqual(body(source, "bool drained()"), compact(
                "for (const Entry &entry : entries) { if (entry.state == PipelineResult::PENDING) "
                "{ return false; } } return true;"))
            require_order(body(source, "bool finish("),
                          "if (entry.state != PipelineResult::PENDING || !same(entry.request, p_ticket)) { continue; }",
                          "entry.state = PipelineResult::FAILED;", "if (!eligible(p_ticket) ||",
                          "entry.state = PipelineResult::SPECIALIZED;")
            self.assertNotIn("find(", body(source, "bool finish("))

        self.check_control(verify, ("retired = true;", "retired = false;"),
                           ("!retired && generation", "generation"),
                           ("!eligible(p_ticket) ||", ""),
                           ("if (entry.state == PipelineResult::PENDING) {\n\t\t\t\treturn false;",
                            "if (entry.state == PipelineResult::SPECIALIZED) {\n\t\t\t\treturn false;"))

    def test_bind_rechecks_live_key_owner_and_actual_pipeline(self):
        def verify(source):
            require_order(body(source, "std::optional<PipelineObservation> binding("),
                          "const Entry *entry = find(p_live);",
                          "if (!entry || entry->state != PipelineResult::SPECIALIZED || !same(p_prepared, p_live) || "
                          "!p_expected.eligible() || !p_surface.eligible() || p_expected.slot != p_surface.slot || "
                          "p_surface_index != 0 || !p_expected.owner.matches(p_surface.owner) || "
                          "p_bound != p_expected.pipeline || p_bound != p_surface.pipeline || "
                          "p_bound != entry->creation.pipeline) { return std::nullopt; }",
                          "const auto &created = entry->creation;",
                          "return PipelineObservation{ p_surface.owner, p_surface.slot, p_surface_index, p_live.shader, p_bound, "
                          "p_live.input_mask, p_live.key.vertex_format_id, p_live.key, created.identity.key, "
                          "created.identity.shader, created.pipeline, created.depth, created.result, "
                          "created.identity.variant, created.output_mask, created.unblended_color_and_label };")

        self.check_control(verify, ("!same(p_prepared, p_live)", "false"),
                           ("p_expected.slot != p_surface.slot", "false"),
                           ("!p_expected.owner.matches(p_surface.owner)", "false"),
                           ("p_bound != entry->creation.pipeline", "false"),
                           ("p_live.key, created.identity.key", "p_live.key, p_live.key"))


if __name__ == "__main__":
    unittest.main()
