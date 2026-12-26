#pragma once

#include "forward_shadow_coverage.h"
#include "forward_shadow_sample_sites.h"
#include "forward_shadow_transfer.h"

#include <cmath>
#include <initializer_list>

namespace egp::shadow {

enum class PlaneOrigin { unknown, top_left, bottom_left };
enum class PlaneFormat { unknown, r32_uint, depth_float32, sdr_rgba8 };

// Trusted, padding-free observations. Each transfer carries the original
// two-draw association independently of the later delivery identity.
// Observed separately when the completed copy is packed. Keep storage and
// regions alive and immutable through the join. Row zero is logical top.
template <class T>
struct DeliveredLayout {
	Pass pass{};
	std::uint64_t draw_token{}, download{};
	PlaneFormat format{};
	std::span<const TransferRegion> regions{};
	std::span<const T> storage{};
	std::uint32_t width{}, height{}, row_zero_bytes{};
	std::int32_t row_step_bytes{};
};

template <class T>
struct CoveredDownload {
	OpaqueCoverage coverage{};
	std::uint64_t download{}, delivered_download{}, bytes{};
	PlaneFormat format{};
	PlaneOrigin origin{};
	std::span<const TransferRegion> regions{};
	bool finalized{}, complete{};
	std::span<const T> payload{};
	DeliveredLayout<T> layout{};
};

struct CoveredObservation {
	Pass pass{};
	std::uint64_t draw_token{};
	LabelOwner receiver{}, caster{};
	std::span<const LabelRow> rows{};
	OpaqueCoverage opaque{};
	Surface sampled_depth{};
	Command dispatch{};
	std::uint64_t output_buffer{}, copied_buffer{};
	Surface label_source{}, tonemap_input{};
	Command tonemap_command{};
	bool direct_srgb{}, sealed{}, uninterrupted{}, cancelled{};
	ColorCopy color_copy{};
	CoveredDownload<float> depth{};
	CoveredDownload<std::uint32_t> label{};
	CoveredDownload<std::array<std::uint8_t, 4>> color{};
};

struct CoveredReceipt {
	std::uint64_t download{};
	PlaneOrigin origin{};
	std::array<TransferRegion, TransferTracker::max_regions> regions{};
	std::size_t count{};
};

struct CoveredReceiver {
	LabelSample label{};
	float depth{};
	std::array<std::uint8_t, 4> rgba{};
};

// The same verified coverage applies to every receipt. Receiver order is
// shadow then lit, each row-major. RGB remains encoded for the metric.
struct CoveredFrame {
	OpaqueCoverage opaque{};
	Command dispatch{};
	std::uint64_t output_buffer{};
	Surface tonemap_input{};
	ColorCopy color_copy{};
	CoveredReceipt depth{}, label{}, color{};
	std::array<CoveredReceiver, sample_sites::shadow_window.size() + sample_sites::lit_window.size()> receivers{};
	LabelSample caster{};
};

namespace covered_detail {

inline bool before(const Command &a, const Command &b) {
	return a.epoch < b.epoch || (a.epoch == b.epoch && a.index < b.index);
}

inline bool valid(const Command &command) {
	return command.epoch && command.index >= 0 && command.ordinal >= 0;
}

// Rechecking both rows forces the same two scoped writers, owners, slots,
// token and framebuffer. Scene color and final writer are outside LabelRow.
inline bool matches(const CoveredObservation &frame, const OpaqueCoverage &coverage) {
	const auto &extent = coverage.extent;
	return extent.pass == frame.pass && extent.draw_token == frame.draw_token &&
			extent.first == frame.opaque.extent.first &&
			extent.scene_color == frame.opaque.extent.scene_color &&
			extent.final_color == frame.opaque.extent.final_color &&
			check_opaque_coverage(extent, frame.receiver, frame.caster, coverage.draws, frame.rows).has_value();
}

// Resolve the physical direction from the completed layout, independently
// for each plane. A claimed origin alone cannot select a different row.
template <class T>
inline PlaneOrigin delivered_origin(const CoveredObservation &frame, const CoveredDownload<T> &input) {
	static_assert(sizeof(T) == 4);
	constexpr std::size_t pixels = sample_sites::width * sample_sites::height;
	constexpr std::int32_t pitch = sample_sites::width * sizeof(T);
	const auto &layout = input.layout;
	if (layout.pass != frame.pass || layout.draw_token != frame.draw_token ||
			layout.download != input.delivered_download || layout.format != input.format ||
			layout.width != sample_sites::width || layout.height != sample_sites::height ||
			input.payload.size() != pixels || layout.storage.size() != pixels ||
			!input.payload.data() || layout.storage.data() != input.payload.data() ||
			layout.regions.size() != input.regions.size()) {
		return PlaneOrigin::unknown;
	}
	if (layout.row_zero_bytes == 0 && layout.row_step_bytes == pitch) {
		return PlaneOrigin::top_left;
	}
	if (layout.row_zero_bytes == (sample_sites::height - 1) * pitch && layout.row_step_bytes == -pitch) {
		return PlaneOrigin::bottom_left;
	}
	return PlaneOrigin::unknown;
}

// TransferKey's DepthCopy carries only one writer. Validate the ordered
// regions directly without replacing either observed ordinal.
template <class T>
inline bool transfer(const CoveredObservation &frame, const CoveredDownload<T> &input,
		PlaneFormat format, Command producer, CoveredReceipt &out) {
	const auto origin = delivered_origin(frame, input);
	if (out.count != 0 || !input.finalized || !input.complete || !input.download || input.download != input.delivered_download ||
			input.format != format || input.bytes != TransferTracker::payload_bytes ||
			origin == PlaneOrigin::unknown || origin != input.origin ||
			input.regions.empty() || input.regions.size() > out.regions.size() ||
			(format != PlaneFormat::depth_float32 && input.regions.size() != 1) ||
			(format == PlaneFormat::sdr_rgba8 && input.regions.front().command != frame.color_copy.command) ||
			!matches(frame, input.coverage)) {
		return false;
	}
	std::uint64_t offset = 0;
	for (const auto &region : input.regions) {
		const auto &delivered = input.layout.regions[out.count];
		if (region.command != delivered.command || region.source_offset != delivered.source_offset ||
				region.payload_offset != delivered.payload_offset || region.size != delivered.size ||
				!valid(region.command) || !before(producer, region.command) ||
				region.source_offset != offset || region.payload_offset != offset ||
				!region.size || region.size % 4 || region.size > input.bytes - offset) {
			return false;
		}
		out.regions[out.count++] = region;
		offset += region.size;
		producer = region.command;
	}
	out.download = input.download;
	out.origin = origin;
	return offset == input.bytes;
}

inline std::size_t plane_index(const sample_sites::Site &site, PlaneOrigin origin) {
	const auto y = origin == PlaneOrigin::top_left ? site.y : sample_sites::height - 1 - site.y;
	return static_cast<std::size_t>(y) * sample_sites::width + site.x;
}

} // namespace covered_detail

[[nodiscard]] inline std::optional<CoveredFrame> check_covered_frame(const CoveredObservation &frame) {
	using namespace covered_detail;
	constexpr std::size_t pixels = sample_sites::width * sample_sites::height;
	static_assert(pixels * 4 == TransferTracker::payload_bytes && sizeof(float) == 4);
	if (frame.cancelled || !frame.sealed || !frame.uninterrupted || !frame.direct_srgb ||
			!matches(frame, frame.opaque)) {
		return std::nullopt;
	}

	const auto &extent = frame.opaque.extent;
	const Command &end = frame.opaque.draws[1].scope.depth.command;
	const Writer &final = extent.final_color;
	const ColorCopy &copy = frame.color_copy;
	if (frame.sampled_depth != extent.depth || !valid(frame.dispatch) || !before(end, frame.dispatch) ||
			!frame.output_buffer || frame.copied_buffer != frame.output_buffer ||
			frame.label_source != extent.label || frame.label.regions.size() != 1 || frame.color.regions.size() != 1 ||
			frame.tonemap_input != extent.scene_color || frame.tonemap_command != final.command ||
			copy.writer != final || copy.source != final.output || copy.color_texture != frame.pass.request.color_texture ||
			copy.download != frame.color.download || frame.depth.download == frame.color.download ||
			frame.label.download == frame.depth.download || frame.label.download == frame.color.download) {
		return std::nullopt;
	}

	CoveredFrame out{};
	if (!transfer(frame, frame.depth, PlaneFormat::depth_float32, frame.dispatch, out.depth) ||
			!before(out.depth.regions[out.depth.count - 1].command, final.command) ||
			!transfer(frame, frame.label, PlaneFormat::r32_uint, end, out.label) ||
			!transfer(frame, frame.color, PlaneFormat::sdr_rgba8, final.command, out.color) ||
			copy.command != out.color.regions[0].command) {
		return std::nullopt;
	}
	const Command &label_command = out.label.regions[0].command;
	const auto collides = [&](const Command &other) {
		return other.epoch == label_command.epoch && other.index == label_command.index;
	};
	if (collides(frame.dispatch) || collides(final.command)) {
		return std::nullopt;
	}
	for (const auto *receipt : { &out.depth, &out.color }) {
		for (std::size_t i = 0; i < receipt->count; ++i) {
			if (collides(receipt->regions[i].command)) {
				return std::nullopt;
			}
		}
	}

	out.opaque = frame.opaque;
	out.dispatch = frame.dispatch;
	out.output_buffer = frame.output_buffer;
	out.tonemap_input = frame.tonemap_input;
	out.color_copy = copy;
	// Coverage proved distinct owners and ruled out UINT32_MAX slots.
	const auto &draws = out.opaque.draws;
	const std::size_t receiver = draws[0].owner == frame.receiver ? 0 : 1;
	const auto receiver_token = draws[receiver].first_instance + 1;
	const auto caster_token = draws[1 - receiver].first_instance + 1;
	const auto &control = sample_sites::caster_control;
	out.caster = { control.x, control.y, frame.label.payload[plane_index(control, out.label.origin)] };
	if (out.caster.token != caster_token) {
		return std::nullopt;
	}
	std::size_t row = 0;
	for (const auto *window : { &sample_sites::shadow_window, &sample_sites::lit_window }) {
		for (const auto &site : *window) {
			const auto token = frame.label.payload[plane_index(site, out.label.origin)];
			const float depth = frame.depth.payload[plane_index(site, out.depth.origin)];
			if (token != receiver_token || !std::isfinite(depth) || depth < 0 || depth > 1) {
				return std::nullopt;
			}
			out.receivers[row++] = { { site.x, site.y, token }, depth, frame.color.payload[plane_index(site, out.color.origin)] };
		}
	}
	return out;
}

} // namespace egp::shadow
