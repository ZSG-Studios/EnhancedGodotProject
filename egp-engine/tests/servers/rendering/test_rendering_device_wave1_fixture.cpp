/**************************************************************************/
/*  test_rendering_device_wave1_fixture.cpp                                        */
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
#include "tests/test_utils.h"
#include "core/io/file_access.h"
#include "core/object/callable_mp.h"
#include "core/io/dir_access.h"
#include "core/os/os.h"
#include "servers/rendering/rendering_device.h"
#ifdef VULKAN_ENABLED
#include "drivers/vulkan/rendering_context_driver_vulkan.h"
#include <atomic>
#include <cstdio>
#include <chrono>
#include <condition_variable>
#include <mutex>

TEST_FORCE_LINK(test_rendering_device_wave1_fixture)
namespace TestRenderingDeviceWave1 {
void install_harness(RenderingDevice *(*)(uint32_t, uint32_t), bool (*)(RenderingDevice *), void (*)(RenderingDevice *), uint32_t (*)(), uint32_t (*)(RenderingDevice *));
void run_buffer_regression();
void run_texture_regression();
void run_shutdown_regression();

struct SaveGate {
 std::mutex mutex;
 std::condition_variable ready;
 bool enabled = false;
 bool entered = false;
 bool released = false;
 bool timed_out = false;
 std::atomic<uint32_t> observed{0};
 String path;
 Vector<uint8_t> expected;
};
class Context : public RenderingContextDriverVulkan {
public:
 SaveGate *gate = nullptr;
 void driver_free(RenderingDeviceDriver *p_driver) override {
  if (gate && (gate->observed.load() & 2u)) {
   // Called by the real RD finalize only after pending save completion.
   const Vector<uint8_t> actual = FileAccess::get_file_as_bytes(gate->path);
   if (!actual.is_empty() && actual == gate->expected) gate->observed.fetch_or(4u | 16u | 32u);
  }
  RenderingContextDriverVulkan::driver_free(p_driver);
 }
};
static Context *context = nullptr;
static RenderingDevice *create(uint32_t p_max, uint32_t p_block) {
 RenderingDevice *rd = memnew(RenderingDevice);
 rd->test_set_staging_buffer_limits(p_max, p_block);
 if (rd->initialize(context) != OK) { memdelete(rd); return nullptr; }
 return rd;
}
static bool drain(RenderingDevice *p_rd) {
 for (int i = 0; i < 16; i++) {
  p_rd->submit();
  p_rd->sync();
  if (p_rd->test_pending_download_count() == 0) return true;
 }
 return false;
}
static void destroy(RenderingDevice *p_rd) { memdelete(p_rd); }
static uint32_t flushes(RenderingDevice *p_rd) { return p_rd->test_internal_flush_count(); }
static void before_lock(void *p_data) {
 SaveGate &gate = *static_cast<SaveGate *>(p_data);
 std::unique_lock<std::mutex> lock(gate.mutex);
 if (!gate.enabled) return;
 gate.entered = true;
 gate.observed.fetch_or(1u);
 print_line("EGP_WAVE1_WORKER_GATED_BEFORE_MUTEX"); fflush(stdout);
 gate.ready.notify_all();
 if (!gate.ready.wait_for(lock, std::chrono::seconds(10), [&] { return gate.released; })) gate.timed_out = true;
}
static void before_wait(void *p_data) {
 SaveGate &gate = *static_cast<SaveGate *>(p_data);
 std::lock_guard<std::mutex> lock(gate.mutex);
 if (!gate.enabled) return;
 gate.observed.fetch_or(2u);
 print_line("EGP_WAVE1_CLOSE_REACHED_PENDING_WAIT"); fflush(stdout);
 gate.released = true;
 gate.ready.notify_all();
}
static uint32_t shutdown() {
 SaveGate gate;
 gate.path = TestUtils::get_temp_path("wave1-cache.bin");
 context->gate = &gate;
 RenderingDevice *rd = create(1024 * 1024, 256 * 1024);
 if (!rd) { context->gate = nullptr; return 0; }
 if (rd->test_enable_pipeline_cache(gate.path, before_lock, before_wait, &gate) != OK) {
  destroy(rd); context->gate = nullptr; return 0;
 }
 // First perform a completed real save, retaining its exact driver-produced bytes.
 if (rd->test_schedule_pipeline_cache_save() != OK) { destroy(rd); context->gate = nullptr; return 0; }
 const uint64_t baseline_deadline = OS::get_singleton()->get_ticks_msec() + 10000;
 while (!rd->test_pipeline_cache_save_completed() && OS::get_singleton()->get_ticks_msec() < baseline_deadline) {
  OS::get_singleton()->delay_usec(1000);
 }
 if (!rd->test_pipeline_cache_save_completed()) {
  print_line("EGP_WAVE1_BASELINE_TIMEOUT_SETUP_FAILURE");
  destroy(rd); context->gate = nullptr; return 0;
 }
 print_line("EGP_WAVE1_BASELINE_TASK_COMPLETED"); fflush(stdout);
 rd->update_pipeline_cache(true);
 gate.expected = FileAccess::get_file_as_bytes(gate.path);
 // Use a fresh device for the gated phase on both predecessor and successor.
 // The original implementation does not reap already-completed cache tasks.
 destroy(rd);
 rd = create(1024 * 1024, 256 * 1024);
 if (!rd) { context->gate = nullptr; return 0; }
 if (rd->test_enable_pipeline_cache(gate.path, before_lock, before_wait, &gate) != OK) {
  destroy(rd); context->gate = nullptr; return 0;
 }
 if (gate.expected.is_empty() || DirAccess::remove_absolute(gate.path) != OK || FileAccess::exists(gate.path)) {
  destroy(rd); context->gate = nullptr; return 0;
 }
 { std::lock_guard<std::mutex> lock(gate.mutex); gate.enabled = true; }
 if (rd->test_schedule_pipeline_cache_save() != OK) { destroy(rd); context->gate = nullptr; return 0; }
 {
  std::unique_lock<std::mutex> lock(gate.mutex);
  if (!gate.ready.wait_for(lock, std::chrono::seconds(10), [&] { return gate.entered; })) {
   gate.timed_out = true; gate.released = true; gate.ready.notify_all();
  }
 }
 // Destructor runs production finalize and the actual cache close/task wait.
 destroy(rd);
 gate.observed.fetch_or(8u);
 context->gate = nullptr;
 return gate.timed_out ? 0 : gate.observed.load();
}
static const char *device_type_name(RenderingContextDriver::DeviceType p_type) {
 switch (p_type) {
  case RenderingContextDriver::DEVICE_TYPE_INTEGRATED_GPU: return "integrated GPU";
  case RenderingContextDriver::DEVICE_TYPE_DISCRETE_GPU: return "discrete GPU";
  case RenderingContextDriver::DEVICE_TYPE_VIRTUAL_GPU: return "virtual GPU";
  case RenderingContextDriver::DEVICE_TYPE_CPU: return "CPU";
  default: return "other";
 }
}
// A failed check returns from the constructor before the harness is installed, and leaves ready false: each case
// checks ready before it uses the context or the harness (REQUIRE alone does not stop a case in this build).
struct Fixture {
 Context real_context;
 bool ready = false;
 Fixture() {
  // Software Vulkan (lavapipe) is the default. EGP_TEST_PHYSICAL_VULKAN=1 asks for a real GPU instead, which only
  // a workstation run provides. EGP_TEST_SOFTWARE_VULKAN=1 states the default explicitly. Setting both is an error,
  // and a device that contradicts the mode fails the case: the mode never switches silently.
  const bool software_set = OS::get_singleton()->get_environment("EGP_TEST_SOFTWARE_VULKAN") == "1";
  const bool physical = OS::get_singleton()->get_environment("EGP_TEST_PHYSICAL_VULKAN") == "1";
  REQUIRE_OR_RETURN(!(software_set && physical), "EGP_TEST_SOFTWARE_VULKAN and EGP_TEST_PHYSICAL_VULKAN are both set to 1.");
  const bool software = !physical;
  // The test environment registers the Vulkan driver (for lavapipe, VK_DRIVER_FILES naming its ICD manifest, when the
  // loader's default search does not find it).
  REQUIRE_OR_RETURN(real_context.initialize() == OK, "The Vulkan context did not initialize: is a Vulkan driver registered for this process?");
  REQUIRE_OR_RETURN(real_context.device_get_count() > 0, "Vulkan found no device: is a Vulkan driver registered for this process?");
  // Check the device a RenderingDevice actually picks, not device 0: RenderingDevice::initialize() takes the
  // highest-scored device (a discrete GPU over an integrated one over a CPU), so with lavapipe next to a GPU, device 0
  // says nothing about where the cases run. A probe device is made here and destroyed before any check.
  context = &real_context;
  RenderingDevice *probe = create(1024 * 1024, 256 * 1024);
  REQUIRE_OR_RETURN(probe != nullptr, "No RenderingDevice could be created on this Vulkan context.");
  const RenderingContextDriver::DeviceType type = static_cast<RenderingContextDriver::DeviceType>(probe->get_device_type());
  const String device_name = probe->get_device_name();
  destroy(probe);
  const String found = vformat("the RenderingDevice picked \"%s\", type %s.", device_name, device_type_name(type));
  if (software) {
   REQUIRE_OR_RETURN(type == RenderingContextDriver::DEVICE_TYPE_CPU, "Software Vulkan mode needs a CPU device (lavapipe), but " + found);
  } else {
   REQUIRE_OR_RETURN((type == RenderingContextDriver::DEVICE_TYPE_DISCRETE_GPU || type == RenderingContextDriver::DEVICE_TYPE_INTEGRATED_GPU),
     "EGP_TEST_PHYSICAL_VULKAN=1 needs a GPU device, but " + found);
  }
  // The device type above proves which driver was picked. VK_DRIVER_FILES, when set, records how the driver was pinned.
  const String driver_files = OS::get_singleton()->get_environment("VK_DRIVER_FILES");
  print_line(String("EGP_WAVE1_VK_DRIVER_FILES ") + (driver_files.is_empty() ? String("<unset>") : driver_files));
  print_line(String(software ? "EGP_WAVE1_SOFTWARE_VULKAN device=" : "EGP_WAVE1_PHYSICAL_VULKAN device=") + device_name);
  install_harness(create, drain, destroy, shutdown, flushes);
  ready = true;
 }
 // Also right when ready is false: the harness was then never installed, the context pointer (set before the probe)
 // is cleared, and the Vulkan context driver's destructor skips what initialize() did not create.
 ~Fixture() { install_harness(nullptr, nullptr, nullptr, nullptr, nullptr); context = nullptr; }
};
// Size zero retains the public whole-buffer sentinel; it is not a tail request.
struct RangeDevice {
 RenderingDevice *rd = create(1024 * 1024, 256 * 1024);
 ~RangeDevice() { if (rd) destroy(rd); }
};
struct ExpectedRangeError {
 bool previous = CoreGlobals::print_error_enabled;
 ExpectedRangeError() { CoreGlobals::print_error_enabled = false; }
 ~ExpectedRangeError() { CoreGlobals::print_error_enabled = previous; }
};
class RangeCapture : public Object {
 GDCLASS(RangeCapture, Object);
public:
 uint32_t calls = 0;
 PackedByteArray bytes;
 void receive(PackedByteArray p_data) { calls++; bytes = p_data; }
};
static Vector<uint8_t> range_pattern() {
 Vector<uint8_t> bytes; bytes.resize(64);
 for (int i = 0; i < 64; i++) bytes.write[i] = i + 1;
 return bytes;
}
struct BadRange { uint32_t offset; uint32_t size; };
static const BadRange bad_ranges[] = {{0xfffffff0u,32}, {65,0}, {64,1}, {0,65}, {16,0}, {0xffffffffu,2}};
TEST_CASE("[RenderingDeviceWave1] Real Vulkan synchronous buffer range rejection") {
 Fixture fixture; REQUIRE_OR_RETURN(fixture.ready, "The Vulkan fixture is ready.");
 RangeDevice device; REQUIRE_OR_RETURN(device.rd != nullptr, "The device was created.");
 const Vector<uint8_t> expected = range_pattern(); RID buffer = device.rd->storage_buffer_create(64, expected); REQUIRE_OR_RETURN(buffer.is_valid(), "The buffer was created.");
 // Frees the buffer before device is destroyed, also when a REQUIRE_OR_RETURN below ends the case.
 TestScopeExit free_buffer([&device, buffer] { device.rd->free_rid(buffer); });
 for (const BadRange &range : bad_ranges) {
  INFO("offset/size ", range.offset, "/", range.size);
  Vector<uint8_t> actual;
  { ExpectedRangeError error; actual = device.rd->buffer_get_data(buffer, range.offset, range.size); }
  CHECK(actual.is_empty()); CHECK(device.rd->test_pending_download_count() == 0);
 }
 CHECK(device.rd->buffer_get_data(buffer, 0, 0) == expected);
 CHECK(device.rd->buffer_get_data(buffer, 0, 64) == expected);
 Vector<uint8_t> tail = device.rd->buffer_get_data(buffer, 16, 48); REQUIRE_OR_RETURN(tail.size() == 48, "The read returned the requested bytes.");
 for (int i = 0; i < tail.size(); i++) CHECK(tail[i] == expected[i + 16]);
 Vector<uint8_t> last = device.rd->buffer_get_data(buffer, 63, 1); REQUIRE_OR_RETURN(last.size() == 1, "The read returned one byte."); CHECK(last[0] == expected[63]);
}
TEST_CASE("[RenderingDeviceWave1] Real Vulkan asynchronous buffer range rejection") {
 Fixture fixture; REQUIRE_OR_RETURN(fixture.ready, "The Vulkan fixture is ready.");
 RangeDevice device; REQUIRE_OR_RETURN(device.rd != nullptr, "The device was created.");
 const Vector<uint8_t> expected = range_pattern(); RID buffer = device.rd->storage_buffer_create(64, expected); REQUIRE_OR_RETURN(buffer.is_valid(), "The buffer was created.");
 // Frees the buffer before device is destroyed, also when a REQUIRE_OR_RETURN below ends the case.
 TestScopeExit free_buffer([&device, buffer] { device.rd->free_rid(buffer); });
 RangeCapture rejected;
 for (const BadRange &range : bad_ranges) {
  INFO("offset/size ", range.offset, "/", range.size);
  Error result;
  { ExpectedRangeError error; result = device.rd->buffer_get_data_async(buffer, callable_mp(&rejected, &RangeCapture::receive), range.offset, range.size); }
  CHECK(result == ERR_INVALID_PARAMETER); CHECK(device.rd->test_pending_download_count() == 0); CHECK(rejected.calls == 0);
 }
 REQUIRE_OR_RETURN(drain(device.rd), "The device drained its pending work."); CHECK(rejected.calls == 0);
 const BadRange good_ranges[] = {{0,0},{0,64},{16,48},{63,1}};
 for (const BadRange &range : good_ranges) {
  RangeCapture captured;
  REQUIRE_OR_RETURN(device.rd->buffer_get_data_async(buffer, callable_mp(&captured, &RangeCapture::receive), range.offset, range.size) == OK, "The asynchronous read was queued.");
  REQUIRE_OR_RETURN(drain(device.rd), "The device drained its pending work."); CHECK(captured.calls == 1);
  const uint32_t size = range.size ? range.size : 64;
  REQUIRE_OR_RETURN(captured.bytes.size() == size, "The callback received the requested bytes.");
  for (uint32_t i = 0; i < size; i++) CHECK(captured.bytes[i] == expected[range.offset + i]);
  REQUIRE_OR_RETURN(drain(device.rd), "The device drained its pending work."); CHECK(captured.calls == 1);
 }
}

TEST_CASE("[RenderingDeviceWave1] Real Vulkan async buffer staging") { Fixture fixture; REQUIRE_OR_RETURN(fixture.ready, "The Vulkan fixture is ready."); run_buffer_regression(); }
TEST_CASE("[RenderingDeviceWave1] Real Vulkan async texture mip staging") { Fixture fixture; REQUIRE_OR_RETURN(fixture.ready, "The Vulkan fixture is ready."); run_texture_regression(); }
TEST_CASE("[RenderingDeviceWave1] Real Vulkan pending pipeline-cache shutdown") { Fixture fixture; REQUIRE_OR_RETURN(fixture.ready, "The Vulkan fixture is ready."); run_shutdown_regression(); }
} // namespace TestRenderingDeviceWave1
#else
TEST_FORCE_LINK(test_rendering_device_wave1_fixture)
#endif
