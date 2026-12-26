#pragma once

#include "forward_shadow_writes.h"

#include <iostream>

namespace egp::shadow::write_cases {

// Synthetic identities only. No texture contents or device operations.
struct Chain {
	Request request{ 1, 2, 3, 4, 5, 6, 7, 384, 288 };
	Pass pass{ request, 8, 0 };
	Surface depth{ 9, 10, Aspect::depth, 0, 0 };
	Surface color{ 11, 12, Aspect::color, 0, 0 };
	Writer geometry{ pass, { 1, 0, 0 }, 13, depth, Operation::depth_geometry };
	Dispatch sample{ geometry, { 1, 1, 0 }, depth, 14 };
	DepthCopy read_depth{ sample, { 1, 2, 0 }, 14, 15 };
	Writer tonemap{ pass, { 1, 3, 0 }, 7, color, Operation::final_tonemap };
	ColorCopy read_color{ tonemap, { 2, 0, 0 }, color, 6, 16 };
};

constexpr std::size_t payload_size = 384 * 288 * 4;
enum class After { arm, begin, geometry, dispatch, depth_copy, tonemap, seal, color_copy };

inline bool advance(WriteRecord &record, const Chain &c, After stop) {
	if (!record.arm(c.request)) return false;
	if (stop == After::arm) return true;
	if (!record.begin(c.pass)) return false;
	if (stop == After::begin) return true;
	if (!record.depth_write(c.geometry)) return false;
	if (stop == After::geometry) return true;
	if (!record.dispatch(c.sample)) return false;
	if (stop == After::dispatch) return true;
	if (!record.depth_copy(c.read_depth)) return false;
	if (stop == After::depth_copy) return true;
	if (!record.color_write(c.tonemap)) return false;
	if (stop == After::tonemap) return true;
	if (!record.seal(c.pass)) return false;
	return stop == After::seal || record.color_copy(c.read_color);
}

enum class DepthDelivery { queued, during_readback, after_color };

inline bool complete(const Chain &c, DepthDelivery delivery) {
	WriteRecord record;
	if (!advance(record, c, After::depth_copy) ||
			(delivery == DepthDelivery::queued && !record.complete_depth(c.read_depth, payload_size)) ||
			!record.color_write(c.tonemap) || !record.seal(c.pass) || !record.color_copy(c.read_color) ||
			(delivery == DepthDelivery::during_readback && !record.complete_depth(c.read_depth, payload_size)) ||
			!record.complete_color(c.read_color, payload_size) ||
			(delivery == DepthDelivery::after_color && !record.complete_depth(c.read_depth, payload_size))) {
		return false;
	}
	const auto result = record.take();
	return result && !record.failed() && result->depth == c.read_depth && result->color == c.read_color &&
			!record.take() && record.failed();
}

inline bool exercise() {
	const Chain c;
	if (!complete(c, DepthDelivery::queued) || !complete(c, DepthDelivery::during_readback) ||
			!complete(c, DepthDelivery::after_color)) {
		std::cerr << "shadow writes: valid chain, completion order or single-use take failed\n";
		return false;
	}

	// Verify the valid prefix separately. A premature rejection must never
	// satisfy a control, and inspection must not create a failure after an accepted event.
	const auto rejects = [&](After stop, const char *name, auto attempt) {
		WriteRecord record;
		if (!advance(record, c, stop) || record.failed() || attempt(record) || !record.failed() ||
				record.take() || record.arm(c.request) || !record.failed()) {
			std::cerr << "shadow writes: rejection contract failed for " << name << '\n';
			return false;
		}
		return true;
	};

	Pass foreign = c.pass;
	++foreign.request.target;
	Pass later = c.pass;
	++later.viewport_pass;
	Writer other_pass = c.geometry;
	other_pass.pass = later;
	Writer unknown = c.geometry;
	unknown.operation = Operation::unknown;
	if (!rejects(After::arm, "foreign target", [&](auto &r) { return r.begin(foreign); }) ||
			!rejects(After::begin, "foreign pass", [&](auto &r) { return r.depth_write(other_pass); }) ||
			!rejects(After::begin, "missing geometry", [&](auto &r) { return r.dispatch(c.sample); }) ||
			!rejects(After::begin, "unknown operation", [&](auto &r) { return r.depth_write(unknown); }) ||
			!rejects(After::geometry, "second depth write", [&](auto &r) { return r.depth_write(c.geometry); }) ||
			!rejects(After::geometry, "missing dispatch", [&](auto &r) { return r.depth_copy(c.read_depth); }) ||
			!rejects(After::dispatch, "duplicate dispatch", [&](auto &r) { return r.dispatch(c.sample); })) {
		return false;
	}

	Dispatch unrelated = c.sample;
	++unrelated.writer.command.ordinal;
	Dispatch same_command = c.sample;
	same_command.command = c.geometry.command;
	++same_command.command.ordinal;
	DepthCopy wrong_buffer = c.read_depth;
	++wrong_buffer.source_buffer;
	if (!rejects(After::geometry, "unrelated writer", [&](auto &r) { return r.dispatch(unrelated); }) ||
			!rejects(After::geometry, "same command", [&](auto &r) { return r.dispatch(same_command); }) ||
			!rejects(After::dispatch, "foreign buffer", [&](auto &r) { return r.depth_copy(wrong_buffer); })) {
		return false;
	}
	const auto rejects_surface = [&](auto member, const char *name) {
		Dispatch different = c.sample;
		++(different.sampled.*member);
		return rejects(After::geometry, name, [&](auto &r) { return r.dispatch(different); });
	};
	Dispatch wrong_aspect = c.sample;
	wrong_aspect.sampled.aspect = Aspect::color;
	Dispatch extra = c.sample;
	++extra.command.index;
	if (!rejects_surface(&Surface::attachment, "foreign attachment") ||
			!rejects_surface(&Surface::backing, "foreign backing") ||
			!rejects_surface(&Surface::layer, "foreign layer") ||
			!rejects_surface(&Surface::mip, "foreign mip") ||
			!rejects(After::geometry, "wrong aspect", [&](auto &r) { return r.dispatch(wrong_aspect); }) ||
			!rejects(After::dispatch, "second distinct dispatch", [&](auto &r) { return r.dispatch(extra); })) {
		return false;
	}

	Writer alias = c.tonemap;
	alias.output.backing = c.depth.backing;
	Writer reused_attachment = c.tonemap;
	reused_attachment.output.attachment = c.depth.attachment;
	Writer wrong_framebuffer = c.tonemap;
	wrong_framebuffer.framebuffer = c.geometry.framebuffer;
	ColorCopy wrong_texture = c.read_color;
	wrong_texture.color_texture = c.request.target;
	if (!rejects(After::depth_copy, "missing tonemap", [&](auto &r) { return r.seal(c.pass); }) ||
			!rejects(After::depth_copy, "backing alias", [&](auto &r) { return r.color_write(alias); }) ||
			!rejects(After::depth_copy, "attachment alias", [&](auto &r) { return r.color_write(reused_attachment); }) ||
			!rejects(After::depth_copy, "foreign framebuffer", [&](auto &r) { return r.color_write(wrong_framebuffer); }) ||
			!rejects(After::tonemap, "wrong seal pass", [&](auto &r) { return r.seal(later); }) ||
			!rejects(After::seal, "wrong texture", [&](auto &r) { return r.color_copy(wrong_texture); }) ||
			!rejects(After::seal, "late color write", [&](auto &r) { return r.color_write(c.tonemap); })) {
		return false;
	}

	ColorCopy stale = c.read_color;
	stale.command.epoch = c.tonemap.command.epoch;
	ColorCopy reused_download = c.read_color;
	reused_download.download = c.read_depth.download;
	if (!rejects(After::seal, "stale color command", [&](auto &r) { return r.color_copy(stale); }) ||
			!rejects(After::seal, "reused download", [&](auto &r) { return r.color_copy(reused_download); }) ||
			!rejects(After::color_copy, "duplicate completion", [&](auto &r) {
				return !r.complete_color(c.read_color, payload_size) || r.failed() ||
						r.complete_color(c.read_color, payload_size);
			})) {
		return false;
	}

	// An external overwrite must be reported by the observer. The next
	// otherwise valid operation cannot revive the invalidated attempt.
	return rejects(After::geometry, "depth overwritten", [&](auto &r) {
				r.invalidate();
				return !r.failed() || r.dispatch(c.sample);
			}) &&
			rejects(After::seal, "sealed color overwritten", [&](auto &r) {
				r.invalidate();
				return !r.failed() || r.color_copy(c.read_color);
			}) &&
			rejects(After::color_copy, "short depth delivery", [&](auto &r) {
				return r.complete_depth(c.read_depth, payload_size - 1);
			}) &&
			rejects(After::color_copy, "missing depth delivery", [&](auto &r) {
				return !r.complete_color(c.read_color, payload_size) || r.failed() || r.take().has_value();
			});
}

} // namespace egp::shadow::write_cases

inline bool run_forward_shadow_writes_cases() {
	return egp::shadow::write_cases::exercise();
}
