public:
// note .. maybe this can be attached to another node structure?
// depends which works best for cache.
struct ItemPairs {
	struct Link {
		void set(BVHHandle p_handle, void *p_userdata) {
			handle = p_handle;
			userdata = p_userdata;
		}
		BVHHandle handle;
		void *userdata;
	};

	void clear() {
		num_pairs = 0;
		extended_pairs.reset();
		expanded_aabb = BOUNDS();
	}

	BOUNDS expanded_aabb;

	// maybe we can just use the number in the vector TODO
	int32_t num_pairs;
	LocalVector<Link> extended_pairs;

	void add_pair_to(BVHHandle p_handle, void *p_userdata) {
		Link temp;
		temp.set(p_handle, p_userdata);

		extended_pairs.push_back(temp);
		num_pairs++;
	}

	uint32_t find_pair_to(BVHHandle p_handle) const {
		for (int n = 0; n < num_pairs; n++) {
			if (extended_pairs[n].handle == p_handle) {
				return n;
			}
		}
		return uint32_t(-1);
	}

	bool contains_pair_to(BVHHandle p_handle) const {
		return find_pair_to(p_handle) != BVHCommon::INVALID;
	}

	// return success
	void *remove_pair_to(BVHHandle p_handle) {
		void *userdata = nullptr;

		for (int n = 0; n < num_pairs; n++) {
			if (extended_pairs[n].handle == p_handle) {
				userdata = extended_pairs[n].userdata;
				extended_pairs.remove_at_unordered(n);
				num_pairs--;
				break;
			}
		}

		return userdata;
	}

	// experiment : scale the pairing expansion by the number of pairs.
	// when the number of pairs is high, the density is high and a lower collision margin is better.
	// when there are few local pairs, a larger margin is more optimal.
	real_t scale_expansion_margin(real_t p_margin) const {
		// The arithmetic stays in double and is stored to real_t at the same points as before.
		const real_t scaled = static_cast<real_t>(static_cast<double>(static_cast<real_t>(num_pairs)) * (1.0 / 9.0));
		const real_t clamped = MIN(scaled, static_cast<real_t>(1.0));
		const real_t remaining = static_cast<real_t>(1.0 - static_cast<double>(clamped));
		return p_margin * remaining;
	}
};
