/**************************************************************************/
/*  test_objectdb_snapshot.cpp                                                */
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

TEST_FORCE_LINK(test_objectdb_snapshot)

#include "modules/modules_enabled.gen.h"

#if defined(DEBUG_ENABLED) && defined(MODULE_OBJECTDB_PROFILER_ENABLED)
#include "core/core_bind.h"
#include "core/debugger/engine_debugger.h"
#include "core/io/compression.h"
#include "core/object/ref_counted.h"
#include "modules/objectdb_profiler/snapshot_collector.h"

namespace TestObjectDBSnapshot {

class CaptureDebugger : public EngineDebugger {
public:
	String message;
	Array arguments;
	static void select(EngineDebugger *p_debugger, ScriptDebugger *p_script) {
		singleton = p_debugger;
		script_debugger = p_script;
	}
	void send_message(const String &p_message, const Array &p_arguments) override {
		message = p_message;
		arguments = p_arguments;
	}
	void send_error(const String &, const String &, int, const String &, const String &, bool, ErrorHandlerType) override {}
	void debug(bool = true, bool = false) override {}
};

// Restore the real debugger and global compression level even when REQUIRE aborts.
struct ScopedCapture {
	EngineDebugger *previous = EngineDebugger::get_singleton();
	ScriptDebugger *previous_script = EngineDebugger::get_script_debugger();
	int previous_level = Compression::zlib_level;
	CaptureDebugger *capture = memnew(CaptureDebugger);
	static constexpr int request_id = 0x4f444242;
	ScopedCapture() { CaptureDebugger::select(capture, nullptr); }
	~ScopedCapture() {
		bool captured = false;
		// Erase this request even if an assertion aborts before the final chunk.
		SnapshotCollector::parse_message(nullptr, "request_snapshot_chunk", Array{ request_id, 0, INT32_MAX }, captured);
		Compression::zlib_level = previous_level;
		memdelete(capture); // Base destructor sees only the isolated null ScriptDebugger.
		CaptureDebugger::select(previous, previous_script);
	}
};

TEST_CASE("[ObjectDBProfiler] Snapshot compression bound and chunk roundtrip") {
	ScopedCapture scope;
	SUBCASE("stored DEFLATE must expand beyond the serialized input") {
		Compression::zlib_level = 0;
	}
	SUBCASE("default DEFLATE with incompressible property data") {
		Compression::zlib_level = -1;
	}

	Ref<RefCounted> object;
	object.instantiate();
	PackedByteArray payload;
	REQUIRE_OR_RETURN(payload.resize(1024 * 1024 - 64) == OK, "Needed by the rest of the test."); // Below SceneDebuggerObject's per-property cap.
	uint32_t random = 0x6d2b79f5;
	for (int i = 0; i < payload.size(); i++) {
		random ^= random << 13;
		random ^= random >> 17;
		random ^= random << 5;
		payload.set(i, uint8_t(random));
	}
	object->set_meta("objectdb_bound_payload", payload);
	const int request_id = ScopedCapture::request_id;
	bool captured = false;
	REQUIRE_OR_RETURN(SnapshotCollector::parse_message(nullptr, "request_prepare_snapshot", Array{ request_id, "bound-regression" }, captured) == OK, "Needed by the rest of the test.");
	REQUIRE_OR_RETURN(captured, "Needed by the rest of the test.");
	REQUIRE_OR_RETURN(scope.capture->message == "snapshot:snapshot_prepared", "Needed by the rest of the test.");
	REQUIRE_OR_RETURN(scope.capture->arguments.size() == 2, vformat("Expected %s, got %s.", 2, scope.capture->arguments.size()));
	const int compressed_size = scope.capture->arguments[1];
	REQUIRE_OR_RETURN(compressed_size > 0, "Needed by the rest of the test.");
	PackedByteArray compressed;
	for (int begin = 0; begin < compressed_size;) {
		const int end = MIN(begin + 16384, compressed_size);
		REQUIRE_OR_RETURN(SnapshotCollector::parse_message(nullptr, "request_snapshot_chunk", Array{ request_id, begin, end }, captured) == OK, "Needed by the rest of the test.");
		REQUIRE_OR_RETURN(captured, "Needed by the rest of the test.");
		REQUIRE_OR_RETURN(scope.capture->message == "snapshot:snapshot_chunk", "Needed by the rest of the test.");
		PackedByteArray chunk = scope.capture->arguments[1];
		REQUIRE_OR_RETURN(chunk.size() == end - begin, vformat("Expected %s, got %s.", end - begin, chunk.size()));
		compressed.append_array(chunk);
		begin = end;
	}
	REQUIRE_OR_RETURN(compressed.size() == compressed_size, vformat("Expected %s, got %s.", compressed_size, compressed.size()));
	Vector<uint8_t> decoded;
	REQUIRE_OR_RETURN(Compression::decompress_dynamic(&decoded, 64 * 1024 * 1024, compressed.ptr(), compressed.size(), Compression::MODE_DEFLATE) == OK, "Needed by the rest of the test.");
	if (Compression::zlib_level == 0) {
		CHECK(compressed.size() > decoded.size());
	}
	CoreBind::Marshalls *marshalls = CoreBind::Marshalls::get_singleton();
	REQUIRE_OR_RETURN(marshalls != nullptr, "Needed by the rest of the test.");
	Array snapshot = marshalls->base64_to_variant(marshalls->raw_to_base64(decoded));
	bool found = false;
	// serialize() appends id, class, properties, then collector extra data.
	REQUIRE_OR_RETURN((snapshot.size() - 1) % 4 == 0, "Needed by the rest of the test.");
	for (int i = 1; i + 3 < snapshot.size(); i += 4) {
		if (uint64_t(snapshot[i]) != uint64_t(object->get_instance_id())) {
			continue;
		}
		Array properties = snapshot[i + 2];
		for (int j = 0; j < properties.size(); j++) {
			Array property = properties[j];
			if (String(property[0]) == "metadata/objectdb_bound_payload") {
				PackedByteArray actual = property[5];
				CHECK(actual == payload);
				found = true;
			}
		}
	}
	CHECK(found);
}
} // namespace TestObjectDBSnapshot
#endif
