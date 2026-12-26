#pragma once

#include "document_history.h"
#include "field_migration.h"

#include <set>

namespace egp::documents {

// The envelope describes authored role presence only. Draft expansion owns
// validation of membership and links against the resolved scene.
[[nodiscard]] inline bool valid_authoring_envelope(std::uint32_t version, const Scene &scene) {
	return scene.roles ? version == 2 && !scene.roles->nodes.empty() : version == 1;
}

struct ImageBinding {
	Key key;
	StableId id;
};

struct ImageOverride {
	Target target;
	Vec3 value;
};

struct ImageRetained {
	StableId owner;
	std::uint32_t version;
	bool local_required;
	std::vector<AuthoredField> optional;
};

// Trusted in-memory values. Scene vectors retain authored order. The three
// tables are strictly ordered by Key, Target and stable owner respectively.
struct AuthoringImage {
	std::uint32_t version = 1;
	Scene scene{};
	std::uint64_t revision = 0; // Draft revision, independent of the History cursor.
	StableId high_water = 0;
	std::vector<ImageBinding> bindings;
	std::vector<ImageOverride> overrides;
	std::vector<ImageRetained> retained;

private:
	friend std::optional<AuthoringImage> encode_authoring(const History &);
	friend std::unique_ptr<History> decode_authoring(const AuthoringImage &, std::size_t);

	static std::optional<AuthoringImage> project(const Checkpoint &saved);
	std::optional<Checkpoint> reconstruct(std::size_t field_budget) const;
};

inline std::optional<AuthoringImage> AuthoringImage::project(const Checkpoint &saved) {
	AuthoringImage image;
	image.version = saved.scene.roles ? 2u : 1u;
	if (!valid_authoring_envelope(image.version, saved.scene)) {
		return std::nullopt;
	}
	image.scene = saved.scene;
	image.revision = saved.revision;
	image.high_water = saved.high_water;
	image.bindings.reserve(saved.ids.size());
	image.overrides.reserve(saved.overrides.size());
	image.retained.reserve(saved.retained.size());
	for (const auto &[key, id] : saved.ids) {
		image.bindings.push_back({ key, id });
	}
	for (const auto &[target, value] : saved.overrides) {
		image.overrides.push_back({ target, value });
	}
	for (const auto &[owner, group] : saved.retained) {
		auto &row = image.retained.emplace_back();
		row.owner = owner;
		Checkpoint::copy_retained(*group, row.version, row.local_required, row.optional);
	}
	return image;
}

inline std::optional<Checkpoint> AuthoringImage::reconstruct(std::size_t field_budget) const {
	if (!valid_authoring_envelope(version, scene) || !revision) {
		return {};
	}
	Checkpoint saved(scene);
	saved.revision = revision;
	saved.high_water = high_water;
	std::set<StableId> owners;
	for (const auto &[key, id] : bindings) {
		if ((!saved.ids.empty() && !(saved.ids.rbegin()->first < key)) ||
				key.scene != scene.instance || !id || id > high_water || !owners.insert(id).second) {
			return {};
		}
		saved.ids.emplace_hint(saved.ids.end(), key, id);
	}
	// Missing and unsupported targets are authored conflicts. Strict reopen
	// checks binding completeness and derives conflicts without applying edits.
	for (const auto &[target, value] : overrides) {
		if (!saved.append_override(target, value)) {
			return {};
		}
	}
	StableId previous = 0;
	for (const auto &group : retained) {
		if (group.owner <= previous || !owners.contains(group.owner) || !group.version) {
			return {};
		}
		if (!saved.append_retained(group.owner, group.version, group.local_required, group.optional, field_budget)) {
			return {};
		}
		previous = group.owner;
	}
	return saved;
}

[[nodiscard]] inline std::optional<AuthoringImage> encode_authoring(const History &source) {
	const auto saved = source.save_authoring();
	if (!saved) {
		return {};
	}
	return AuthoringImage::project(*saved);
}

[[nodiscard]] inline std::unique_ptr<History> decode_authoring(const AuthoringImage &image,
		std::size_t field_budget = Draft::field_budget) {
	const auto saved = image.reconstruct(field_budget);
	return saved ? History::reopen_authoring(*saved, field_budget) : nullptr;
}

} // namespace egp::documents
