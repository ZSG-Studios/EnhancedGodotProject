#pragma once

#include <compare>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace egp::shadow {

// Copied fixture identities only. The observer owns the resources and must
// invalidate the attempt on replacement, ambiguous aliasing or loss of coverage.
struct Request {
	std::uint64_t session{}, serial{}, viewport{}, camera{}, target{}, color_texture{}, final_framebuffer{};
	std::uint32_t width{}, height{};
	bool operator==(const Request &) const = default;
};

struct Pass {
	Request request{};
	std::uint64_t viewport_pass{};
	std::int32_t view = -1;
	bool operator==(const Pass &) const = default;
};

struct Command {
	std::uint64_t epoch{};
	std::int32_t index = -1;
	std::int32_t ordinal = -1;
	auto operator<=>(const Command &) const = default;
};

enum class Aspect { unknown, depth, color };

struct Surface {
	std::uint64_t attachment{}, backing{};
	Aspect aspect{};
	std::int32_t mip = -1, layer = -1;
	bool operator==(const Surface &) const = default;
};

// Supply a known operation only for a witnessed, stored whole-surface
// version. A clear, attachment bind or pass counter alone is insufficient.
enum class Operation { unknown, depth_geometry, final_tonemap };

struct Writer {
	Pass pass{};
	Command command{};
	std::uint64_t framebuffer{};
	Surface output{};
	Operation operation{};
	bool operator==(const Writer &) const = default;
};

struct Dispatch {
	Writer writer{};
	Command command{};
	Surface sampled{};
	std::uint64_t output_buffer{};
	bool operator==(const Dispatch &) const = default;
};

struct DepthCopy {
	Dispatch dispatch{};
	Command command{};
	std::uint64_t source_buffer{}, download{};
	bool operator==(const DepthCopy &) const = default;
};

struct ColorCopy {
	Writer writer{};
	Command command{};
	Surface source{};
	std::uint64_t color_texture{}, download{};
	bool operator==(const ColorCopy &) const = default;
};

// Diagnostic lineage, not evidence of pixel contents or GPU execution.
struct Lineage {
	DepthCopy depth{};
	ColorCopy color{};
};

class WriteRecord {
	enum class Stage { idle, armed, drawing, depth, sampled, queued, color, sealed, copied, taken, rejected };
	Stage stage = Stage::idle;
	Pass active{};
	Lineage trace{};
	bool depth_done = false;
	bool color_done = false;

	static constexpr std::size_t bytes = 384 * 288 * 4; // One float or RGBA8 per pixel.

	static bool valid(const Command &command) {
		return command.epoch && command.index >= 0 && command.ordinal >= 0;
	}

	// Different operations here are separate graph commands, even when
	// a single list contains multiple draws with different ordinals.
	static bool follows(const Command &next, const Command &prior) {
		return valid(next) && (next.epoch > prior.epoch ||
				(next.epoch == prior.epoch && next.index > prior.index));
	}

	bool writer_matches(const Writer &writer, Aspect aspect, Operation operation) const {
		const Surface &out = writer.output;
		return writer.pass == active && valid(writer.command) && writer.framebuffer &&
				writer.operation == operation && out.attachment && out.backing &&
				out.aspect == aspect && out.mip == 0 && out.layer == active.view;
	}

	bool reject() {
		invalidate();
		return false;
	}

public:
	WriteRecord() = default;
	WriteRecord(const WriteRecord &) = delete;
	WriteRecord &operator=(const WriteRecord &) = delete;

	// Serial owner. Report every relevant event, including unexpected writes.
	// Invalidate on gaps, lost provenance, cancellation and intervening changes.
	void invalidate() { stage = Stage::rejected; }
	[[nodiscard]] bool failed() const { return stage == Stage::rejected; }

	[[nodiscard]] bool arm(const Request &request) {
		if (stage != Stage::idle || !request.session || !request.serial || !request.viewport ||
				!request.camera || !request.target || !request.color_texture || !request.final_framebuffer ||
				request.width != 384 || request.height != 288) {
			return reject();
		}
		active.request = request;
		stage = Stage::armed;
		return true;
	}

	[[nodiscard]] bool begin(const Pass &pass) {
		if (stage != Stage::armed || pass.request != active.request || !pass.viewport_pass || pass.view != 0) {
			return reject();
		}
		active = pass;
		stage = Stage::drawing;
		return true;
	}

	[[nodiscard]] bool depth_write(const Writer &writer) {
		if (stage != Stage::drawing || !writer_matches(writer, Aspect::depth, Operation::depth_geometry)) {
			return reject();
		}
		trace.depth.dispatch.writer = writer;
		stage = Stage::depth;
		return true;
	}

	[[nodiscard]] bool dispatch(const Dispatch &sample) {
		const Writer &writer = trace.depth.dispatch.writer;
		if (stage != Stage::depth || sample.writer != writer || sample.sampled != writer.output ||
				!sample.output_buffer || !follows(sample.command, writer.command)) {
			return reject();
		}
		trace.depth.dispatch = sample;
		stage = Stage::sampled;
		return true;
	}

	[[nodiscard]] bool depth_copy(const DepthCopy &copy) {
		const Dispatch &sample = trace.depth.dispatch;
		if (stage != Stage::sampled || copy.dispatch != sample || copy.source_buffer != sample.output_buffer ||
				!copy.download || !follows(copy.command, sample.command)) {
			return reject();
		}
		trace.depth = copy;
		stage = Stage::queued;
		return true;
	}

	[[nodiscard]] bool color_write(const Writer &writer) {
		const Surface &depth = trace.depth.dispatch.writer.output;
		if (stage != Stage::queued || !writer_matches(writer, Aspect::color, Operation::final_tonemap) ||
				writer.framebuffer != active.request.final_framebuffer || !follows(writer.command, trace.depth.command) ||
				writer.output.attachment == depth.attachment || writer.output.backing == depth.backing) {
			return reject();
		}
		trace.color.writer = writer;
		stage = Stage::color;
		return true;
	}

	[[nodiscard]] bool seal(const Pass &pass) {
		if (stage != Stage::color || pass != active) {
			return reject();
		}
		stage = Stage::sealed;
		return true;
	}

	[[nodiscard]] bool color_copy(const ColorCopy &copy) {
		const Writer &writer = trace.color.writer;
		if (stage != Stage::sealed || copy.writer != writer || copy.source != writer.output ||
				copy.color_texture != active.request.color_texture || !copy.download ||
				copy.download == trace.depth.download || !follows(copy.command, writer.command)) {
			return reject();
		}
		trace.color = copy;
		stage = Stage::copied;
		return true;
	}

	// Completion is independent of recording order. A synchronous color
	// readback may flush and deliver the earlier depth callback first.
	[[nodiscard]] bool complete_depth(const DepthCopy &copy, std::size_t size) {
		if (stage < Stage::queued || stage > Stage::copied || depth_done || copy != trace.depth || size != bytes) {
			return reject();
		}
		depth_done = true;
		return true;
	}

	[[nodiscard]] bool complete_color(const ColorCopy &copy, std::size_t size) {
		if (stage != Stage::copied || color_done || copy != trace.color || size != bytes) {
			return reject();
		}
		color_done = true;
		return true;
	}

	[[nodiscard]] std::optional<Lineage> take() {
		if (stage != Stage::copied || !depth_done || !color_done) {
			invalidate();
			return std::nullopt;
		}
		stage = Stage::taken;
		return trace;
	}
};

} // namespace egp::shadow
