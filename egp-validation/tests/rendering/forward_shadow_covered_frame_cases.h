#pragma once

#include "forward_shadow_coverage_cases.h"
#include "forward_shadow_covered_frame.h"

#include <array>
#include <cstddef>
#include <memory>
#include <utility>

namespace egp::shadow::covered_frame_cases {

inline bool addresses() {
	// Independent packed-plane offsets for each window's first logical row.
	const auto window = [](const sample_sites::ReceiverWindow &sites, std::size_t top, std::size_t bottom) {
		for (std::size_t i = 0; i < sites.size(); ++i) {
			const auto stride = (i / 40) * 384;
			if (covered_detail::plane_index(sites[i], PlaneOrigin::top_left) != top + stride + i % 40 ||
					covered_detail::plane_index(sites[i], PlaneOrigin::bottom_left) != bottom - stride + i % 40) {
				return false;
			}
		}
		return sites.size() == 960;
	};
	return window(sample_sites::shadow_window, 50896, 59728) &&
			window(sample_sites::lit_window, 78544, 32080) &&
			covered_detail::plane_index(sample_sites::caster_control, PlaneOrigin::top_left) == 50808 &&
			covered_detail::plane_index(sample_sites::caster_control, PlaneOrigin::bottom_left) == 59640;
}

inline bool records(bool caster_first) {
	const coverage_cases::Inputs in(caster_first);
	const auto coverage = in.check();
	if (!coverage) return false;

	const std::array depth{
		TransferRegion{ { 4, 5, 0 }, 0, 0, 221184 },
		TransferRegion{ { 4, 6, 0 }, 221184, 221184, 221184 }
	};
	const std::array label{ TransferRegion{ { 4, 7, 0 }, 0, 0, 442368 } };
	const std::array color{ TransferRegion{ { 4, 9, 0 }, 0, 0, 442368 } };
	const auto &final = in.extent.final_color;
	const Command end = coverage->draws[1].scope.depth.command;
	CoveredObservation frame{};
	frame.pass = in.pass;
	frame.draw_token = in.extent.draw_token;
	frame.receiver = coverage_cases::receiver;
	frame.caster = coverage_cases::caster;
	frame.rows = in.rows;
	frame.opaque = *coverage;
	frame.sampled_depth = in.extent.depth;
	frame.dispatch = { 4, 4, 0 };
	frame.output_buffer = frame.copied_buffer = 40;
	frame.label_source = in.extent.label;
	frame.tonemap_input = in.extent.scene_color;
	frame.tonemap_command = final.command;
	frame.direct_srgb = frame.sealed = frame.uninterrupted = true;
	frame.color_copy = { final, color[0].command, final.output, in.request.color_texture, 43 };
	frame.depth = { *coverage, 41, 41, 442368, PlaneFormat::depth_float32, PlaneOrigin::top_left, depth, true, true };
	frame.label = { *coverage, 42, 42, 442368, PlaneFormat::r32_uint, PlaneOrigin::bottom_left, label, true, true };
	frame.color = { *coverage, 43, 43, 442368, PlaneFormat::sdr_rgba8, PlaneOrigin::top_left, color, true, true };

	// Empty observation spans must never qualify. Exercise the deeper predicates
	// directly so an early size refusal cannot satisfy a metadata control.
	if (!covered_detail::matches(frame, *coverage) || check_covered_frame(frame)) return false;
	auto rows = in.rows;
	std::swap(rows[0], rows[1]);
	auto changed = frame;
	changed.rows = rows;
	if (!covered_detail::matches(changed, *coverage)) return false;
	changed.rows = changed.rows.first(1);
	if (covered_detail::matches(changed, *coverage)) return false;
	changed.rows = rows;
	std::swap(rows[0].owner, rows[1].owner);
	if (covered_detail::matches(changed, *coverage)) return false;

	// Only the metadata predicates below inspect these spans (address and
	// extent only). Never pass unwritten storage into the sample gather.
	constexpr std::size_t pixels = 110592;
	const auto z = std::make_unique_for_overwrite<float[]>(pixels);
	const auto ids = std::make_unique_for_overwrite<std::uint32_t[]>(pixels);
	const auto rgba = std::make_unique_for_overwrite<std::array<std::uint8_t, 4>[]>(pixels);
	auto packed = [&](auto d, const auto &storage, const auto &observed, bool flipped) {
		d.payload = { storage.get(), pixels };
		d.layout = { in.pass, in.extent.draw_token, d.download, d.format, observed, d.payload,
			384, 288, flipped ? 440832u : 0u, flipped ? -1536 : 1536 };
		return d;
	};
	const auto observed_depth = depth;
	const auto observed_label = label;
	const auto observed_color = color;
	const auto depth_copy = packed(frame.depth, z, observed_depth, false);
	const auto label_copy = packed(frame.label, ids, observed_label, true);
	const auto color_copy = packed(frame.color, rgba, observed_color, false);
	const auto accepts = [&](const auto &input, PlaneFormat format, Command producer) {
		CoveredReceipt out{};
		if (!covered_detail::transfer(frame, input, format, producer, out) ||
				out.count != input.regions.size() || out.origin != input.origin || out.download != input.download) return false;
		for (std::size_t i = 0; i < out.count; ++i) {
			const auto &a = out.regions[i];
			const auto &b = input.regions[i];
			if (a.command != b.command || a.source_offset != b.source_offset ||
					a.payload_offset != b.payload_offset || a.size != b.size) return false;
		}
		return true;
	};
	if (!accepts(depth_copy, PlaneFormat::depth_float32, frame.dispatch) ||
			!accepts(label_copy, PlaneFormat::r32_uint, end) ||
			!accepts(color_copy, PlaneFormat::sdr_rgba8, final.command)) return false;

	// Check each missing delivery directly. The public join stops at depth.
	const auto missing = [&](const auto &input, PlaneFormat format, Command producer) {
		CoveredReceipt out{};
		return !covered_detail::transfer(frame, input, format, producer, out);
	};
	if (!missing(frame.depth, PlaneFormat::depth_float32, frame.dispatch) ||
			!missing(frame.label, PlaneFormat::r32_uint, end) ||
			!missing(frame.color, PlaneFormat::sdr_rgba8, final.command)) return false;

	auto inverted = color_copy;
	inverted.origin = PlaneOrigin::bottom_left;
	inverted.layout.row_zero_bytes = 440832;
	inverted.layout.row_step_bytes = -1536;
	if (!accepts(inverted, PlaneFormat::sdr_rgba8, final.command)) return false;

	// Each mutation starts from the complete single-command SDR record.
	// Keep the delivered command independent of both the request and ColorCopy.
	const auto rejects_sdr = [&](auto mutate) {
		auto input = color_copy;
		auto delivered = observed_color;
		input.layout.regions = delivered;
		mutate(input, delivered[0]);
		CoveredReceipt out{};
		return !covered_detail::transfer(frame, input, PlaneFormat::sdr_rgba8, final.command, out);
	};
	const auto foreign = std::make_unique_for_overwrite<std::array<std::uint8_t, 4>[]>(pixels);
	if (!rejects_sdr([](auto &d, auto &) { d.origin = PlaneOrigin::bottom_left; }) ||
			!rejects_sdr([&](auto &d, auto &) { d.payload = { foreign.get(), pixels }; }) ||
			!rejects_sdr([](auto &d, auto &) { --d.layout.download; }) ||
			!rejects_sdr([](auto &d, auto &) { ++d.layout.pass.viewport_pass; }) ||
			!rejects_sdr([](auto &d, auto &) { d.layout.format = PlaneFormat::r32_uint; }) ||
			!rejects_sdr([](auto &d, auto &) { --d.layout.width; }) ||
			!rejects_sdr([](auto &d, auto &) { --d.layout.height; }) ||
			!rejects_sdr([](auto &d, auto &) { d.layout.regions = {}; }) ||
			!rejects_sdr([](auto &, auto &r) { ++r.command.ordinal; }) ||
			!rejects_sdr([](auto &, auto &r) { r.source_offset += 4; }) ||
			!rejects_sdr([](auto &, auto &r) { r.payload_offset += 4; }) ||
			!rejects_sdr([](auto &, auto &r) { r.size -= 4; })) return false;

	auto wrong_copy = frame;
	++wrong_copy.color_copy.command.ordinal;
	CoveredReceipt ordinal_receipt{};
	if (covered_detail::transfer(wrong_copy, color_copy, PlaneFormat::sdr_rgba8, final.command, ordinal_receipt)) return false;

	// Both records agree on the full byte range and first copy command.
	// Only the second SDR command violates the single-region contract.
	const std::array halves{
		TransferRegion{ color[0].command, 0, 0, 221184 },
		TransferRegion{ { 4, 10, 0 }, 221184, 221184, 221184 }
	};
	const auto delivered_halves = halves;
	auto split_color = color_copy;
	split_color.regions = halves;
	split_color.layout.regions = delivered_halves;
	CoveredReceipt color_receipt{};
	if (covered_detail::transfer(frame, split_color, PlaneFormat::sdr_rgba8, final.command, color_receipt)) return false;

	const auto rejects = [&](const auto &input, Command producer) {
		CoveredReceipt out{};
		return !covered_detail::transfer(frame, input, PlaneFormat::depth_float32, producer, out);
	};
	const auto fails = [&](auto mutate) {
		auto copy = depth_copy;
		auto regions = depth;
		copy.regions = regions;
		mutate(copy, regions);
		copy.layout.regions = copy.regions;
		return rejects(copy, frame.dispatch);
	};
	auto stale = observed_depth;
	++stale[1].command.ordinal;
	auto different = depth_copy;
	different.layout.regions = stale;
	if (!rejects(different, frame.dispatch)) return false;
	const auto other = std::make_unique_for_overwrite<float[]>(pixels);
	auto early = color;
	early[0].command = { 4, 7, 0 };
	auto premature = color_copy;
	premature.regions = premature.layout.regions = early;
	auto split = label_copy;
	split.regions = depth;
	split.layout.regions = observed_depth;
	CoveredReceipt split_receipt{};
	if (covered_detail::transfer(frame, split, PlaneFormat::r32_uint, end, split_receipt)) return false;
	auto early_frame = frame;
	early_frame.color_copy.command = early[0].command;
	CoveredReceipt receipt{};
	return !covered_detail::transfer(early_frame, premature, PlaneFormat::sdr_rgba8, final.command, receipt) &&
			rejects(depth_copy, depth[0].command) &&
			fails([](auto &, auto &r) { std::swap(r[0].command, r[1].command); }) &&
			fails([](auto &, auto &r) { r[1].command = Command{ 4, 5, 1 }; }) &&
			fails([](auto &, auto &r) { r[1].source_offset += 4; }) &&
			fails([](auto &, auto &r) { r[1].payload_offset -= 4; }) &&
			fails([](auto &, auto &r) { r[1].size -= 4; }) &&
			fails([](auto &d, auto &) { d.regions = d.regions.first(1); }) &&
			fails([&](auto &d, auto &) { d.layout.storage = { other.get(), pixels }; }) &&
			fails([](auto &d, auto &) { d.layout.storage = {}; }) &&
			fails([](auto &d, auto &) { d.payload = d.payload.first(110591); }) &&
			fails([](auto &d, auto &) { d.layout.row_zero_bytes = 1536; }) &&
			fails([](auto &d, auto &) { d.layout.row_step_bytes = -1536; }) &&
			fails([](auto &d, auto &) { d.origin = PlaneOrigin::bottom_left; }) &&
			fails([](auto &d, auto &) { ++d.layout.draw_token; }) &&
			fails([](auto &d, auto &) { d.finalized = false; }) &&
			fails([](auto &d, auto &) { d.complete = false; }) &&
			fails([](auto &d, auto &) { d.delivered_download = 42; }) &&
			fails([](auto &d, auto &) { d.format = PlaneFormat::r32_uint; }) &&
			fails([](auto &d, auto &) { d.origin = PlaneOrigin::unknown; }) &&
			fails([](auto &d, auto &) { d.coverage.extent.draw_count = 1; }) &&
			fails([](auto &d, auto &) { ++d.coverage.draws[1].scope.depth.command.ordinal; }) &&
			fails([](auto &d, auto &) { std::swap(d.coverage.draws[0], d.coverage.draws[1]); }) &&
			fails([](auto &d, auto &) {
				// Internally coherent foreign scene backing, including both draws.
				d.coverage.extent.scene_color.backing = 99;
				for (auto &draw : d.coverage.draws) draw.scene_color.backing = 99;
			});
}

} // namespace egp::shadow::covered_frame_cases

inline bool run_forward_shadow_covered_frame_cases() {
	using namespace egp::shadow::covered_frame_cases;
	return addresses() && records(false) && records(true);
}
