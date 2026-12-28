/**************************************************************************/
/*  test_rendering_device_wave1.cpp                                        */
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

#include "core/object/callable_mp.h"
#include "servers/rendering/rendering_device.h"
#include "tests/test_macros.h"

TEST_FORCE_LINK(test_rendering_device_wave1)

namespace TestRenderingDeviceWave1 {

// Deliberately no TEST_CASE registration until the parent supplies the real
// production seam fixture. These are regression bodies, not accepted tests.
// The primitive-only interface can be forward-declared by the parent without
// sharing or duplicating C++ class definitions across translation units.
enum ShutdownEvidence : uint32_t {
	WORKER_GATED_BEFORE_MUTEX = 1u << 0,
	CLOSE_REACHED_PENDING_WAIT = 1u << 1,
	WORKER_COMPLETED = 1u << 2,
	CLOSE_COMPLETED = 1u << 3,
	DRIVER_DESTROYED_AFTER_WORKER = 1u << 4,
	CACHE_BYTES_MATCH = 1u << 5,
};

struct Harness {
	RenderingDevice *(*create_local)(uint32_t, uint32_t) = nullptr;
	bool (*drain)(RenderingDevice *) = nullptr;
	void (*destroy_local)(RenderingDevice *) = nullptr;
	uint32_t (*shutdown_pending_save)() = nullptr;
	uint32_t (*internal_flush_count)(RenderingDevice *) = nullptr;
};

static Harness harness;

void install_harness(RenderingDevice *(*p_create)(uint32_t, uint32_t),
		bool (*p_drain)(RenderingDevice *),
		void (*p_destroy)(RenderingDevice *),
		uint32_t (*p_shutdown)(),
		uint32_t (*p_flush_count)(RenderingDevice *)) {
	harness.create_local = p_create;
	harness.drain = p_drain;
	harness.destroy_local = p_destroy;
	harness.shutdown_pending_save = p_shutdown;
	harness.internal_flush_count = p_flush_count;
}

struct DeviceScope {
	RenderingDevice *device = nullptr;
	DeviceScope() {
		if (harness.create_local) {
			device = harness.create_local(1024 * 1024, 256 * 1024);
		}
	}
	~DeviceScope() {
		if (device && harness.destroy_local) {
			harness.destroy_local(device);
		}
	}
};

class Capture : public Object {
	GDCLASS(Capture, Object);

public:
	uint32_t calls = 0;
	PackedByteArray bytes;
	void receive(PackedByteArray p_bytes) {
		calls++;
		bytes = p_bytes;
	}
};

static Vector<uint8_t> pattern(uint32_t p_size, uint32_t p_salt) {
	Vector<uint8_t> result;
	result.resize(p_size);
	for (uint32_t i = 0; i < p_size; i++) {
		// Nonzero, position-dependent and different between staging blocks.
		result.write[i] = 1 + ((i * 17u + (i >> 8) * 29u + (i >> 18) * 43u + p_salt) % 251);
	}
	return result;
}

// Returns false when the sizes differ, so the caller stops; a differing byte is a CHECK failure and returns true.
static bool check_bytes(const PackedByteArray &p_actual, const Vector<uint8_t> &p_expected) {
	REQUIRE_OR_RETURN_VALUE(p_actual.size() == p_expected.size(), "The data has the expected size.", false);
	// One assertion, but compare every byte and report the first bad offset.
	for (int64_t i = 0; i < p_expected.size(); i++) {
		if (p_actual[i] != p_expected[i]) {
			INFO("first differing byte: ", i);
			CHECK(p_actual[i] == p_expected[i]);
			return true;
		}
	}
	return true;
}

void run_buffer_regression() {
	REQUIRE_OR_RETURN(harness.create_local != nullptr, "The fixture installed the harness.");
	REQUIRE_OR_RETURN(harness.drain != nullptr, "The fixture installed the harness.");
	REQUIRE_OR_RETURN(harness.destroy_local != nullptr, "The fixture installed the harness.");
	REQUIRE_OR_RETURN(harness.internal_flush_count != nullptr, "The fixture installed the harness.");
	const uint32_t sizes[] = { 1024 * 1024 - 32, 1024 * 1024, 1024 * 1024 + 32, 2 * 1024 * 1024 + 64 };
	for (uint32_t size : sizes) {
		INFO("requested bytes: ", size);
		Capture first;
		Capture second;
		DeviceScope scope;
		REQUIRE_OR_RETURN(scope.device != nullptr, "The device was created.");
		Vector<uint8_t> expected = pattern(size, 7);
		RID buffer = scope.device->storage_buffer_create(size, expected);
		REQUIRE_OR_RETURN(buffer.is_valid(), "The buffer was created.");
		// Frees the buffer before scope destroys the device, also when a REQUIRE_OR_RETURN below ends the case.
		TestScopeExit free_buffer([&scope, buffer] { scope.device->free_rid(buffer); });
		const uint32_t flushes_before = harness.internal_flush_count(scope.device);
		CHECK(scope.device->buffer_get_data_async(buffer, callable_mp(&first, &Capture::receive)) == OK);
		// Queue another request before draining; prior occupied staging capacity
		// must not corrupt either callback's accumulator.
		CHECK(scope.device->buffer_get_data_async(buffer, callable_mp(&second, &Capture::receive)) == OK);
		REQUIRE_OR_RETURN(harness.drain(scope.device), "The device drained its pending work.");
		CHECK(first.calls == 1);
		CHECK(second.calls == 1);
		if (size > 1024 * 1024) {
			CHECK(harness.internal_flush_count(scope.device) > flushes_before);
		}
		if (!check_bytes(first.bytes, expected) || !check_bytes(second.bytes, expected)) {
			return;
		}
		REQUIRE_OR_RETURN(harness.drain(scope.device), "The device drained its pending work.");
		CHECK(first.calls == 1);
		CHECK(second.calls == 1);
	}
}

void run_texture_regression() {
	REQUIRE_OR_RETURN(harness.create_local != nullptr, "The fixture installed the harness.");
	REQUIRE_OR_RETURN(harness.drain != nullptr, "The fixture installed the harness.");
	REQUIRE_OR_RETURN(harness.destroy_local != nullptr, "The fixture installed the harness.");
	REQUIRE_OR_RETURN(harness.internal_flush_count != nullptr, "The fixture installed the harness.");
	struct Shape { uint32_t width; uint32_t height; uint32_t mips; };
	const Shape shapes[] = { { 1024, 512, 1 }, { 1, 8, 4 }, { 8, 1, 4 }, { 3, 9, 4 } };
	for (const Shape &shape : shapes) {
		INFO("width/height/mips: ", shape.width, "/", shape.height, "/", shape.mips);
		Capture capture;
		DeviceScope scope;
		REQUIRE_OR_RETURN(scope.device != nullptr, "The device was created.");
		RenderingDevice::TextureFormat format;
		format.format = RenderingDevice::DATA_FORMAT_R8G8B8A8_UNORM;
		format.width = shape.width;
		format.height = shape.height;
		format.mipmaps = shape.mips;
		format.usage_bits = RenderingDevice::TEXTURE_USAGE_SAMPLING_BIT | RenderingDevice::TEXTURE_USAGE_CAN_COPY_FROM_BIT | RenderingDevice::TEXTURE_USAGE_CAN_COPY_TO_BIT;
		uint32_t bytes = 0;
		for (uint32_t mip = 0; mip < shape.mips; mip++) {
			bytes += MAX(1u, shape.width >> mip) * MAX(1u, shape.height >> mip) * 4;
		}
		Vector<uint8_t> expected = pattern(bytes, 89);
		Vector<Vector<uint8_t>> layers;
		layers.push_back(expected);
		RID texture = scope.device->texture_create(format, RenderingDevice::TextureView(), layers);
		REQUIRE_OR_RETURN(texture.is_valid(), "The texture was created.");
		// Frees the texture before scope destroys the device, also when a REQUIRE_OR_RETURN below ends the case.
		TestScopeExit free_texture([&scope, texture] { scope.device->free_rid(texture); });
		Vector<uint8_t> synchronous = scope.device->texture_get_data(texture, 0);
		REQUIRE_OR_RETURN(synchronous == expected, "The synchronous read matches.");
		const uint32_t flushes_before = harness.internal_flush_count(scope.device);
		CHECK(scope.device->texture_get_data_async(texture, 0, callable_mp(&capture, &Capture::receive)) == OK);
		REQUIRE_OR_RETURN(harness.drain(scope.device), "The device drained its pending work.");
		CHECK(capture.calls == 1);
		if (bytes > 1024 * 1024) {
			CHECK(harness.internal_flush_count(scope.device) > flushes_before);
		}
		if (!check_bytes(capture.bytes, expected)) {
			return;
		}
		REQUIRE_OR_RETURN(harness.drain(scope.device), "The device drained its pending work.");
		CHECK(capture.calls == 1);
	}
}

void run_shutdown_regression() {
	REQUIRE_OR_RETURN(harness.shutdown_pending_save != nullptr, "The fixture installed the harness.");
	const uint32_t observed = harness.shutdown_pending_save();
	CHECK((observed & WORKER_GATED_BEFORE_MUTEX) != 0);
	CHECK((observed & CLOSE_REACHED_PENDING_WAIT) != 0);
	CHECK((observed & WORKER_COMPLETED) != 0);
	CHECK((observed & CLOSE_COMPLETED) != 0);
	CHECK((observed & DRIVER_DESTROYED_AFTER_WORKER) != 0);
	CHECK((observed & CACHE_BYTES_MATCH) != 0);
}

} // namespace TestRenderingDeviceWave1
