"""Source-only checks of covered shadow plane binding and refusal cases."""

import unittest

from test_forward_shadow_frame import reject_mutations
from test_forward_shadow_writes import RENDERING, body, compact, require_order


def header(suffix):
    return compact((RENDERING / f"forward_shadow_covered_frame{suffix}.h").read_text(encoding="utf-8-sig"))


def check_layout(source):
    origin = body(source, "PlaneOrigin delivered_origin(")
    require_order(
        origin,
        "constexpr std::size_t pixels = sample_sites::width * sample_sites::height;",
        "constexpr std::int32_t pitch = sample_sites::width * sizeof(T);",
        "if (layout.pass != frame.pass || layout.draw_token != frame.draw_token || "
        "layout.download != input.delivered_download || layout.format != input.format || "
        "layout.width != sample_sites::width || layout.height != sample_sites::height || "
        "input.payload.size() != pixels || layout.storage.size() != pixels || "
        "!input.payload.data() || layout.storage.data() != input.payload.data() || "
        "layout.regions.size() != input.regions.size()) { return PlaneOrigin::unknown; }",
        "if (layout.row_zero_bytes == 0 && layout.row_step_bytes == pitch) { return PlaneOrigin::top_left; }",
        "if (layout.row_zero_bytes == (sample_sites::height - 1) * pitch && "
        "layout.row_step_bytes == -pitch) { return PlaneOrigin::bottom_left; }",
        "return PlaneOrigin::unknown;",
    )
    require_order(
        body(source, "std::size_t plane_index("),
        "const auto y = origin == PlaneOrigin::top_left ? site.y : sample_sites::height - 1 - site.y;",
        "return static_cast<std::size_t>(y) * sample_sites::width + site.x;",
    )


def check_copy_and_gather(source):
    require_order(
        body(source, "bool matches("),
        "return extent.pass == frame.pass && extent.draw_token == frame.draw_token && "
        "extent.first == frame.opaque.extent.first && "
        "extent.scene_color == frame.opaque.extent.scene_color && "
        "extent.final_color == frame.opaque.extent.final_color && "
        "check_opaque_coverage(extent, frame.receiver, frame.caster, coverage.draws, frame.rows).has_value();",
    )
    require_order(
        body(source, "bool transfer("),
        "const auto origin = delivered_origin(frame, input);",
        "origin == PlaneOrigin::unknown || origin != input.origin ||",
        "input.regions.empty() || input.regions.size() > out.regions.size() || "
        "(format != PlaneFormat::depth_float32 && input.regions.size() != 1) || "
        "(format == PlaneFormat::sdr_rgba8 && input.regions.front().command != frame.color_copy.command) || "
        "!matches(frame, input.coverage)) { return false; }",
        "const auto &delivered = input.layout.regions[out.count];",
        "if (region.command != delivered.command || region.source_offset != delivered.source_offset || "
        "region.payload_offset != delivered.payload_offset || region.size != delivered.size ||",
        "out.origin = origin; return offset == input.bytes;",
    )
    require_order(
        body(source, "std::optional<CoveredFrame> check_covered_frame("),
        "frame.label.regions.size() != 1 || frame.color.regions.size() != 1 ||",
        "if (!transfer(frame, frame.depth, PlaneFormat::depth_float32, frame.dispatch, out.depth) || "
        "!before(out.depth.regions[out.depth.count - 1].command, final.command) || "
        "!transfer(frame, frame.label, PlaneFormat::r32_uint, end, out.label) || "
        "!transfer(frame, frame.color, PlaneFormat::sdr_rgba8, final.command, out.color) || "
        "copy.command != out.color.regions[0].command) { return std::nullopt; }",
        "frame.label.payload[plane_index(control, out.label.origin)]",
        "frame.label.payload[plane_index(site, out.label.origin)]",
        "frame.depth.payload[plane_index(site, out.depth.origin)]",
        "frame.color.payload[plane_index(site, out.color.origin)]",
    )


