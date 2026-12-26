#pragma once

#include "forward_shadow_labels.h"
#include "forward_shadow_transfer.h"

namespace egp::shadow {

struct FrameBacking {
	Lineage writes{};
	LabelScope labels{};
};

// One full R32_UINT read. Split label copies have no typed tracker yet.
struct LabelCopy {
	LabelScope scope{};
	Command command{};
	Surface source{};
	std::uint64_t download{}, bytes{};
	std::uint32_t regions{};
};

// Borrowed only during take(). The trusted observer identifies canonical
// backings on one device, the actual two submitted slots and the scene color
// stored alongside depth and labels. Unknown observations stay empty.
struct FrameObservation {
	Pass pass{};
	std::uint64_t draw_token{};
	LabelScope labels{};
	LabelOwner receiver{}, caster{};
	std::span<const LabelRow> rows{};
	std::uint32_t draw_count{}, first_instance{}, instance_count{};
	Surface scene_color{}, tonemap_input{};
	Command tonemap_command{};
	bool stored{}, uninterrupted{};
	LabelCopy copy{};
	LabelReadback readback{};
};

enum class FrameFailure {
	none, cancelled, writes, transfer, pass, draws, alias, tonemap, coverage, labels, copy, readback, consumed
};

// Single serialized owner. This validates consistency of observations.
// It cannot establish resource provenance or observe device execution.
class FrameRecord {
	FrameFailure error = FrameFailure::none;
	bool taken = false;

	std::optional<FrameBacking> reject(FrameFailure reason) {
		error = reason;
		return std::nullopt;
	}

	static bool before(const Command &a, const Command &b) {
		return a.epoch < b.epoch || (a.epoch == b.epoch && a.index < b.index);
	}

	static bool same_command(const Command &a, const Command &b) {
		return a.epoch == b.epoch && a.index == b.index;
	}

	static bool distinct(const Surface &a, const Surface &b) {
		return a.attachment != b.attachment && a.backing != b.backing;
	}

	static bool uses_command(const TransferReceipt &receipt, const Command &command) {
		for (std::size_t i = 0; i < receipt.count; ++i) {
			const Command &part = receipt.regions[i].command;
			if (same_command(part, command)) {
				return true;
			}
		}
		return false;
	}

public:
	FrameRecord() = default;
	FrameRecord(const FrameRecord &) = delete;
	FrameRecord &operator=(const FrameRecord &) = delete;

	void cancel() {
		if (!taken && error == FrameFailure::none) {
			error = FrameFailure::cancelled;
		}
	}

	[[nodiscard]] FrameFailure failure() const { return error; }

	[[nodiscard]] std::optional<FrameBacking> take(const FrameObservation &frame,
			WriteRecord &record, TransferTracker &depth, TransferTracker &color) {
		if (error != FrameFailure::none) {
			return std::nullopt;
		}
		if (taken) {
			return reject(FrameFailure::consumed);
		}

		const auto writes = record.take();
		const auto d = depth.take();
		const auto c = color.take();
		if (!writes) {
			return reject(FrameFailure::writes);
		}
		const Dispatch &sample = writes->depth.dispatch;
		const Writer &opaque = sample.writer;
		const Writer &final = writes->color.writer;
		if (!d || !c || d->key != TransferKey{ writes->depth } || c->key != TransferKey{ writes->color } ||
				!d->count || !c->count || !before(d->regions[d->count - 1].command, final.command)) {
			return reject(FrameFailure::transfer);
		}
		if (frame.pass != opaque.pass || frame.pass != final.pass || frame.labels.depth != opaque ||
				!frame.draw_token || frame.draw_token != frame.labels.draw_token) {
			return reject(FrameFailure::pass);
		}
		if (frame.draw_count != 1 || frame.instance_count != 2 || frame.rows.size() != 2) {
			return reject(FrameFailure::draws);
		}
		for (const LabelRow &row : frame.rows) {
			if (row.instance_index < frame.first_instance ||
					row.instance_index - frame.first_instance >= frame.instance_count) {
				return reject(FrameFailure::draws);
			}
		}

		const Surface &label = frame.labels.attachment;
		const Surface &scene = frame.scene_color;
		if (!distinct(label, opaque.output) || !distinct(label, final.output) || !distinct(opaque.output, final.output) ||
				!distinct(scene, label) || !distinct(scene, opaque.output) || !distinct(scene, final.output)) {
			return reject(FrameFailure::alias);
		}
		if (!scene.attachment || !scene.backing || scene.aspect != Aspect::color || scene.mip != 0 || scene.layer != 0 ||
				frame.tonemap_input != scene || frame.tonemap_command != final.command) {
			return reject(FrameFailure::tonemap);
		}
		if (!frame.stored || !frame.uninterrupted) {
			return reject(FrameFailure::coverage);
		}
		const auto table = LabelTable::create(frame.labels, frame.receiver, frame.caster, frame.rows);
		if (!table) {
			return reject(FrameFailure::labels);
		}

		const LabelCopy &copy = frame.copy;
		const Command &cmd = copy.command;
		if (copy.scope != frame.labels || copy.source != label || copy.regions != 1 ||
				copy.bytes != TransferTracker::payload_bytes || !copy.download ||
				copy.download == writes->depth.download || copy.download == writes->color.download ||
				!cmd.epoch || cmd.index < 0 || cmd.ordinal < 0 || !before(opaque.command, cmd) ||
				same_command(cmd, sample.command) ||
				same_command(cmd, final.command) ||
				uses_command(*d, cmd) || uses_command(*c, cmd)) {
			return reject(FrameFailure::copy);
		}
		if (frame.readback.download != copy.download || !table->accept(frame.readback)) {
			return reject(FrameFailure::readback);
		}
		taken = true;
		return FrameBacking{ *writes, frame.labels };
	}
};

} // namespace egp::shadow
