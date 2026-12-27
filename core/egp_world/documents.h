#pragma once

#include "world.h"

#include <memory>
#include <string>
#include <tuple>

namespace egp::documents {

enum class Doc : std::uint64_t {};
enum class Instance : std::uint64_t {};
enum class Placement : std::uint64_t {};
enum class Object : std::uint64_t {};
enum class Cell : std::uint64_t {};
enum class Component : std::uint64_t { transform = 1 };
enum class Field : std::uint64_t { local = 1 };
enum class Element : std::uint64_t {};

struct Pin {
	Doc doc;
	std::uint64_t revision;
};

struct Node {
	Object id;
	std::optional<Object> parent;
	Vec3 local;
	std::string label;
};

struct Place {
	Placement id;
	Pin source;
	std::optional<Object> parent;
	Cell cell;
};

struct Definition {
	Pin pin;
	std::vector<Node> nodes;
	std::vector<Place> placements;
};

struct Key {
	Instance scene;
	std::vector<Placement> path;
	Object object;

	bool operator<(const Key &other) const {
		return std::tie(scene, path, object) < std::tie(other.scene, other.path, other.object);
	}
};

// Entry-local identities are independent of display labels and runtime handles.
// Persist these numeric tags. Zero denotes an unassigned role.
enum class SceneNodeRole : std::uint32_t { unknown = 0, scene_root = 1, behavior_player = 2 };

struct SceneTreeId {
	std::string value;
	bool operator==(const SceneTreeId &other) const { return value == other.value; }
};

struct SceneSequenceId {
	std::string value;
	bool operator==(const SceneSequenceId &other) const { return value == other.value; }
};

struct SceneNodeBinding {
	Key key{};
	std::string identity;
	SceneNodeRole role = SceneNodeRole::unknown;
	std::optional<SceneTreeId> behavior_tree{};
};

struct SceneTree {
	SceneTreeId identity;
	SceneSequenceId root_task;
	std::vector<std::string> child_ids;
	std::vector<std::string> override_names;
};

struct SceneSequence {
	SceneSequenceId identity;
	std::vector<std::string> child_ids;
	std::vector<std::string> override_names;
};

// Keep authored order and duplicate rows visible until draft validation.
struct SceneRoles {
	std::vector<SceneNodeBinding> nodes;
	std::vector<SceneTree> trees;
	std::vector<SceneSequence> sequences;
};

struct Scene {
	Pin entry;
	Instance instance;
	std::vector<Definition> definitions;
	std::optional<SceneRoles> roles{};
};

struct Target {
	Key key;
	Component component;
	Field field;
	std::optional<Element> element;

	bool operator<(const Target &other) const {
		return std::tie(key, component, field, element) < std::tie(other.key, other.component, other.field, other.element);
	}
};

// Promote one explicitly overridden local to its reusable definition.
struct DefinitionLocal {
	StableId source;
	Target target;
	Pin pin;
	Vec3 before;
	Vec3 after;
};

struct Edit {
	std::uint64_t revision;
	Target target;
	std::optional<Vec3> before;
	std::optional<Vec3> after;
};

struct Member {
	Instance owner;
	StableId placed_root;
	Cell cell;
	std::size_t order;
};

enum class ConflictReason { MissingObject, UnsupportedField };

struct Conflict {
	Target target;
	ConflictReason reason;
};

struct AuthoredField;
struct AuthoredFields;
struct RetainedFields;

// An opaque authoring value, never a save of a running simulation.
class Checkpoint {
	friend class Draft;
	friend struct AuthoringImage;
	Scene scene;
	std::uint64_t revision = 1;
	std::map<Target, Vec3> overrides;
	std::map<Key, StableId> ids;
	std::map<StableId, std::shared_ptr<const RetainedFields>> retained;
	StableId high_water = 0;

	explicit Checkpoint(Scene source);
	bool append_override(const Target &target, Vec3 value);
	static void copy_retained(const RetainedFields &group, std::uint32_t &version,
			bool &local_required, std::vector<AuthoredField> &optional);
	bool append_retained(StableId owner, std::uint32_t version, bool local_required,
			const std::vector<AuthoredField> &optional, std::size_t &remaining);
};

class Draft {
	friend class History;
	std::optional<Checkpoint> save_with_floor(StableId floor) const;
	static bool fits_field_budget(const Checkpoint &saved, std::size_t remaining);
	bool replace_fields(const AuthoredFields &group, std::size_t limit);
	bool carry_fields(const Draft &source, StableId selected, StableId created, std::size_t limit);
	Checkpoint data;
	Snapshot records;
	std::map<StableId, Member> members;
	std::vector<Conflict> unresolved;
	bool valid = false;

	bool ready_for_activation() const { return valid && unresolved.empty(); }
	Draft(Checkpoint saved, bool require_complete);
	bool expand(bool require_complete = false);
	bool commit(Checkpoint next);
	bool commit_definition_change(Checkpoint next, Doc changed);

public:
	// Reserve a disjoint range for each additional scene instance in the same World.
	explicit Draft(Scene source, StableId first_id = 1);
	explicit Draft(Checkpoint saved);

	// Restore an exact in-memory binding set. Never allocate missing keys.
	[[nodiscard]] static std::optional<Draft> rehydrate(Scene scene, std::map<Key, StableId> ids,
			std::map<Target, Vec3> overrides, StableId high_water, std::uint64_t revision = 1);
	StableId high_water() const { return data.high_water; }

	// Provisional History default. The authoring budget is not part of the document format.
	static constexpr std::size_t field_budget = 16 * 1024 * 1024;
	std::shared_ptr<const AuthoredFields> authored_fields(const Key &key) const;

	const Scene &scene() const { return data.scene; }
	std::uint64_t revision() const { return data.revision; }
	std::optional<StableId> id(const Key &key) const;
	std::optional<Member> member(StableId value) const;
	std::optional<Vec3> explicit_value(const Target &target) const;
	const std::vector<Conflict> &conflicts() const { return unresolved; }

	// Missing targets remain editable conflicts. Clear the explicit value to resolve.
	std::optional<Edit> apply(const Edit &edit);
	bool apply_definition(const DefinitionLocal &edit);
	bool rename(Pin pin, Object object, std::string label);
	bool move(const Key &root, Cell expected, Cell destination);
	std::optional<Checkpoint> save() const;

	// Owned stable records for runtime startup. Invalid or conflicted drafts
	// cannot activate, even when the authoring checkpoint can be saved.
	[[nodiscard]] std::optional<Snapshot> activation_snapshot() const;
	[[nodiscard]] bool matches_activation(const Snapshot &expected) const {
		return ready_for_activation() && records == expected;
	}

	// Single writer at a structural barrier. Neither path retains World handles.
	bool spawn(World &world) const;
	bool publish(World &world) const;
};

} // namespace egp::documents
