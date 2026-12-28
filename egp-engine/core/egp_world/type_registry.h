#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <mutex>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace egp {

class World;

// Assigned schema identities, independent of registration order and entity IDs.
using TypeId = std::uint64_t;
inline constexpr TypeId parent_type_id = 1;
inline constexpr TypeId local_position_type_id = 2;

enum class ValueKind { StableId, Vec3 };

struct TypeDescriptor {
	TypeId id;
	std::string name;
	std::uint32_t version;
	ValueKind kind;

	bool operator==(const TypeDescriptor &) const = default;
};

enum class RegistrationResult {
	Added,
	Frozen,
	Invalid,
	Duplicate,
	IncompatibleSchema,
	IdConflict,
	NameConflict,
	Full,
};

// Single writer during startup. Publish to readers only after freeze().
class TypeRegistry {
public:
	static constexpr std::size_t max_types = 256;

	TypeRegistry();
	TypeRegistry(const TypeRegistry &) = delete;
	TypeRegistry &operator=(const TypeRegistry &) = delete;

	[[nodiscard]] RegistrationResult register_type(TypeDescriptor type);
	bool freeze();
	bool frozen() const { return sealed; }
	std::size_t size() const { return types.size(); }

	// Successful insertion can invalidate pointers. Frozen views and pointers
	// remain valid until the registry is destroyed.
	const TypeDescriptor *find(TypeId id) const;
	const TypeDescriptor *find(std::string_view name) const;
	// Empty during registration, then ordered by ascending type ID.
	std::span<const TypeDescriptor> view() const;

private:
	friend class SparseTags;
	// Each writable tag store owns its declaration. Registry bookkeeping
	// never extends a store's lifetime or mutates the frozen payload view.
	struct TagDeclaration {
		const World *world;
		std::vector<TypeId> ids;
	};
	using TagClaim = std::shared_ptr<const TagDeclaration>;
	TagClaim claim_tags(const World &world, std::vector<TypeId> ids) const;

	mutable std::mutex tag_mutex;
	mutable std::vector<std::weak_ptr<const TagDeclaration>> declarations;

	std::vector<TypeDescriptor>::const_iterator lower_bound(TypeId id) const;

	std::vector<TypeDescriptor> types;
	bool sealed = false;
};

} // namespace egp
