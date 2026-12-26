"""Portable source checks for authored shadow coordinates and coverage rules."""

import unittest

from test_forward_shadow_writes import RENDERING, body, compact, require_order


def source(filename):
    return compact((RENDERING / filename).read_text(encoding="utf-8-sig"))


def check_sites(sites):
    require_order(
        sites,
        "width = 384;", "height = 288;", "window_width = 40;", "window_height = 24;",
        "enum class ExpectedRole { receiver, caster };",
        "using ReceiverWindow = std::array<Site, window_width * window_height>;",
        "shadow_window = detail::receiver_window(208, 132);",
        "lit_window = detail::receiver_window(208, 204);",
        "caster_control{120, 132, ExpectedRole::caster};",
        "std::array<Site, 3> diagnostic_sites{shadow_window.front(), lit_window.front(), caster_control,};",
        "static_assert(shadow_window.size() == 960 && lit_window.size() == 960);",
        "static_assert(detail::valid_receiver_window(shadow_window));",
        "static_assert(detail::valid_receiver_window(lit_window));",
        "static_assert(detail::in_bounds(caster_control) && caster_control.expected_role == ExpectedRole::caster);",
        "static_assert(caster_control.pixel_index() < shadow_window.front().pixel_index());",
        "static_assert(shadow_window.back().pixel_index() < lit_window.front().pixel_index());",
        "static_assert(shadow_window.front().pixel_index() == 50896 && shadow_window.back().pixel_index() == 59767);",
        "static_assert(lit_window.front().pixel_index() == 78544 && lit_window.back().pixel_index() == 87415);",
        "static_assert(caster_control.pixel_index() == 50808);",
    )
    require_order(body(sites, "std::size_t pixel_index() const"),
                  "return static_cast<std::size_t>(y) * width + x;")
    require_order(body(sites, "ReceiverWindow receiver_window("),
                  "row < window_height", "column < window_width",
                  "sites[row * window_width + column] = {left + column, top + row, ExpectedRole::receiver};")
    require_order(body(sites, "bool valid_receiver_window("),
                  "if (!in_bounds(site) || site.expected_role != ExpectedRole::receiver) { return false; }",
                  "i % window_width == 0 ? width - window_width + 1 : 1",
                  "if (site.pixel_index() != sites[i - 1].pixel_index() + step) { return false; }")


def check_label_gate(labels):
    require_order(labels, "left = 208, width = 40, height = 24;",
                  "shadow_top = 132, lit_top = 204;")
    require_order(body(labels, "bool probe("),
                  "if (samples.size() != width * height) { return false; }",
                  "i < samples.size()",
                  "if (sample.x != left + i % width || sample.y != top + i / width || "
                  "sample.token != receiver_token) { return false; }")
    require_order(body(labels, "bool accept("),
                  "if (readback.scope != active || !readback.download || !readback.complete) { return false; }",
                  "if (control.x >= active.depth.pass.request.width || "
                  "control.y >= active.depth.pass.request.height || control.token != caster_token) { return false; }",
                  "if (control.x >= left && control.x < left + width && "
                  "((control.y >= shadow_top && control.y < shadow_top + height) || "
                  "(control.y >= lit_top && control.y < lit_top + height))) { return false; }",
                  "return probe(readback.shadow, shadow_top) && probe(readback.lit, lit_top);")


def check_site_cases(cases):
    require_order(cases, "Window shadow{132, 50896, 59767, 203584, 239068};",
                  "Window lit{204, 78544, 87415, 314176, 349660};")
    require_order(body(cases, "bool matches_window("),
                  "sites.size() != 960", "sites[40 * row + column]",
                  "window.first_index + 384 * row + column",
                  "window.first_offset + 1536 * row + 4 * column")
    require_order(body(cases, "bool matches_caster("),
                  "return matches_site(site, 120, 132, ExpectedRole::caster, 50808, 203232);")
    require_order(body(cases, "bool complete("),
                  "return shadow_sites.size() + lit_sites.size() + 1 == 1921 && "
                  "matches_window(shadow_sites, shadow) && matches_window(lit_sites, lit) && matches_caster(caster)")
    require_order(body(cases, "bool diagnostic_is_only_a_subset("),
                  "sites.size() == 3", "matches_caster(sites[2])",
                  "&& !complete(sites.first(1), sites.subspan(1, 1), sites[2]);")
    require_order(body(cases, "bool run()"),
                  "complete(shadow_sites, lit_sites, caster) &&",
                  "diagnostic_is_only_a_subset(sample_sites::diagnostic_sites) &&",
                  "!complete(shadow_sites.first(959), lit_sites, caster) &&",
                  "!complete(shadow_sites, lit_sites.subspan(1), caster) &&",
                  "!complete(lit_sites, shadow_sites, caster) &&",
                  "!complete(shadow_sites, lit_sites, shadow_sites.front());")
    require_order(cases, "static_assert(run());", "bool run_forward_shadow_sample_sites_cases()",
                  "return egp::shadow::sample_sites_cases::run();")


class ForwardShadowSampleSitesTests(unittest.TestCase):
    def reject_mutations(self, filename, check, changes):
        actual = source(filename)
        check(actual)
        for old, new in changes:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertIn(needle, actual)
                with self.assertRaises(AssertionError):
                    check(actual.replace(needle, compact(new), 1))

    def test_authored_sites_and_row_order(self):
        self.reject_mutations("forward_shadow_sample_sites.h", check_sites, (
            ("receiver_window(208, 132)", "receiver_window(207, 132)"),
            ("receiver_window(208, 204)", "receiver_window(208, 205)"),
            ("{120, 132, ExpectedRole::caster}", "{120, 132, ExpectedRole::receiver}"),
            ("static_cast<std::size_t>(y) * width + x", "static_cast<std::size_t>(y) * window_width + x"),
            ("row * window_width + column", "row * width + column"),
            ("width - window_width + 1", "width - window_width"),
        ))

    def test_label_gate_requires_complete_receiver_windows_and_separate_caster(self):
        self.reject_mutations("forward_shadow_labels.h", check_label_gate, (
            ("top + i / width", "top + i / height"),
            ("sample.token != receiver_token", "sample.token != caster_token"),
            ("control.token != caster_token", "control.token != receiver_token"),
            ("|| !readback.complete", ""),
            ("samples.size() != width * height", "samples.size() > width * height"),
            ("&& probe(readback.lit, lit_top)", ""),
        ))

    def test_site_case_wrapper_rejects_incomplete_and_diagnostic_subsets(self):
        self.reject_mutations("forward_shadow_sample_sites_cases.h", check_site_cases, (
            ("== 1921", ">= 3"),
            ("!complete(sites.first(1), sites.subspan(1, 1), sites[2])",
             "complete(sites.first(1), sites.subspan(1, 1), sites[2])"),
            ("!complete(shadow_sites.first(959), lit_sites, caster) &&", ""),
            ("!complete(shadow_sites, lit_sites.subspan(1), caster) &&", ""),
            ("!complete(shadow_sites, lit_sites, shadow_sites.front())", "true"),
            ("return egp::shadow::sample_sites_cases::run();", "return true;"),
        ))


if __name__ == "__main__":
    unittest.main()
