"""Portable source controls for the trusted two-draw coverage assertions."""

import unittest

from test_forward_shadow_writes import RENDERING, body, compact, require_order


def reject_if(condition):
    return f"if ({condition}) {{ return std::nullopt; }}"


def check_coverage(source):
    source = compact(source)
    require_order(source, '#include "forward_shadow_labels.h"', "struct OpaqueCoverage {",
                  "OpaqueExtent extent{};", "std::array<OpaqueDraw, 2> draws{};")
    check = body(source, "std::optional<OpaqueCoverage> check_opaque_coverage(")
    require_order(
        check,
        reject_if("""!extent.sealed || !extent.whole_clear || !extent.opaque_depth || !extent.stored ||
            !extent.uninterrupted || !extent.draw_token || !extent.framebuffer || extent.draw_count != 2 ||
            extent.instance_count != 2 || draws.size() != 2 || rows.size() != 2"""),
        reject_if("""!receiver.geometry || !receiver.object || !caster.geometry || !caster.object ||
            receiver.geometry == caster.geometry || receiver.object == caster.object ||
            !((draws[0].owner == receiver && draws[1].owner == caster) ||
              (draws[0].owner == caster && draws[1].owner == receiver))"""),
        "const Request &request = extent.pass.request;", "WriteRecord check;",
        reject_if("!check.arm(request) || !check.begin(extent.pass)"),
        reject_if("""!first.epoch || first.index < 0 || first.ordinal < 0 ||
            first.ordinal == (std::numeric_limits<std::int32_t>::max)() ||
            extent.first_instance >= (std::numeric_limits<std::uint32_t>::max)() - 1 ||
            final.pass != extent.pass || final.framebuffer != request.final_framebuffer ||
            final.operation != Operation::final_tonemap || last.index < 0 || last.ordinal < 0 ||
            last.epoch < first.epoch || (last.epoch == first.epoch && last.index <= first.index)"""),
        "const std::array surfaces{ extent.depth, extent.label, extent.scene_color, final.output };",
        "for (std::size_t i = 0; i < surfaces.size(); ++i)",
        reject_if("""!surface.attachment || !surface.backing || surface.mip != 0 || surface.layer != 0 ||
            surface.aspect != (i == 0 ? Aspect::depth : Aspect::color)"""),
        "for (std::size_t j = 0; j < i; ++j)",
        reject_if("surface.attachment == surfaces[j].attachment || surface.backing == surfaces[j].backing"),
        reject_if("extent.label.attachment == request.color_texture || extent.label.backing == request.color_texture"),
        "for (std::size_t i = 0; i < draws.size(); ++i)",
        "const OpaqueDraw &draw = draws[i];",
        "const Writer &writer = draw.scope.depth;",
        "const Command expected{ first.epoch, first.index, first.ordinal + static_cast<std::int32_t>(i) };",
        reject_if("""writer.pass != extent.pass || writer.command != expected || writer.framebuffer != extent.framebuffer ||
            writer.operation != Operation::depth_geometry || writer.output != extent.depth ||
            draw.scope.draw_token != extent.draw_token || draw.scope.attachment != extent.label ||
            draw.scene_color != extent.scene_color || draw.instance_count != 1 ||
            draw.first_instance != extent.first_instance + i"""),
        "const LabelRow &row = rows[0].instance_index == draw.first_instance ? rows[0] : rows[1];",
        reject_if("row.instance_index != draw.first_instance || row.owner != draw.owner || row.scope != draw.scope"),
        "return OpaqueCoverage{ extent, { draws[0], draws[1] } };",
    )
    if check.count("return") != 10:
        raise AssertionError("Unexpected coverage return path")


