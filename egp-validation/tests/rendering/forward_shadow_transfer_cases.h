#pragma once

#include "forward_shadow_transfer.h"

#include <iostream>
#include <limits>

namespace egp::shadow::transfer_cases {

// Trusted metadata only. No image data or staging allocations.
constexpr std::uint64_t bytes = 442368;
static_assert(TransferTracker::payload_bytes == bytes && TransferTracker::max_regions == 64);

struct Inputs {
	Request request{ 1, 2, 3, 4, 5, 6, 7, 384, 288 };
	Pass pass{ request, 8, 0 };
	Surface depth{ 9, 10, Aspect::depth, 0, 0 };
	Surface color{ 11, 12, Aspect::color, 0, 0 };
	Writer geometry{ pass, { 3, 0, 0 }, 13, depth, Operation::depth_geometry };
	Dispatch sample{ geometry, { 3, 1, 0 }, depth, 14 };
	DepthCopy dc{ sample, { 3, 2, 0 }, 14, 15 };
	Writer tonemap{ pass, { 4, 1, 0 }, 7, color, Operation::final_tonemap };
	ColorCopy cc{ tonemap, { 5, 0, 0 }, color, 6, 16 };
	TransferKey depth_key{ dc }, color_key{ cc };
	TransferRegion whole{ dc.command, 0, 0, bytes };
	TransferRegion first{ dc.command, 0, 0, 131072 };
	TransferRegion last{ { 4, 0, 0 }, 131072, 131072, 311296 };
};

inline bool same(const TransferRegion &a, const TransferRegion &b) {
	return a.command == b.command && a.source_offset == b.source_offset &&
			a.payload_offset == b.payload_offset && a.size == b.size;
}

inline bool interleaved(const Inputs &in) {
	TransferTracker depth, color;
	const auto &d = in.depth_key;
	const auto &c = in.color_key;
	const TransferRegion single{ in.cc.command, 0, 0, bytes };
	// Keep the finalized depth callback pending while color completes synchronously.
	if (!depth.begin(d) || !depth.region(d, in.first) || !depth.region(d, in.last) || !depth.finalize(d, true) ||
			!color.begin(c) || !color.region(c, single) || !color.finalize(c, true) || !color.complete(c, bytes, true)) {
		return false;
	}
	const auto one = color.take();
	if (!one || color.failed() || one->key != c || one->count != 1 || !same(one->regions[0], single) ||
			!depth.complete(d, bytes, true)) {
		return false;
	}
	const auto split = depth.take();
	return split && !depth.failed() && split->key == d && split->count == 2 &&
			same(split->regions[0], in.first) && same(split->regions[1], in.last) &&
			!depth.take() && depth.failed() && !color.take() && color.failed();
}

inline TransferRegion part(std::int32_t i, std::uint64_t size) {
	const auto offset = static_cast<std::uint64_t>(i) * size;
	return { { 3, 2 + i, 0 }, offset, offset, size };
}

inline bool fill_slots(TransferTracker &tracker, const TransferKey &key, std::uint64_t size) {
	for (std::int32_t i = 0; i < 64; ++i) {
		if (!tracker.region(key, part(i, size))) {
			return false;
		}
	}
	return true;
}

inline bool at_capacity(const TransferKey &key) {
	TransferTracker tracker;
	if (!tracker.begin(key) || !fill_slots(tracker, key, 6912) || !tracker.finalize(key, true) ||
			!tracker.complete(key, bytes, true)) {
		return false;
	}
	const auto result = tracker.take();
	if (!result || tracker.failed() || result->key != key || result->count != 64) {
		return false;
	}
	for (std::int32_t i = 0; i < 64; ++i) {
		if (!same(result->regions[static_cast<std::size_t>(i)], part(i, 6912))) {
			return false;
		}
	}
	return true;
}

enum class Prefix { idle, begun, partial, slots_full, recorded, finalized, delivered };

inline bool prepare(TransferTracker &tracker, const Inputs &in, Prefix prefix) {
	const auto &key = in.depth_key;
	if (prefix == Prefix::idle) return true;
	if (!tracker.begin(key)) return false;
	if (prefix == Prefix::begun) return true;
	if (prefix == Prefix::partial) return tracker.region(key, in.first);
	if (prefix == Prefix::slots_full) return fill_slots(tracker, key, 4);
	if (!tracker.region(key, in.whole)) return false;
	if (prefix == Prefix::recorded) return true;
	if (!tracker.finalize(key, true)) return false;
	return prefix == Prefix::finalized || tracker.complete(key, bytes, true);
}

inline bool run() {
	const Inputs in;
	const auto &key = in.depth_key;
	if (!interleaved(in) || !at_capacity(key)) {
		std::cerr << "shadow transfer: valid receipt or one-shot delivery failed\n";
		return false;
	}

	// Require rejection at the challenged event, before any follow-up take.
	const auto rejects = [&](Prefix prefix, const char *name, auto event) {
		TransferTracker tracker;
		if (!prepare(tracker, in, prefix) || tracker.failed() || event(tracker) || !tracker.failed() ||
				tracker.take() || tracker.begin(key) || !tracker.failed()) {
			std::cerr << "shadow transfer: rejection contract failed for " << name << '\n';
			return false;
		}
		return true;
	};

	auto layer = in.cc;
	layer.source.layer = layer.writer.output.layer = 1;
	auto stale = in.dc;
	++stale.dispatch.writer.pass.request.serial;
	auto download = in.dc;
	++download.download;
	auto attachment = in.dc;
	++attachment.dispatch.writer.output.attachment;
	attachment.dispatch.sampled = attachment.dispatch.writer.output;
	if (!rejects(Prefix::idle, "bad color layer", [&](auto &t) { return t.begin(layer); }) ||
			!rejects(Prefix::begun, "duplicate begin", [&](auto &t) { return t.begin(key); }) ||
			!rejects(Prefix::begun, "changed attachment", [&](auto &t) { return t.region(attachment, in.first); }) ||
			!rejects(Prefix::recorded, "changed download", [&](auto &t) { return t.finalize(download, true); }) ||
			!rejects(Prefix::finalized, "aliased request", [&](auto &t) { return t.complete(stale, bytes, true); }) ||
			!rejects(Prefix::finalized, "wrong copy kind", [&](auto &t) { return t.complete(in.color_key, bytes, true); })) {
		return false;
	}

	const auto bad_region = [&](Prefix prefix, const char *name, TransferRegion region) {
		return rejects(prefix, name, [&](auto &t) { return t.region(key, region); });
	};
	constexpr auto started = Prefix::begun;
	constexpr auto split = Prefix::partial;
	if (!bad_region(started, "wrong first command", { { 3, 3, 0 }, 0, 0, bytes }) ||
			!bad_region(started, "empty region", { in.dc.command, 0, 0, 0 }) ||
			!bad_region(started, "unaligned size", { in.dc.command, 0, 0, 3 }) ||
			!bad_region(split, "duplicate region", in.first) ||
			!bad_region(split, "ordinal only", { { 3, 2, 1 }, 131072, 131072, 311296 }) ||
			!bad_region(split, "older epoch", { { 2, 9, 0 }, 131072, 131072, 311296 }) ||
			!bad_region(split, "earlier command", { { 3, 1, 0 }, 131072, 131072, 311296 }) ||
			!bad_region(split, "source overlap", { in.last.command, 131068, 131072, 311296 }) ||
			!bad_region(split, "payload gap", { in.last.command, 131072, 131076, 311292 }) ||
			!bad_region(split, "overlap", { in.last.command, 131068, 131068, 311296 }) ||
			!bad_region(split, "gap", { in.last.command, 131076, 131076, 311292 }) ||
			!bad_region(split, "overrun", { in.last.command, 131072, 131072, 311300 }) ||
			!bad_region(split, "length overflow", { in.last.command, 131072, 131072,
					std::numeric_limits<std::uint64_t>::max() - 3 }) ||
			!bad_region(Prefix::slots_full, "region 65", { { 3, 66, 0 }, 256, 256, bytes - 256 })) {
		return false;
	}

	return rejects(split, "partial finalization", [&](auto &t) { return t.finalize(key, true); }) &&
			rejects(Prefix::recorded, "failed recording", [&](auto &t) { return t.finalize(key, false); }) &&
			rejects(Prefix::recorded, "missing finalization", [&](auto &t) { return t.complete(key, bytes, true); }) &&
			rejects(Prefix::finalized, "duplicate finalization", [&](auto &t) { return t.finalize(key, true); }) &&
			rejects(Prefix::finalized, "short delivery", [&](auto &t) { return t.complete(key, bytes - 4, true); }) &&
			rejects(Prefix::finalized, "failed delivery", [&](auto &t) { return t.complete(key, bytes, false); }) &&
			rejects(Prefix::finalized, "premature take", [](auto &t) { return t.take().has_value(); }) &&
			rejects(Prefix::delivered, "duplicate delivery", [&](auto &t) { return t.complete(key, bytes, true); }) &&
			rejects(Prefix::finalized, "delivery after cancellation", [&](auto &t) {
				t.cancel();
				return !t.failed() || t.complete(key, bytes, true);
			}) &&
			rejects(Prefix::delivered, "cancel before take", [](auto &t) {
				t.cancel();
				return !t.failed() || t.take().has_value();
			});
}

} // namespace egp::shadow::transfer_cases

inline bool run_forward_shadow_transfer_cases() {
	return egp::shadow::transfer_cases::run();
}