def check_refusal_cases(source):
    require_order(
        body(source, "bool records(bool caster_first)"),
        "const coverage_cases::Inputs in(caster_first);",
        "if (!covered_detail::matches(frame, *coverage) || check_covered_frame(frame)) return false;",
        "auto packed = [&](auto d, const auto &storage, const auto &observed, bool flipped) {",
        "d.payload = {storage.get(), pixels};",
        "d.layout = {in.pass, in.extent.draw_token, d.download, d.format, observed, d.payload, "
        "384, 288, flipped ? 440832u : 0u, flipped ? -1536 : 1536};",
        "auto inverted = color_copy; inverted.origin = PlaneOrigin::bottom_left; "
        "inverted.layout.row_zero_bytes = 440832; inverted.layout.row_step_bytes = -1536;",
        "if (!accepts(inverted, PlaneFormat::sdr_rgba8, final.command)) return false;",
        "const auto rejects_sdr = [&](auto mutate) { auto input = color_copy; auto delivered = observed_color;",
        "input.layout.regions = delivered; mutate(input, delivered[0]); CoveredReceipt out{};",
        "return !covered_detail::transfer(frame, input, PlaneFormat::sdr_rgba8, final.command, out);",
        "const auto foreign = std::make_unique_for_overwrite<std::array<std::uint8_t, 4>[]>(pixels);",
        "if (!rejects_sdr([](auto &d, auto &) { d.origin = PlaneOrigin::bottom_left; }) || "
        "!rejects_sdr([&](auto &d, auto &) { d.payload = {foreign.get(), pixels}; }) ||",
        "!rejects_sdr([](auto &, auto &r) { ++r.command.ordinal; }) ||",
        "auto wrong_copy = frame; ++wrong_copy.color_copy.command.ordinal;",
        "if (covered_detail::transfer(wrong_copy, color_copy, PlaneFormat::sdr_rgba8, "
        "final.command, ordinal_receipt)) return false;",
        "const std::array halves{TransferRegion{color[0].command, 0, 0, 221184}, "
        "TransferRegion{{4, 10, 0}, 221184, 221184, 221184}};",
        "const auto delivered_halves = halves; auto split_color = color_copy;",
        "split_color.regions = halves; split_color.layout.regions = delivered_halves;",
        "if (covered_detail::transfer(frame, split_color, PlaneFormat::sdr_rgba8, "
        "final.command, color_receipt)) return false;",
    )
    require_order(body(source, "bool run_forward_shadow_covered_frame_cases()"),
                  "return addresses() && records(false) && records(true);")


class ForwardShadowCoveredFrameTests(unittest.TestCase):
    def test_layout_binds_pointer_extent_and_orientation(self):
        reject_mutations(check_layout, header(""), (
            ("layout.storage.data() != input.payload.data()", "false"),
            ("layout.storage.size() != pixels", "layout.storage.size() > pixels"),
            ("layout.download != input.delivered_download", "false"),
            ("layout.row_step_bytes == -pitch", "layout.row_step_bytes == pitch"),
            ("sample_sites::height - 1 - site.y", "site.y"),
        ))

    def test_join_checks_copy_count_exact_command_and_each_plane_origin(self):
        reject_mutations(check_copy_and_gather, header(""), (
            ("coverage.draws, frame.rows", "frame.opaque.draws, frame.rows"),
            ("origin == PlaneOrigin::unknown || origin != input.origin", "origin == PlaneOrigin::unknown"),
            ("format != PlaneFormat::depth_float32 && input.regions.size() != 1", "false"),
            ("input.regions.front().command != frame.color_copy.command",
             "input.regions.front().command.index != frame.color_copy.command.index"),
            ("region.command != delivered.command", "region.command.index != delivered.command.index"),
            ("frame.label.regions.size() != 1 || frame.color.regions.size() != 1", "false"),
            ("copy.command != out.color.regions[0].command", "false"),
            ("frame.depth.payload[plane_index(site, out.depth.origin)]",
             "frame.depth.payload[plane_index(site, out.label.origin)]"),
        ))

    def test_case_wrapper_runs_isolated_refusals_in_both_draw_orders(self):
        reject_mutations(check_refusal_cases, header("_cases"), (
            ("inverted.layout.row_step_bytes = -1536;", "inverted.layout.row_step_bytes = 1536;"),
            ("d.payload = {foreign.get(), pixels};", "d.payload = {rgba.get(), pixels};"),
            ("++wrong_copy.color_copy.command.ordinal;", ""),
            ("split_color.layout.regions = delivered_halves;", ""),
            ("records(false) && records(true)", "records(false)"),
        ))


if __name__ == "__main__":
    unittest.main()
