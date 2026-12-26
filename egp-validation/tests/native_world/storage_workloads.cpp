#include "storage_workloads.h"

#include "core/egp_world/sparse_tags.h"

#include <bit>
#include <chrono>
#include <memory>
#include <vector>

namespace egp::native_world_test::storage {
namespace {

constexpr TagId built{ 41 };
constexpr std::size_t row_bytes = sizeof(StableId) + sizeof(Vec3);
static_assert(row_bytes == 32);

Vec3 initial(StableId id) {
	return { double(id), double(id % 17), double(id % 31) };
}

// One dense set per archetype. Retain emptied pages for the next insertion.
// Positions and IDs are separate columns. The shared reverse index is external.
template <std::size_t KiB>
class Pages {
	static constexpr std::size_t capacity = KiB * 1024 / row_bytes;
	struct Page {
		StableId ids[capacity];
		Vec3 positions[capacity];
	};
	static_assert(sizeof(Page) == KiB * 1024);

	std::vector<std::unique_ptr<Page>> pages;
	std::size_t count = 0;

public:
	std::size_t size() const { return count; }
	std::size_t allocated() const { return pages.size(); }
	StableId id(std::size_t i) const { return pages[i / capacity]->ids[i % capacity]; }
	Vec3 &position(std::size_t i) { return pages[i / capacity]->positions[i % capacity]; }

	void append(StableId owner, Vec3 value, std::vector<std::size_t> &index) {
		if (count == pages.size() * capacity) {
			pages.push_back(std::make_unique<Page>());
		}
		pages[count / capacity]->ids[count % capacity] = owner;
		position(count) = value;
		index[owner] = count++;
	}

	Vec3 erase(std::size_t i, std::vector<std::size_t> &index) {
		const Vec3 value = position(i);
		--count;
		if (i != count) {
			const auto moved = id(count);
			pages[i / capacity]->ids[i % capacity] = moved;
			position(i) = position(count);
			index[moved] = i;
		}
		return value;
	}

