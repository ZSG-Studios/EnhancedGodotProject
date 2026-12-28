/**************************************************************************/
/*  test_pooled_list.cpp                                                  */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#include "tests/test_macros.h"

TEST_FORCE_LINK(test_pooled_list)

#include "core/templates/pooled_list.h"

namespace TestPooledList {

static LocalVector<uint32_t> make_freelist(std::initializer_list<uint32_t> p_ids) {
	LocalVector<uint32_t> ids;
	for (uint32_t id : p_ids) {
		ids.push_back(id);
	}
	return ids;
}

TEST_CASE("[PooledList] restore_layout restores the reserved size, free list and used size") {
	PooledList<int> pool;
	uint32_t id = 0;
	for (int i = 0; i < 4; i++) {
		*pool.request(id) = i;
	}
	pool.free(1);
	pool.free(3);
	// LocalVector's copy constructor is explicit, so the copy is direct-initialized.
	const LocalVector<uint32_t> saved(pool.get_freelist());
	CHECK(saved.size() == 2);

	PooledList<int> restored;
	CHECK(restored.restore_layout(pool.reserved_size(), saved));
	CHECK(restored.reserved_size() == 4);
	CHECK(restored.used_size() == 2);
	CHECK(restored.get_freelist().size() == 2);

	// request() hands out the free ids in the same order as in the saved pool.
	uint32_t from_saved = 0;
	uint32_t from_restored = 0;
	pool.request(from_saved);
	restored.request(from_restored);
	CHECK(from_saved == from_restored);
	pool.request(from_saved);
	restored.request(from_restored);
	CHECK(from_saved == from_restored);
	CHECK(restored.used_size() == 4);
	restored.request(from_restored);
	CHECK(from_restored == 4);
}

TEST_CASE("[PooledList] restore_layout rejects a bad free list and changes nothing") {
	PooledList<int> pool;
	uint32_t id = 0;
	for (int i = 0; i < 3; i++) {
		*pool.request(id) = i;
	}
	pool.free(2);

	ERR_PRINT_OFF;
	SUBCASE("Longer than the reserved size") {
		CHECK_FALSE(pool.restore_layout(1, make_freelist({ 0, 0 })));
	}
	SUBCASE("An id out of range") {
		CHECK_FALSE(pool.restore_layout(4, make_freelist({ 1, 4 })));
	}
	SUBCASE("An id twice") {
		CHECK_FALSE(pool.restore_layout(4, make_freelist({ 1, 3, 1 })));
	}
	ERR_PRINT_ON;

	CHECK(pool.reserved_size() == 3);
	CHECK(pool.used_size() == 2);
	REQUIRE_OR_RETURN(pool.get_freelist().size() == 1, "The free list holds one id.");
	CHECK(pool.get_freelist()[0] == 2);
	CHECK(pool[0] == 0);
	CHECK(pool[1] == 1);
}

} // namespace TestPooledList
