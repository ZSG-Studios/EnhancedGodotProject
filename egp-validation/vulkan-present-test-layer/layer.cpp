/**************************************************************************/
/*  layer.cpp                                                             */
/**************************************************************************/
/* EGP test-only Vulkan layer VK_LAYER_EGP_present_test.                  */
/*                                                                        */
/* Used by the present gates only: an implicit layer found through       */
/* VK_ADD_IMPLICIT_LAYER_PATH and switched on by its own variable         */
/* EGP_VK_PRESENT_TEST_LAYER=1 (manifest enable_environment). Mode by     */
/* EGP_VK_PRESENT_TEST ("observe" unless it is exactly "fail"):          */
/*   fail     every vkQueuePresentKHR is passed to the driver (so the     */
/*            images are given back) and then reported to the engine as   */
/*            failed with EGP_VK_PRESENT_TEST_RESULT (default -5), in the  */
/*            call's result and in every per-swapchain result.            */
/*   observe  presents are untouched; each vkCreateSwapchainKHR is        */
/*            reported with its size.                                     */
/* Both modes report each swap chain creation; fail mode also reports its */
/* first failed present. Lines start with EGP_VK_PRESENT_TEST and go to   */
/* stderr.                                                                */
/**************************************************************************/

// The layer defines vkGetInstanceProcAddr and vkGetDeviceProcAddr itself.
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>

#include <vulkan/vk_layer.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <unordered_map>

// The three loader entry points are the only names with external linkage; build.py
// exports them by name on Windows (/EXPORT), and Linux exports them by default.
#define EGP_LAYER_EXPORT extern "C"

namespace {

enum class Mode {
	FAIL,
	OBSERVE,
};

struct InstanceData {
	PFN_vkGetInstanceProcAddr next_gipa = nullptr;
	PFN_vkDestroyInstance destroy_instance = nullptr;
};

struct DeviceData {
	PFN_vkGetDeviceProcAddr next_gdpa = nullptr;
	PFN_vkDestroyDevice destroy_device = nullptr;
	PFN_vkQueuePresentKHR queue_present = nullptr;
	PFN_vkCreateSwapchainKHR create_swapchain = nullptr;
};

std::mutex data_mutex;
std::unordered_map<void *, InstanceData> instances;
std::unordered_map<void *, DeviceData> devices;
unsigned swapchains_created = 0;
bool reported_failure = false;

// Every dispatchable handle starts with the loader's dispatch table pointer;
// a device and its queues share it.
template <typename T>
void *dispatch_key(T p_handle) {
	return *reinterpret_cast<void **>(p_handle);
}

// Copies an environment variable into r_value; false when it is not set. Every variable the layer
// reads goes through here. MSVC's CRT marks getenv unsafe, so Windows uses _dupenv_s.
bool read_variable(const char *p_name, char *r_value, size_t p_size) {
	r_value[0] = '\0';
#if defined(_WIN32)
	char *buffer = nullptr;
	size_t length = 0;
	if (_dupenv_s(&buffer, &length, p_name) != 0 || buffer == nullptr) {
		std::free(buffer);
		return false;
	}
	std::snprintf(r_value, p_size, "%s", buffer);
	std::free(buffer);
	return true;
#else
	const char *value = std::getenv(p_name);
	if (value == nullptr) {
		return false;
	}
	std::snprintf(r_value, p_size, "%s", value);
	return true;
#endif
}

Mode mode() {
	char value[16];
	return (read_variable("EGP_VK_PRESENT_TEST", value, sizeof(value)) && std::strcmp(value, "fail") == 0) ? Mode::FAIL : Mode::OBSERVE;
}

VkResult failure_result() {
	char value[32];
	if (!read_variable("EGP_VK_PRESENT_TEST_RESULT", value, sizeof(value)) || value[0] == '\0') {
		return VK_ERROR_MEMORY_MAP_FAILED; // -5, the result Windows lavapipe gives without its DIBITS switch.
	}
	const long result = std::strtol(value, nullptr, 10);
	// Only an error result makes sense here; anything else keeps the default.
	return result < 0 ? static_cast<VkResult>(result) : VK_ERROR_MEMORY_MAP_FAILED;
}

void report(const char *p_line) {
	std::fprintf(stderr, "EGP_VK_PRESENT_TEST %s\n", p_line);
	std::fflush(stderr);
}

template <typename T>
const T *find_chain_info(const void *p_next, VkStructureType p_type) {
	const T *info = static_cast<const T *>(p_next);
	while (info != nullptr && !(info->sType == p_type && info->function == VK_LAYER_LINK_INFO)) {
		info = static_cast<const T *>(info->pNext);
	}
	return info;
}

VKAPI_ATTR VkResult VKAPI_CALL CreateInstance(const VkInstanceCreateInfo *p_create_info, const VkAllocationCallbacks *p_allocator, VkInstance *r_instance) {
	VkLayerInstanceCreateInfo *link = const_cast<VkLayerInstanceCreateInfo *>(
			find_chain_info<VkLayerInstanceCreateInfo>(p_create_info->pNext, VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO));
	if (link == nullptr || link->u.pLayerInfo == nullptr) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	PFN_vkGetInstanceProcAddr next_gipa = link->u.pLayerInfo->pfnNextGetInstanceProcAddr;
	link->u.pLayerInfo = link->u.pLayerInfo->pNext;
	PFN_vkCreateInstance next_create = reinterpret_cast<PFN_vkCreateInstance>(next_gipa(VK_NULL_HANDLE, "vkCreateInstance"));
	if (next_create == nullptr) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	const VkResult result = next_create(p_create_info, p_allocator, r_instance);
	if (result != VK_SUCCESS) {
		return result;
	}
	InstanceData data;
	data.next_gipa = next_gipa;
	data.destroy_instance = reinterpret_cast<PFN_vkDestroyInstance>(next_gipa(*r_instance, "vkDestroyInstance"));
	std::lock_guard<std::mutex> lock(data_mutex);
	instances[dispatch_key(*r_instance)] = data;
	return VK_SUCCESS;
}

VKAPI_ATTR void VKAPI_CALL DestroyInstance(VkInstance p_instance, const VkAllocationCallbacks *p_allocator) {
	PFN_vkDestroyInstance destroy = nullptr;
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		auto found = instances.find(dispatch_key(p_instance));
		if (found == instances.end()) {
			return;
		}
		destroy = found->second.destroy_instance;
		instances.erase(found);
	}
	if (destroy != nullptr) {
		destroy(p_instance, p_allocator);
	}
}

