#pragma once

#include "forward_shadow_frame.h"

#include <array>
#include <cstdint>
#include <iostream>

namespace egp::shadow::frame_cases {

constexpr std::uint64_t payload_bytes = TransferTracker::payload_bytes;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "shadow frame: " << description << '\n';
	}
	return condition;
}

// Trusted identity rows only. No pixels, device calls or real download results.
struct Inputs {
	Request request{ 1, 2, 3, 4, 5, 6, 7, 384, 288 };
	Pass pass{ request, 8, 0 };
	Surface depth{ 9, 10, Aspect::depth, 0, 0 };
	Surface color{ 11, 12, Aspect::color, 0, 0 };
	Writer geometry{ pass, { 3, 0, 0 }, 13, depth, Operation::depth_geometry };
	Dispatch sample{ geometry, { 3, 1, 0 }, depth, 14 };
	DepthCopy depth_copy{ sample, { 3, 2, 0 }, 14, 15 };
	Writer tonemap{ pass, { 4, 1, 0 }, 7, color, Operation::final_tonemap };
	ColorCopy color_copy{ tonemap, { 5, 0, 0 }, color, 6, 16 };
	Surface scene_color{ 17, 18, Aspect::color, 0, 0 };
	LabelScope labels{ geometry, 21, { 19, 20, Aspect::color, 0, 0 } };
	LabelOwner receiver{ 22, 23 };
	LabelOwner caster{ 24, 25 };
	std::array<LabelRow, 2> rows{ { { labels, receiver, 5 }, { labels, caster, 6 } } };
	LabelCopy label_copy{ labels, { 3, 3, 0 }, labels.attachment, 26, payload_bytes, 1 };

	FrameObservation observation() const {
		return { pass, labels.draw_token, labels, receiver, caster, rows, 1, 5, 2,
			scene_color, scene_color, tonemap.command, true, true, label_copy,
			{ labels, label_copy.download, false, {}, {}, {} } };
	}
};

inline bool record_writes(WriteRecord &writes, const Inputs &in) {
	return writes.arm(in.request) && writes.begin(in.pass) && writes.depth_write(in.geometry) &&
			writes.dispatch(in.sample) && writes.depth_copy(in.depth_copy) &&
			writes.color_write(in.tonemap) && writes.seal(in.pass) && writes.color_copy(in.color_copy) &&
			writes.complete_depth(in.depth_copy, payload_bytes) && writes.complete_color(in.color_copy, payload_bytes);
}

inline bool complete_transfer(TransferTracker &tracker, const TransferKey &key, Command command) {
	return tracker.begin(key) && tracker.region(key, { command, 0, 0, payload_bytes }) &&
			tracker.finalize(key, true) && tracker.complete(key, payload_bytes, true);
}

enum class Producer { all, no_writes, no_depth, no_color, foreign_color, foreign_depth, cancelled_depth };

inline bool rejects(const Inputs &in, const FrameObservation &observation, FrameFailure expected,
		const char *description, Producer producer = Producer::all) {
	WriteRecord writes;
	TransferTracker depth;
	TransferTracker color;
	FrameRecord frame;
	auto depth_key = in.depth_copy;
	if (producer == Producer::foreign_depth) {
		depth_key.download = in.label_copy.download + 1;
	}
	auto color_key = in.color_copy;
	if (producer == Producer::foreign_color) {
		++color_key.download;
	}
	if (!check((producer == Producer::no_writes || record_writes(writes, in)) &&
						(producer == Producer::no_depth || complete_transfer(depth, depth_key, depth_key.command)) &&
						(producer == Producer::no_color || complete_transfer(color, color_key, color_key.command)),
				"construct the intended producer prefix before testing the join")) {
		return false;
	}
	if (producer == Producer::cancelled_depth) {
		depth.cancel();
		if (!check(depth.failed(), "cancel an otherwise completed depth tracker before the frame consumes it")) {
			return false;
		}
	}
	return check(!frame.take(observation, writes, depth, color) && frame.failure() == expected &&
						!frame.take(in.observation(), writes, depth, color) && frame.failure() == expected,
			description);
}

