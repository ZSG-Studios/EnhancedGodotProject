#pragma once

#include "forward_shadow_writes.h"

#include <cstddef>
#include <cstdint>
#include <limits>
#include <optional>
#include <span>

namespace egp::shadow {

// One measured viewport draw. The observer supplies a fresh draw token and
// the label attachment actually stored alongside this opaque depth writer.
struct LabelScope {
	Writer depth{};
	std::uint64_t draw_token{};
	Surface attachment{};
	bool operator==(const LabelScope &) const = default;
};

struct LabelOwner {
	std::uint64_t geometry{}, object{};
	bool operator==(const LabelOwner &) const = default;
};

struct LabelRow {
	LabelScope scope{};
	LabelOwner owner{};
	std::uint32_t instance_index = (std::numeric_limits<std::uint32_t>::max)();
};

enum class LabelRole { background, receiver, caster };

struct LabelSample {
	std::uint32_t x{}, y{}, token{};
};

// Both spans and the control belong to one completed, top-left R32_UINT
// readback. The observer owns the payload and its association with the draw.
struct LabelReadback {
	LabelScope scope{};
	std::uint64_t download{};
	bool complete{};
	LabelSample caster_control{};
	std::span<const LabelSample> shadow{}, lit{};
};

class LabelTable {
	LabelScope active;
	std::uint32_t receiver_token;
	std::uint32_t caster_token;

	LabelTable(const LabelScope &scope, std::uint32_t receiver, std::uint32_t caster) :
			active(scope), receiver_token(receiver), caster_token(caster) {}

	static bool valid(const LabelScope &scope) {
		const Writer &writer = scope.depth;
		const Request &request = writer.pass.request;
		const Command &command = writer.command;
		const Surface &depth = writer.output;
		const Surface &label = scope.attachment;
		return scope.draw_token && request.session && request.serial && request.viewport &&
				request.camera && request.target && request.color_texture && request.final_framebuffer &&
				request.width == 384 && request.height == 288 && writer.pass.viewport_pass &&
				writer.pass.view == 0 && command.epoch && command.index >= 0 && command.ordinal >= 0 &&
				writer.framebuffer && writer.operation == Operation::depth_geometry &&
				depth.attachment && depth.backing && depth.aspect == Aspect::depth &&
				depth.mip == 0 && depth.layer == 0 && label.attachment && label.backing &&
				label.aspect == Aspect::color && label.mip == 0 && label.layer == 0 &&
				label.attachment != depth.attachment && label.backing != depth.backing &&
				label.attachment != request.color_texture && label.backing != request.color_texture;
	}

	static constexpr std::uint32_t left = 208, width = 40, height = 24;
	static constexpr std::uint32_t shadow_top = 132, lit_top = 204;

	bool probe(std::span<const LabelSample> samples, std::uint32_t top) const {
		if (samples.size() != width * height) {
			return false;
		}
		for (std::size_t i = 0; i < samples.size(); ++i) {
			const LabelSample &sample = samples[i];
			if (sample.x != left + i % width || sample.y != top + i / width ||
					sample.token != receiver_token) {
				return false;
			}
		}
		return true;
	}

public:
	// This fixture has exactly one opaque surface per registered owner.
	// The independent scene identities must agree with both submitted pairs.
	[[nodiscard]] static std::optional<LabelTable> create(const LabelScope &scope,
			LabelOwner receiver, LabelOwner caster, std::span<const LabelRow> rows) {
		if (!valid(scope) || rows.size() != 2 || !receiver.geometry || !receiver.object ||
				!caster.geometry || !caster.object || receiver.geometry == caster.geometry ||
				receiver.object == caster.object || rows[0].instance_index == rows[1].instance_index) {
			return std::nullopt;
		}
		std::uint32_t receiver_id = 0, caster_id = 0;
		for (const LabelRow &row : rows) {
			if (row.scope != scope || row.instance_index == (std::numeric_limits<std::uint32_t>::max)()) {
				return std::nullopt;
			}
			// Zero is reserved for the attachment clear.
			if (row.owner == receiver) {
				receiver_id = row.instance_index + 1;
			} else if (row.owner == caster) {
				caster_id = row.instance_index + 1;
			} else {
				return std::nullopt;
			}
		}
		if (!receiver_id || !caster_id) {
			return std::nullopt;
		}
		return LabelTable(scope, receiver_id, caster_id);
	}

	[[nodiscard]] std::optional<LabelRole> lookup(const LabelScope &scope, std::uint32_t token) const {
		if (scope != active) return std::nullopt;
		if (token == 0) return LabelRole::background;
		if (token == receiver_token) return LabelRole::receiver;
		if (token == caster_token) return LabelRole::caster;
		return std::nullopt;
	}

	[[nodiscard]] bool accept(const LabelReadback &readback) const {
		if (readback.scope != active || !readback.download || !readback.complete) {
			return false;
		}
		const LabelSample &control = readback.caster_control;
		if (control.x >= active.depth.pass.request.width || control.y >= active.depth.pass.request.height ||
				control.token != caster_token) {
			return false;
		}
		if (control.x >= left && control.x < left + width &&
				((control.y >= shadow_top && control.y < shadow_top + height) ||
						(control.y >= lit_top && control.y < lit_top + height))) {
			return false;
		}
		return probe(readback.shadow, shadow_top) && probe(readback.lit, lit_top);
	}
};

} // namespace egp::shadow
