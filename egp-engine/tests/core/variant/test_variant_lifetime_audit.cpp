/**************************************************************************/
/*  test_variant_lifetime_audit.cpp                                                      */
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

TEST_FORCE_LINK(test_variant_lifetime_audit)

#include "core/object/ref_counted.h"
#include "core/variant/array.h"
#include "core/variant/dictionary.h"
#include "core/variant/variant.h"

#include <utility>

namespace TestVariantLifetimeAudit {

class TrackedReference : public RefCounted {
	GDCLASS(TrackedReference, RefCounted);
	int &destructions;

protected:
	static void _bind_methods() {}

public:
	explicit TrackedReference(int &p_destructions) : destructions(p_destructions) {}
	~TrackedReference() override { destructions++; }
};

class TrackedBorrowed : public Object {
	GDCLASS(TrackedBorrowed, Object);
	int &destructions;

protected:
	static void _bind_methods() {}

public:
	explicit TrackedBorrowed(int &p_destructions) : destructions(p_destructions) {}
	~TrackedBorrowed() override { destructions++; }
};

TEST_CASE("[VariantLifetimeAudit] Copies retain exactly one owner and self assignment is neutral") {
	int destructions = 0;
	Ref<TrackedReference> owner = memnew(TrackedReference(destructions));
	TrackedReference *raw = owner.ptr();
	const ObjectID id = raw->get_instance_id();
	CHECK(raw->get_reference_count() == 1);
	Variant first = owner;
	CHECK(raw->get_reference_count() == 2);
	{
		Variant copied(first);
		CHECK(copied.is_ref_counted());
		CHECK(copied.get_validated_object() == raw);
		CHECK(raw->get_reference_count() == 3);
		// A separate alias defeats compiler self-assignment warnings while exercising
		// the actual same-object assignment boundary.
		const Variant &same = copied;
		copied = same;
		CHECK(raw->get_reference_count() == 3);
		CHECK(destructions == 0);
	}
	CHECK(raw->get_reference_count() == 2);
	owner.unref();
	REQUIRE_OR_RETURN(ObjectDB::get_instance(id) == raw, "The object is still alive.");
	CHECK(raw->get_reference_count() == 1);
	CHECK(destructions == 0);
	first = Variant();
	CHECK(destructions == 1);
	CHECK(ObjectDB::get_instance(id) == nullptr);
	first = Variant();
	CHECK(destructions == 1);
}

TEST_CASE("[VariantLifetimeAudit] Moves transfer ownership and release the overwritten destination") {
	int source_destructions = 0;
	int replaced_destructions = 0;
	Ref<TrackedReference> source_owner = memnew(TrackedReference(source_destructions));
	Ref<TrackedReference> replaced_owner = memnew(TrackedReference(replaced_destructions));
	TrackedReference *raw = source_owner.ptr();
	const ObjectID source_id = raw->get_instance_id();
	const ObjectID replaced_id = replaced_owner->get_instance_id();
	Variant source = source_owner;
	Variant destination = replaced_owner;
	source_owner.unref();
	replaced_owner.unref();
	Variant moved(std::move(source));
	CHECK(source.get_type() == Variant::NIL);
	CHECK(moved.get_validated_object() == raw);
	REQUIRE_OR_RETURN(ObjectDB::get_instance(source_id) == raw, "The object is still alive.");
	CHECK(raw->get_reference_count() == 1);
	CHECK(source_destructions == 0);
	CHECK(replaced_destructions == 0);
	destination = std::move(moved);
	CHECK(moved.get_type() == Variant::NIL);
	CHECK(destination.get_validated_object() == raw);
	CHECK(replaced_destructions == 1);
	CHECK(ObjectDB::get_instance(replaced_id) == nullptr);
	REQUIRE_OR_RETURN(ObjectDB::get_instance(source_id) == raw, "The object is still alive.");
	CHECK(raw->get_reference_count() == 1);
	Variant &same = destination;
	destination = std::move(same);
	CHECK(destination.get_validated_object() == raw);
	CHECK(source_destructions == 0);
	source = Variant();
	moved = Variant();
	CHECK(source_destructions == 0);
	destination = Variant();
	CHECK(source_destructions == 1);
	CHECK(ObjectDB::get_instance(source_id) == nullptr);
}

TEST_CASE("[VariantLifetimeAudit] Shared containers and duplicated slots release their actual owners") {
	int destructions = 0;
	Ref<TrackedReference> owner = memnew(TrackedReference(destructions));
	TrackedReference *raw = owner.ptr();
	const ObjectID id = raw->get_instance_id();
	Array items;
	items.push_back(owner);
	CHECK(raw->get_reference_count() == 2);
	Array shared = items;
	CHECK(raw->get_reference_count() == 2);
	Array independent = items.duplicate();
	// Mutate the duplicate before counting its element owners. The observable
	// contract is independence after mutation; duplication may defer slot copies.
	independent.push_back(73);
	CHECK(items.size() == 1);
	REQUIRE_OR_RETURN(independent.size() == 2, vformat("independent has %d elements.", independent.size()));
	CHECK(independent[1] == Variant(73));
	CHECK(raw->get_reference_count() == 3);
	Dictionary mapping;
	mapping["owned"] = owner;
	CHECK(raw->get_reference_count() == 4);
	Variant boxed_array = items;
	CHECK(raw->get_reference_count() == 4);
	owner.unref();
	items.clear();
	CHECK(shared.is_empty());
	CHECK(static_cast<Array>(boxed_array).is_empty());
	CHECK(independent.size() == 2);
	REQUIRE_OR_RETURN(ObjectDB::get_instance(id) == raw, "The object is still alive.");
	CHECK(raw->get_reference_count() == 2);
	CHECK(destructions == 0);
	independent.clear();
	REQUIRE_OR_RETURN(ObjectDB::get_instance(id) == raw, "The object is still alive.");
	CHECK(raw->get_reference_count() == 1);
	CHECK(destructions == 0);
	CHECK(mapping.erase("owned"));
	CHECK(destructions == 1);
	CHECK(ObjectDB::get_instance(id) == nullptr);
	mapping.clear();
	boxed_array = Variant();
	CHECK(destructions == 1);
}

TEST_CASE("[VariantLifetimeAudit] Borrowed objects are not owned and stale handles validate safely") {
	int destructions = 0;
	TrackedBorrowed *raw = memnew(TrackedBorrowed(destructions));
	const ObjectID id = raw->get_instance_id();
	Variant borrowed = raw;
	Variant copied = borrowed;
	Array container;
	container.push_back(borrowed);
	CHECK_FALSE(borrowed.is_ref_counted());
	CHECK(borrowed.get_validated_object() == raw);
	bool previously_freed = true;
	CHECK(borrowed.get_validated_object_with_check(previously_freed) == raw);
	CHECK_FALSE(previously_freed);
	copied = Variant();
	container.clear();
	CHECK(destructions == 0);
	CHECK(ObjectDB::get_instance(id) == raw);
	// The raw owner's explicit deletion must work even while the borrowed Variant
	// survives; only validated lookup is used after this point, never raw conversion.
	memdelete(raw);
	CHECK(destructions == 1);
	CHECK(ObjectDB::get_instance(id) == nullptr);
	CHECK(borrowed.get_validated_object_with_check(previously_freed) == nullptr);
	CHECK(previously_freed);
	Variant stale_copy = borrowed;
	CHECK(stale_copy.get_validated_object() == nullptr);
	borrowed = Variant();
	stale_copy = Variant();
	CHECK(destructions == 1);
	previously_freed = true;
	Variant nil;
	CHECK(nil.get_validated_object_with_check(previously_freed) == nullptr);
	CHECK_FALSE(previously_freed);
}

} // namespace TestVariantLifetimeAudit