inline bool identity_refusals(const Inputs &in) {
	auto stale = in.observation();
	--stale.pass.viewport_pass;
	auto ordinal = in.observation();
	++ordinal.labels.depth.command.ordinal;
	auto token = in.observation();
	++token.draw_token;

	auto shared_attachment = in.observation();
	shared_attachment.labels.attachment.attachment = in.color.attachment;
	auto shared_backing = in.observation();
	shared_backing.labels.attachment.backing = in.color.backing;
	auto absent_role = in.observation();
	absent_role.scene_color = {};
	auto wrong_input = in.observation();
	wrong_input.tonemap_input = in.color;
	return rejects(in, stale, FrameFailure::pass, "reject a stale observed pass") &&
			rejects(in, ordinal, FrameFailure::pass, "reject a different opaque command ordinal") &&
			rejects(in, token, FrameFailure::pass, "reject a foreign label draw token") &&
			rejects(in, shared_attachment, FrameFailure::alias, "reject a label and final color attachment collision") &&
			rejects(in, shared_backing, FrameFailure::alias, "reject a label and final color backing collision") &&
			rejects(in, absent_role, FrameFailure::tonemap, "reject absent opaque scene color identity") &&
			rejects(in, wrong_input, FrameFailure::tonemap, "reject an unrelated tonemap input");
}

inline bool role_and_completion_refusals(const Inputs &in) {
	const auto observation = in.observation();
	auto multiple_draws = observation;
	multiple_draws.draw_count = 2;
	auto short_coverage = observation;
	short_coverage.instance_count = 1;
	auto gaps = observation;
	gaps.uninterrupted = false;
	auto no_rows = observation;
	no_rows.rows = {};
	auto wrong_rows = in.rows;
	++wrong_rows[1].owner.object;
	auto wrong_owner = observation;
	wrong_owner.rows = wrong_rows;
	auto wrong_copy = observation;
	wrong_copy.copy.source = in.color;
	auto split_copy = observation;
	split_copy.copy.regions = 2;

	return rejects(in, observation, FrameFailure::writes, "reject missing write lineage", Producer::no_writes) &&
			rejects(in, observation, FrameFailure::transfer, "reject missing depth completion", Producer::no_depth) &&
			rejects(in, observation, FrameFailure::transfer, "reject missing color completion", Producer::no_color) &&
			rejects(in, observation, FrameFailure::transfer, "reject a foreign finalized color transfer", Producer::foreign_color) &&
			rejects(in, observation, FrameFailure::transfer, "reject a foreign finalized depth transfer", Producer::foreign_depth) &&
			rejects(in, observation, FrameFailure::transfer, "reject a pre-cancelled completed depth transfer", Producer::cancelled_depth) &&
			rejects(in, multiple_draws, FrameFailure::draws, "multiple draws are outside the supported path") &&
			rejects(in, short_coverage, FrameFailure::draws, "a draw must cover both authored instance slots") &&
			rejects(in, gaps, FrameFailure::coverage, "reject unproven continuity between observed operations") &&
			rejects(in, no_rows, FrameFailure::draws, "reject absent label role rows") &&
			rejects(in, wrong_owner, FrameFailure::labels, "reject rows naming the wrong label owner") &&
			rejects(in, wrong_copy, FrameFailure::copy, "reject unrelated label copy source") &&
			rejects(in, split_copy, FrameFailure::copy, "split label transfers are outside the supported path") &&
			rejects(in, observation, FrameFailure::readback, "coherent identity metadata cannot replace label readback");
}

} // namespace egp::shadow::frame_cases

inline bool run_forward_shadow_frame_cases() {
	using namespace egp::shadow::frame_cases;
	const Inputs input;
	const bool identity = identity_refusals(input);
	const bool roles = role_and_completion_refusals(input);
	return identity && roles;
}