VKAPI_ATTR VkResult VKAPI_CALL CreateDevice(VkPhysicalDevice p_physical_device, const VkDeviceCreateInfo *p_create_info, const VkAllocationCallbacks *p_allocator, VkDevice *r_device) {
	VkLayerDeviceCreateInfo *link = const_cast<VkLayerDeviceCreateInfo *>(
			find_chain_info<VkLayerDeviceCreateInfo>(p_create_info->pNext, VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO));
	if (link == nullptr || link->u.pLayerInfo == nullptr) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	PFN_vkGetInstanceProcAddr next_gipa = link->u.pLayerInfo->pfnNextGetInstanceProcAddr;
	PFN_vkGetDeviceProcAddr next_gdpa = link->u.pLayerInfo->pfnNextGetDeviceProcAddr;
	link->u.pLayerInfo = link->u.pLayerInfo->pNext;
	PFN_vkCreateDevice next_create = reinterpret_cast<PFN_vkCreateDevice>(next_gipa(VK_NULL_HANDLE, "vkCreateDevice"));
	if (next_create == nullptr) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	const VkResult result = next_create(p_physical_device, p_create_info, p_allocator, r_device);
	if (result != VK_SUCCESS) {
		return result;
	}
	DeviceData data;
	data.next_gdpa = next_gdpa;
	data.destroy_device = reinterpret_cast<PFN_vkDestroyDevice>(next_gdpa(*r_device, "vkDestroyDevice"));
	data.queue_present = reinterpret_cast<PFN_vkQueuePresentKHR>(next_gdpa(*r_device, "vkQueuePresentKHR"));
	data.create_swapchain = reinterpret_cast<PFN_vkCreateSwapchainKHR>(next_gdpa(*r_device, "vkCreateSwapchainKHR"));
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		devices[dispatch_key(*r_device)] = data;
	}
	char line[96];
	std::snprintf(line, sizeof(line), "device mode=%s result=%d", mode() == Mode::FAIL ? "fail" : "observe",
			mode() == Mode::FAIL ? static_cast<int>(failure_result()) : 0);
	report(line);
	return VK_SUCCESS;
}

VKAPI_ATTR void VKAPI_CALL DestroyDevice(VkDevice p_device, const VkAllocationCallbacks *p_allocator) {
	PFN_vkDestroyDevice destroy = nullptr;
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		auto found = devices.find(dispatch_key(p_device));
		if (found == devices.end()) {
			return;
		}
		destroy = found->second.destroy_device;
		devices.erase(found);
	}
	if (destroy != nullptr) {
		destroy(p_device, p_allocator);
	}
}

VKAPI_ATTR VkResult VKAPI_CALL CreateSwapchainKHR(VkDevice p_device, const VkSwapchainCreateInfoKHR *p_create_info, const VkAllocationCallbacks *p_allocator, VkSwapchainKHR *r_swapchain) {
	PFN_vkCreateSwapchainKHR create = nullptr;
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		auto found = devices.find(dispatch_key(p_device));
		if (found != devices.end()) {
			create = found->second.create_swapchain;
		}
	}
	if (create == nullptr) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	const VkResult result = create(p_device, p_create_info, p_allocator, r_swapchain);
	unsigned number = 0;
	if (result == VK_SUCCESS) {
		std::lock_guard<std::mutex> lock(data_mutex);
		number = ++swapchains_created;
	}
	char line[128];
	std::snprintf(line, sizeof(line), "swapchain created=%u extent=%ux%u result=%d replaces_old=%d", number,
			p_create_info->imageExtent.width, p_create_info->imageExtent.height, static_cast<int>(result),
			p_create_info->oldSwapchain != VK_NULL_HANDLE ? 1 : 0);
	report(line);
	return result;
}

