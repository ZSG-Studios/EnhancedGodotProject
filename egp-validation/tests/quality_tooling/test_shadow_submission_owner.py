"""Portable source controls for guarded shadow submission ownership."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


HEADER = (Path(__file__).resolve().parents[3] /
          "egp-engine/servers/rendering/renderer_rd/forward_clustered/egp_shadow_submission_owner.h")
GUARD = "#if defined(TESTS_ENABLED) && defined(EGP_VALIDATE_FORWARD_SHADOW_LABELS)"


class ShadowSubmissionOwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(HEADER.read_text(encoding="utf-8"))

    def check_control(self, signature, verify, *changes):
        source = body(self.source, signature) if signature else self.source
        verify(source)
        for old, new in changes:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(new), 1))

    def test_guard_and_captured_owner_identity(self):
        def verify_header(source):
            self.assertTrue(source.startswith(compact("#pragma once" + GUARD + '#include "egp_shadow_pipeline_cache.h"')))
            self.assertEqual(re.findall(r"#(pragma|if|include|endif)", source),
                             ["pragma", "if", "include", "endif"])
            self.assertTrue(source.endswith("}#endif"))
            require_order(source, "const std::array<const ShadowPipelineCache *, 2> caches;",
                          "Identities held{};", "readiness(p_scope), caches{ &p_first, &p_second } {}")

        self.check_control(None, verify_header, (GUARD, "#if defined(TESTS_ENABLED)"),
                           ("caches{ &p_first, &p_second }", "caches{ &p_first, &p_first }"))

        def verify_consume(source):
            require_order(source,
                          "if (stage != Stage::FRESH || (p_held[0].owner == p_held[1].owner) != "
                          "(caches[0] == caches[1])) { cancel(); return nullptr; }",
                          "held = p_held;", "if (!matches_pair(p_facts, p_pair)) { cancel(); return nullptr; }",
                          "context = readiness.consume(p_facts, p_pair);",
                          "if (!context || !current()) { cancel(); return nullptr; }",
                          "stage = Stage::ADMITTED; return context;")

        self.check_control("const PassContext *consume(", verify_consume,
                           ("(p_held[0].owner == p_held[1].owner) != (caches[0] == caches[1])", "false"),
                           ("held = p_held;", "held[0] = p_held[0];"),
                           ("!context || !current()", "!context"))

    def test_recorder_list_and_draw_order_are_bound(self):
        def verify_list(source):
            self.assertEqual(source, compact(
                "return camera.matches(p_other.camera) && framebuffer == p_other.framebuffer && "
                "list == p_other.list && token == p_other.token && epoch == p_other.epoch;"))

        self.check_control("bool matches(const ShadowListIdentity", verify_list,
                           ("framebuffer == p_other.framebuffer", "true"), ("list == p_other.list", "true"),
                           ("token == p_other.token", "true"), ("epoch == p_other.epoch", "true"))

        def verify_open(source):
            require_order(source,
                          "if (stage != Stage::ADMITTED || !current() || !context->scope.camera.matches(p_list.camera) || "
                          "p_list.framebuffer != context->facts.label_framebuffer || !p_list.token || !p_list.epoch || "
                          "p_list.list != (int64_t(RD::ID_TYPE_DRAW_LIST) << RD::ID_BASE_SHIFT)) { return reject(); }",
                          "list = p_list; stage = Stage::RECORDING; return true;")

        self.check_control("bool open(", verify_open, ("!p_list.token || !p_list.epoch", "!p_list.epoch"),
                           ("!current() ||", ""), ("list = p_list;", ""))

        def verify_draw(source):
            require_order(source,
                          "if (stage != Stage::RECORDING || count >= 2 || !list.matches(p_draw.list) || !current() || "
                          "p_draw.ordinal < 0 || (count && (p_draw.ordinal <= ordinals[0] || p_draw.ordinal - ordinals[0] != 1)) || "
                          "!caches[count]->binding(held[count], p_draw.live, context->facts.surfaces[count], "
                          "p_draw.surface, p_draw.surface_index, p_draw.bound_pipeline)) { return reject(); }",
                          "ordinals[count++] = p_draw.ordinal; return true;")

        self.check_control("bool observe_draw(", verify_draw, ("count >= 2", "count > 2"),
                           ("!list.matches(p_draw.list)", "false"), ("p_draw.ordinal < 0", "false"),
                           ("p_draw.ordinal - ordinals[0] != 1", "p_draw.ordinal - ordinals[0] < 1"),
                           ("binding(held[count], p_draw.live", "binding(held[count], held[count]"),
                           ("ordinals[count++] = p_draw.ordinal;", "ordinals[0] = p_draw.ordinal;"))

    def test_allocation_and_confirmation_reject_foreign_coordinates(self):
        def verify_allocation(source):
            self.assertEqual(source, compact(
                "if (stage != Stage::RECORDING || count != 2 || !list.matches(p_list) || p_command < 0 || !current()) "
                "{ return reject(); } command = p_command; stage = Stage::ALLOCATED; return true;"))

        self.check_control("bool allocated(", verify_allocation, ("count != 2", "count > 2"),
                           ("!list.matches(p_list)", "false"), ("command = p_command;", "command = 0;"))

        def verify_confirm(source):
            require_order(source,
                          "if (stage != Stage::ALLOCATED || !list.matches(p_list) || !p_submission.sealed || "
                          "p_submission.epoch != list.epoch || p_submission.command != command || "
                          "p_submission.ordinals != ordinals || !current() || "
                          "!matches_pair(p_submission.facts, p_submission.bindings)) { return reject(); }",
                          "const bool confirmed = readiness.confirm(p_submission) && current();",
                          "cancel(); return confirmed;")

        self.check_control("bool confirm(", verify_confirm, ("!list.matches(p_list)", "false"),
                           ("!p_submission.sealed", "false"), ("p_submission.epoch != list.epoch", "false"),
                           ("p_submission.command != command", "false"), ("p_submission.ordinals != ordinals", "false"),
                           ("stage != Stage::ALLOCATED", "stage != Stage::RECORDING"), ("cancel(); return confirmed;", "return confirmed;"))

    def test_confirmation_rechecks_both_held_and_refreshed_generations(self):
        def verify_current(source):
            self.assertEqual(source, compact(
                "for (uint32_t i = 0; i < 2; ++i) { const auto receipt = caches[i]->lookup(held[i]); "
                "if (!receipt || receipt->pipeline != context->facts.surfaces[i].pipeline) { return false; } } return true;"))

        self.check_control("bool current()", verify_current, ("i < 2", "i < 1"),
                           ("caches[i]->lookup(held[i])", "caches[i]->lookup(held[0])"),
                           ("!receipt || receipt->pipeline != context->facts.surfaces[i].pipeline", "false"))

        def verify_pair(source):
            require_order(source, "if (p_pair.count != 2) { return false; }",
                          "for (uint32_t i = 0; i < 2; ++i) { const auto receipt = caches[i]->lookup(held[i]);",
                          "const auto &entry = p_pair.entries[i];",
                          "if (!receipt || receipt->pipeline != p_facts.surfaces[i].pipeline || "
                          "receipt->pipeline != entry.creation_pipeline || receipt->identity.shader != entry.creation_shader || "
                          "receipt->identity.variant != entry.shader_version || receipt->identity.input_mask != entry.input_mask) "
                          "{ return false; }",
                          "const auto &a = receipt->identity.key; const auto &b = entry.created;",
                          "a.shader_specialization.packed_2 != b.shader_specialization.packed_2) { return false; }")

        self.check_control("bool matches_pair(", verify_pair, ("caches[i]->lookup(held[i])", "caches[0]->lookup(held[0])"),
                           ("receipt->identity.shader != entry.creation_shader", "false"),
                           ("const auto &b = entry.created;", "const auto &b = entry.requested;"),
                           ("a.shader_specialization.packed_2 != b.shader_specialization.packed_2", "false"))

        def verify_live(source):
            require_order(source, "p_submission.ordinals != ordinals || !current() ||",
                          "!matches_pair(p_submission.facts, p_submission.bindings)) { return reject(); }",
                          "for (uint32_t i = 0; i < 2; ++i) { const auto &entry = p_submission.bindings.entries[i];",
                          "if (!caches[i]->binding(held[i], p_live[i], context->facts.surfaces[i], "
                          "p_submission.facts.surfaces[i], entry.surface_index, entry.pipeline)) { return reject(); } }",
                          "const bool confirmed = readiness.confirm(p_submission) && current();",
                          "cancel(); return confirmed;")

        self.check_control("bool confirm(", verify_live,
                           ("p_submission.ordinals != ordinals || !current()", "p_submission.ordinals != ordinals"),
                           ("binding(held[i], p_live[i]", "binding(held[i], held[i]"),
                           ("binding(held[i], p_live[i]", "binding(held[i], p_live[1 - i]"),
                           ("readiness.confirm(p_submission) && current()", "readiness.confirm(p_submission)"))


if __name__ == "__main__":
    unittest.main()