def check_cases(text):
    source = compact(text)
    require_order(source, '#include "forward_shadow_coverage.h"')
    setup = body(source, "explicit Inputs(bool caster_first")
    require_order(setup, "const LabelOwner owner = (i == 0) == caster_first ? caster : receiver;",
                  "const auto slot = static_cast<std::uint32_t>(5 + i);",
                  "const Command command{ 4, 3, static_cast<std::int32_t>(11 + i) };",
                  "draws[i] = { { depth, 9, extent.label }, extent.scene_color, owner, slot, 1 };",
                  "rows[1 - i] = { draws[i].scope, owner, slot };")
    if body(source, "auto check() const") != compact("return check_opaque_coverage(extent, receiver, caster, draws, rows);"):
        raise AssertionError("Fixture bypasses the coverage predicate")
    entry = body(source, "inline bool run_forward_shadow_coverage_cases()")
    if entry != compact("""
        using namespace egp::shadow::coverage_cases;
        return preserves_order(false) && preserves_order(true) && rejects_aliases() &&
            rejects_invalid_identities() && rejects_extent_changes() && rejects_draw_changes() &&
            rejects_row_changes() && boundary_controls();
    """):
        raise AssertionError("Entry must require both owner orders and every rejection family")

    require_order(
        body(source, "bool preserves_order(bool caster_first)"),
        "const auto result = in.check();", "if (!result || result->extent.first != in.extent.first",
        "actual.scope != submitted.scope || actual.scene_color != submitted.scene_color ||",
        "actual.owner != submitted.owner || actual.first_instance != submitted.first_instance",
        "LabelTable::create(in.draws[0].scope, receiver, caster, in.rows) ||",
        "LabelTable::create(in.draws[1].scope, receiver, caster, in.rows)) return false;",
        "std::swap(in.rows[0], in.rows[1]);", "if (!in.check()) return false;",
        "std::swap(in.draws[0], in.draws[1]);", "return !in.check();",
    )
    require_order(
        body(source, "bool rejects_aliases()"),
        "for (auto field : { &Surface::attachment, &Surface::backing })",
        "for (std::size_t a = 0; a < 4; ++a)", "for (std::size_t b = a + 1; b < 4; ++b)",
        "surfaces[b]->*field = surfaces[a]->*field;", "draw.scope.depth.output = e.depth;",
        "draw.scope.attachment = e.label;", "draw.scene_color = e.scene_color;",
        "in.rows[1 - i].scope = draw.scope;", "if (in.check()) return false;",
    )
    require_order(body(source, "bool rejects_invalid_identities()"), "in.draws[1].owner = other;",
                  "in.rows[0].owner = other;", "if (check_opaque_coverage(in.extent, receiver, other, in.draws, in.rows)) return false;")
    require_order(body(source, "bool rejects_extent_changes()"),
                  "check_opaque_coverage(e, receiver, caster, one_draw, in.rows) ||",
                  "check_opaque_coverage(e, receiver, caster, in.draws, one_row) ||",
                  "check_opaque_coverage(e, receiver, caster, extra_draws, in.rows) ||",
                  "check_opaque_coverage(e, receiver, caster, in.draws, extra_rows)) return false;",
                  "missing.extent.*flag = false;", "if (missing.check()) return false;")
    require_order(body(source, "bool rejects_draw_changes()"), "change(draw);",
                  "in.rows[0] = { draw.scope, draw.owner, draw.first_instance };", "return !in.check();",
                  "--d.scope.depth.command.ordinal;", "++d.scope.depth.command.ordinal;",
                  "d.instance_count = 2;", "--d.first_instance;", "++d.first_instance;")
    require_order(body(source, "bool rejects_row_changes()"), "change(in.rows[0], in.rows[1]);", "return !in.check();",
                  "std::swap(a.owner, b.owner);", "std::swap(a.instance_index, b.instance_index);",
                  "std::swap(a.scope, b.scope);")
    require_order(body(source, "bool boundary_controls()"), "return in.check().has_value();",
                  "return accepts(0, 1, 0, 1) && accepts(max_ordinal - 1, max_ordinal, max_slot - 2, max_slot - 1)",
                  "!accepts(max_ordinal, (std::numeric_limits<std::int32_t>::min)(), 5, 6)",
                  "!accepts(-1, 0, 5, 6)", "!accepts(11, 12, max_slot - 1, max_slot)",
                  "!accepts(11, 12, max_slot, 0);")


class ForwardShadowCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.coverage = (RENDERING / "forward_shadow_coverage.h").read_text(encoding="utf-8-sig")
        cls.cases = (RENDERING / "forward_shadow_coverage_cases.h").read_text(encoding="utf-8-sig")

    def test_authored_predicate_and_case_wrapper_match_contract(self):
        check_coverage(self.coverage)
        check_cases(self.cases)

    def assert_mutations_rejected(self, check, source, mutations):
        check(source)
        for original, replacement in mutations:
            with self.subTest(replaced=original):
                self.assertEqual(source.count(original), 1)
                mutated = source.replace(original, replacement, 1)
                self.assertNotEqual(compact(mutated), compact(source))
                with self.assertRaises(AssertionError):
                    check(mutated)

    def test_predicate_controls_reject_weakened_guards(self):
        self.assert_mutations_rejected(check_coverage, self.coverage, (
            ("|| !extent.opaque_depth", ""),
            ("rows.size() != 2", "rows.size() < 1"),
            ("first.ordinal == (std::numeric_limits<std::int32_t>::max)()", "false"),
            ("|| surface.backing == surfaces[j].backing", ""),
            ("writer.command != expected", "writer.command.index != expected.index"),
            ("|| row.scope != draw.scope", ""),
            ("{ draws[0], draws[1] }", "{ draws[0], draws[0] }"),
        ))

    def test_wrapper_controls_reject_vacuous_or_incoherent_cases(self):
        self.assert_mutations_rejected(check_cases, self.cases, (
            ("preserves_order(false) && preserves_order(true)", "preserves_order(false) || preserves_order(true)"),
            ("&& rejects_row_changes()", "&& true"),
            ("return check_opaque_coverage(extent, receiver, caster, draws, rows);", "return std::nullopt;"),
            ("missing.extent.*flag = false;", "missing.extent.*flag = true;"),
            ("surfaces[b]->*field = surfaces[a]->*field;", "surfaces[b]->*field = surfaces[b]->*field;"),
            ("in.rows[0] = { draw.scope, draw.owner, draw.first_instance };", "in.rows[0] = in.rows[1];"),
            ("!accepts(11, 12, max_slot - 1, max_slot)", "!accepts(11, 12, max_slot - 2, max_slot)"),
        ))


if __name__ == "__main__":
    unittest.main()
