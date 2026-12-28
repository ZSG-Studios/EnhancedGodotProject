#pragma once

namespace egp {

enum class SwitchResult { Changed, Unchanged, Rejected };

// Attribute of a present component. Disabling retains its payload and owner.
// Older aggregate initializers that omit this attribute remain enabled.
class ComponentSwitch {
public:
	constexpr ComponentSwitch() = default;
	constexpr explicit ComponentSwitch(bool enabled) : active(enabled) {}

	constexpr bool enabled() const { return active; }

	// Only an actual transition should produce a change notification.
	[[nodiscard]] constexpr bool set_enabled(bool enabled) {
		if (active == enabled) {
			return false;
		}
		active = enabled;
		return true;
	}

	constexpr bool operator==(const ComponentSwitch &) const = default;

private:
	bool active = true;
};

} // namespace egp
