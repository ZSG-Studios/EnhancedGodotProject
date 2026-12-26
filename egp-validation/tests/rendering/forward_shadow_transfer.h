#pragma once

#include "forward_shadow_writes.h"

#include <array>
#include <tuple>
#include <variant>

namespace egp::shadow {

// The copy command is the first region. The full key must travel with
// every observation, including the delayed final callback.
using TransferKey = std::variant<DepthCopy, ColorCopy>;

struct TransferRegion {
	Command command{};
	std::uint64_t source_offset{}, payload_offset{}, size{};
};

struct TransferReceipt {
	TransferKey key{};
	std::array<TransferRegion, 64> regions{};
	std::size_t count{};
};

// Single serialized attempt. Only packed float32 depth and RGBA8 color
// are supported. The caller verifies the format and removes row padding.
class TransferTracker {
	enum class Stage { idle, recording, finalized, completed, taken, rejected };
	Stage stage = Stage::idle;
	TransferReceipt receipt{};
	std::uint64_t covered = 0;

	static bool follows(const Command &next, const Command &prior) {
		return next.epoch && next.index >= 0 && next.ordinal >= 0 &&
				(next.epoch > prior.epoch || (next.epoch == prior.epoch && next.index > prior.index));
	}

	static bool valid_key(const TransferKey &key) {
		WriteRecord check;
		if (const auto *depth = std::get_if<DepthCopy>(&key)) {
			const auto &sample = depth->dispatch;
			const auto &writer = sample.writer;
			return check.arm(writer.pass.request) && check.begin(writer.pass) &&
					check.depth_write(writer) && check.dispatch(sample) && check.depth_copy(*depth);
		}

		// Validate color locally without inventing a preceding depth pass.
		// The owning WriteRecord checks the relationship between the two.
		const auto &color = std::get<ColorCopy>(key);
		const auto &writer = color.writer;
		const auto &request = writer.pass.request;
		const auto &source = color.source;
		return check.arm(request) && check.begin(writer.pass) &&
				writer.operation == Operation::final_tonemap && writer.framebuffer == request.final_framebuffer &&
				writer.command.epoch && writer.command.index >= 0 && writer.command.ordinal >= 0 &&
				source == writer.output && source.attachment && source.backing && source.aspect == Aspect::color &&
				source.mip == 0 && source.layer == 0 && color.color_texture == request.color_texture &&
				color.download && follows(color.command, writer.command);
	}

	bool reject() {
		stage = Stage::rejected;
		return false;
	}

public:
	static constexpr std::size_t max_regions = std::tuple_size_v<decltype(TransferReceipt::regions)>;
	static constexpr std::uint64_t payload_bytes = 384 * 288 * 4;

	TransferTracker() = default;
	TransferTracker(const TransferTracker &) = delete;
	TransferTracker &operator=(const TransferTracker &) = delete;

	[[nodiscard]] bool failed() const { return stage == Stage::rejected; }
	void cancel() { stage = Stage::rejected; }

	[[nodiscard]] bool begin(const TransferKey &key) {
		if (stage != Stage::idle || !valid_key(key)) {
			return reject();
		}
		receipt.key = key;
		stage = Stage::recording;
		return true;
	}

	// Match the ordered staging assembly. Checking the remaining length
	// before addition keeps even an untrusted UINT64_MAX size from wrapping.
	[[nodiscard]] bool region(const TransferKey &key, const TransferRegion &part) {
		if (stage != Stage::recording || key != receipt.key || receipt.count >= max_regions ||
				part.source_offset != covered || part.payload_offset != covered ||
				!part.size || part.size % 4 || part.size > payload_bytes - covered) {
			return reject();
		}
		if (receipt.count == 0) {
			if (part.command != std::visit([](const auto &copy) { return copy.command; }, key)) {
				return reject();
			}
		} else if (!follows(part.command, receipt.regions[receipt.count - 1].command)) {
			return reject();
		}
		receipt.regions[receipt.count++] = part;
		covered += part.size;
		return true;
	}

	[[nodiscard]] bool finalize(const TransferKey &key, bool success) {
		if (stage != Stage::recording || key != receipt.key || !success || covered != payload_bytes) {
			return reject();
		}
		stage = Stage::finalized;
		return true;
	}

	[[nodiscard]] bool complete(const TransferKey &key, std::uint64_t size, bool success) {
		if (stage != Stage::finalized || key != receipt.key || !success || size != payload_bytes) {
			return reject();
		}
		stage = Stage::completed;
		return true;
	}

	[[nodiscard]] std::optional<TransferReceipt> take() {
		if (stage != Stage::completed) {
			cancel();
			return std::nullopt;
		}
		stage = Stage::taken;
		return receipt;
	}
};

} // namespace egp::shadow