	std::size_t move_all() {
		std::size_t visited = 0;
		for (auto &page : pages) {
			for (auto &p : page->positions) {
				if (visited == count) {
					return visited;
				}
				p.x += 1;
				++visited;
			}
		}
		return visited;
	}
};

// Match World's little-endian FNV-1a word encoding, with a tag word per row.
void mix(std::uint64_t &hash, std::uint64_t word) {
	for (int i = 0; i < 8; ++i) {
		hash ^= word & 255;
		hash *= UINT64_C(1099511628211);
		word >>= 8;
	}
}

template <std::size_t KiB>
bool replay(Trial &trial, Layout layout, Mode mode, World &world, const TypeRegistry &registry,
		const std::vector<Handle> &owners, std::size_t n) {
	trial.chunk_kib = KiB;
	trial.layout = layout;
	const bool sparse = layout == Layout::Sparse;
	SparseTags tags(world, registry, { built }, n);
	if (!tags.valid()) {
		return false;
	}
	Pages<KiB> plain, tagged;
	std::vector<std::size_t> index(owners.size());
	const std::size_t quarter = n / 4;
	const std::array<std::size_t, 4> expected{ n, n, 2 * quarter, quarter + n / 8 };

	for (std::size_t stage = 0; stage < trial.stages.size(); ++stage) {
		auto &result = trial.stages[stage];
		using Clock = std::chrono::steady_clock;
		const auto start = mode == Mode::Measure ? Clock::now() : Clock::time_point{};
		if (stage == 0) {
			for (StableId id = 1; id <= n; ++id) {
				plain.append(id, initial(id), index);
				++result.operations;
			}
		} else if (stage == 1) {
			result.operations = plain.move_all();
		} else if (stage == 2) {
			for (StableId id = 1; id <= quarter; ++id) {
				plain.erase(index[id], index);
				++result.operations;
			}
			for (StableId id = n + 1; id <= n + quarter; ++id) {
				plain.append(id, initial(id), index);
				++result.operations;
			}
		} else {
			// Place every fourth build marker, then dismantle every other placement.
			for (StableId stride : { StableId{ 4 }, StableId{ 8 } }) {
				const bool adding = stride == 4;
				auto &from = adding ? plain : tagged;
				auto &to = adding ? tagged : plain;
				for (StableId id = quarter + stride; id <= n + quarter; id += stride) {
					if (sparse) {
						if (!(adding ? tags.add(owners[id], built) : tags.remove(owners[id], built))) {
							return false;
						}
					} else {
						to.append(id, from.erase(index[id], index), index);
					}
					++result.operations;
				}
			}
		}
		if (mode == Mode::Measure) {
			result.nanoseconds = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count();
		}

		result.rows = plain.size() + tagged.size();
		result.tagged = sparse ? tags.size() : tagged.size();
		result.chunks = plain.allocated() + tagged.allocated();
		result.unused_chunk_bytes = result.chunks * KiB * 1024 - result.rows * row_bytes;
		if (result.operations != expected[stage] || result.rows != n || result.tagged != (stage == 3 ? n / 8 : 0)) {
			return false;
		}

		// Validate every logical ID, reverse index, tag and coordinate independently
		// of physical order. A checksum match alone cannot accept incorrect rows.
		result.checksum = UINT64_C(14695981039346656037);
		mix(result.checksum, 1);
		mix(result.checksum, n);
		const StableId first = stage < 2 ? 1 : quarter + 1;
		for (StableId id = first; id < first + n; ++id) {
			const auto i = index[id];
			const bool member = sparse ? tags.contains(owners[id], built) : (i < tagged.size() && tagged.id(i) == id);
			auto &set = !sparse && member ? tagged : plain;
			if (member != (stage == 3 && id % 8 == 4) || i >= set.size() || set.id(i) != id) {
				return false;
			}
			const auto p = set.position(i);
			Vec3 wanted = initial(id);
			if (stage && id <= n) {
				wanted.x += 1;
			}
			if (p != wanted) {
				return false;
			}
			mix(result.checksum, id);
			mix(result.checksum, std::bit_cast<std::uint64_t>(p.x));
			mix(result.checksum, std::bit_cast<std::uint64_t>(p.y));
			mix(result.checksum, std::bit_cast<std::uint64_t>(p.z));
			mix(result.checksum, member);
		}
	}
	return true;
}

} // namespace

std::optional<Comparison> run_storage_workloads(Mode mode) {
	if (mode != Mode::Check && mode != Mode::Measure) {
		return std::nullopt;
	}
	const std::size_t n = mode == Mode::Check ? 4096 : 16384;
	// World supplies persistent handles for the whole trace. Streaming changes
	// residency of hot rows only, without retiring the underlying identities.
	World world;
	TypeRegistry registry;
	Snapshot records;
	records.reserve(n + n / 4);
	for (StableId id = 1; id <= n + n / 4; ++id) {
		records.push_back({ id, 0, {} });
	}
	if (!registry.freeze() || !world.spawn_batch(records)) {
		return std::nullopt;
	}
	std::vector<Handle> owners(records.size() + 1);
	for (const auto &record : records) {
		owners[record.id] = world.find(record.id);
		if (world.id(owners[record.id]) != record.id) {
			return std::nullopt;
		}
	}

	Comparison results{};
	std::size_t next = 0;
	const auto pair = [&]<std::size_t KiB>() {
		for (auto layout : { Layout::Archetype, Layout::Sparse }) {
			auto &trial = results[next++];
			if (!replay<KiB>(trial, layout, mode, world, registry, owners, n)) {
				return false;
			}
			for (std::size_t i = 0; i < trial.stages.size(); ++i) {
				if (trial.stages[i].checksum != results.front().stages[i].checksum) {
					return false;
				}
			}
		}
		return true;
	};
	if (!pair.operator()<16>() || !pair.operator()<32>() || !pair.operator()<64>()) {
		return std::nullopt;
	}
	return results;
}

} // namespace egp::native_world_test::storage