VKAPI_ATTR VkResult VKAPI_CALL QueuePresentKHR(VkQueue p_queue, const VkPresentInfoKHR *p_present_info) {
	PFN_vkQueuePresentKHR present = nullptr;
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		auto found = devices.find(dispatch_key(p_queue));
		if (found != devices.end()) {
			present = found->second.queue_present;
		}
	}
	if (present == nullptr) {
		return VK_ERROR_DEVICE_LOST;
	}
	const VkResult result = present(p_queue, p_present_info);
	if (mode() == Mode::OBSERVE) {
		return result;
	}
	// The driver has taken the images back; the engine is told the present failed.
	const VkResult failure = failure_result();
	if (p_present_info->pResults != nullptr) {
		for (uint32_t i = 0; i < p_present_info->swapchainCount; i++) {
			p_present_info->pResults[i] = failure;
		}
	}
	bool first = false;
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		first = !reported_failure;
		reported_failure = true;
	}
	if (first) {
		char line[96];
		std::snprintf(line, sizeof(line), "present failed result=%d driver_result=%d", static_cast<int>(failure), static_cast<int>(result));
		report(line);
	}
	return failure;
}

PFN_vkVoidFunction device_function(const char *p_name) {
	if (std::strcmp(p_name, "vkGetDeviceProcAddr") == 0) {
		return nullptr; // Answered by the exported function itself, below.
	}
	if (std::strcmp(p_name, "vkDestroyDevice") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&DestroyDevice);
	}
	if (std::strcmp(p_name, "vkQueuePresentKHR") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&QueuePresentKHR);
	}
	if (std::strcmp(p_name, "vkCreateSwapchainKHR") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&CreateSwapchainKHR);
	}
	return nullptr;
}

} // namespace

EGP_LAYER_EXPORT VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice p_device, const char *p_name);

EGP_LAYER_EXPORT VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance p_instance, const char *p_name) {
	if (std::strcmp(p_name, "vkGetInstanceProcAddr") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&vkGetInstanceProcAddr);
	}
	if (std::strcmp(p_name, "vkGetDeviceProcAddr") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&vkGetDeviceProcAddr);
	}
	if (std::strcmp(p_name, "vkCreateInstance") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&CreateInstance);
	}
	if (std::strcmp(p_name, "vkDestroyInstance") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&DestroyInstance);
	}
	if (std::strcmp(p_name, "vkCreateDevice") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&CreateDevice);
	}
	if (PFN_vkVoidFunction function = device_function(p_name)) {
		return function;
	}
	if (p_instance == VK_NULL_HANDLE) {
		return nullptr;
	}
	PFN_vkGetInstanceProcAddr next = nullptr;
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		auto found = instances.find(dispatch_key(p_instance));
		if (found != instances.end()) {
			next = found->second.next_gipa;
		}
	}
	return next != nullptr ? next(p_instance, p_name) : nullptr;
}

EGP_LAYER_EXPORT VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice p_device, const char *p_name) {
	if (std::strcmp(p_name, "vkGetDeviceProcAddr") == 0) {
		return reinterpret_cast<PFN_vkVoidFunction>(&vkGetDeviceProcAddr);
	}
	if (PFN_vkVoidFunction function = device_function(p_name)) {
		return function;
	}
	PFN_vkGetDeviceProcAddr next = nullptr;
	{
		std::lock_guard<std::mutex> lock(data_mutex);
		auto found = devices.find(dispatch_key(p_device));
		if (found != devices.end()) {
			next = found->second.next_gdpa;
		}
	}
	return next != nullptr ? next(p_device, p_name) : nullptr;
}

EGP_LAYER_EXPORT VKAPI_ATTR VkResult VKAPI_CALL vkNegotiateLoaderLayerInterfaceVersion(VkNegotiateLayerInterface *p_version) {
	if (p_version == nullptr || p_version->sType != LAYER_NEGOTIATE_INTERFACE_STRUCT) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	if (p_version->loaderLayerInterfaceVersion > 2) {
		p_version->loaderLayerInterfaceVersion = 2;
	}
	if (p_version->loaderLayerInterfaceVersion < 2) {
		return VK_ERROR_INITIALIZATION_FAILED;
	}
	p_version->pfnGetInstanceProcAddr = &vkGetInstanceProcAddr;
	p_version->pfnGetDeviceProcAddr = &vkGetDeviceProcAddr;
	p_version->pfnGetPhysicalDeviceProcAddr = nullptr;
	return VK_SUCCESS;
}
