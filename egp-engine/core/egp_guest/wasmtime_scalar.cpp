// Link this translation unit ONLY into the separately admitted private worker.
#ifndef EGP_PRIVATE_GUEST_WORKER
#error "WasmtimeScalar requires the private guest worker build"
#endif
#include "wasmtime_scalar.h"
#include <wasmtime.h>
#include <cstring>
#include <new>
#if WASMTIME_VERSION_MAJOR != 52 || WASMTIME_VERSION_MINOR != 0 || WASMTIME_VERSION_PATCH != 1
#error "WasmtimeScalar requires the reviewed Wasmtime 52.0.1 headers"
#endif

namespace egp::guest {
using Status = WasmtimeScalar::Status;
struct WasmtimeScalar::Impl {
    wasm_engine_t *engine = nullptr;
    wasmtime_module_t *module = nullptr;
    wasmtime_store_t *store = nullptr;
    wasmtime_context_t *context = nullptr;
    wasmtime_instance_t instance{};
    wasmtime_memory_t memory{};
    wasmtime_func_t buffer{}, exchange{};
    bool first = true;
    ~Impl() {
        if (store) wasmtime_store_delete(store);
        if (module) wasmtime_module_delete(module);
        if (engine) wasm_engine_delete(engine);
    }
    Status call(const wasmtime_func_t &function, const wasmtime_val_t *args,
                std::size_t count, wasmtime_val_t &result) {
        wasm_trap_t *trap = nullptr;
        auto *error = wasmtime_func_call(context, &function, args, count, &result, 1, &trap);
        const bool trapped = trap != nullptr, failed = error != nullptr;
        if (error) wasmtime_error_delete(error);
        if (trap) wasm_trap_delete(trap);
        if (trapped) return Status::trapped;
        if (failed) return Status::call_failed;
        return result.kind == WASMTIME_I32 ? Status::ok : Status::invalid_export;
    }
    bool function(const char *name, std::size_t nargs, wasmtime_func_t &out) {
        wasmtime_extern_t item{};
        if (!wasmtime_instance_export_get(context, &instance, name, std::strlen(name), &item)) return false;
        const bool is_function = item.kind == WASMTIME_EXTERN_FUNC;
        if (is_function) out = item.of.func;
        wasmtime_extern_delete(&item);
        if (!is_function) return false;
        auto *type = wasmtime_func_type(context, &out);
        if (!type) return false;
        const auto *params = wasm_functype_params(type);
        const auto *results = wasm_functype_results(type);
        bool valid = params->size == nargs && results->size == 1;
        for (std::size_t i = 0; valid && i < params->size; ++i)
            valid = wasm_valtype_kind(params->data[i]) == WASM_I32;
        if (valid) valid = wasm_valtype_kind(results->data[0]) == WASM_I32;
        wasm_functype_delete(type);
        return valid;
    }
};
WasmtimeScalar::WasmtimeScalar() noexcept = default;
WasmtimeScalar::~WasmtimeScalar() { close(); }
void WasmtimeScalar::close() noexcept {
    std::lock_guard<std::mutex> lock(lifetime_);
    delete impl_; impl_ = nullptr;
}
void WasmtimeScalar::increment_epoch() noexcept {
    std::lock_guard<std::mutex> lock(lifetime_);
    if (impl_ && impl_->engine) wasmtime_engine_increment_epoch(impl_->engine);
}
Status WasmtimeScalar::open(const std::uint8_t *bytes, std::size_t size) {
    close();
    if (!bytes || !size || size > 16u * 1024u * 1024u) return Status::invalid_input;
    impl_ = new (std::nothrow) Impl;
    if (!impl_) return Status::unavailable;
    auto fail = [this](Status status) { close(); return status; };
    auto *config = wasm_config_new();
    if (!config) return fail(Status::unavailable);
    wasmtime_config_consume_fuel_set(config, true);
    wasmtime_config_epoch_interruption_set(config, true);
    impl_->engine = wasm_engine_new_with_config(config); // consumes config
    if (!impl_->engine) return fail(Status::unavailable);
    auto *error = wasmtime_module_new(impl_->engine, bytes, size, &impl_->module);
    if (error) { wasmtime_error_delete(error); return fail(Status::compile_failed); }
    if (!impl_->module) return fail(Status::compile_failed);
    wasm_importtype_vec_t imports{};
    wasmtime_module_imports(impl_->module, &imports);
    const bool import_free = imports.size == 0;
    wasm_importtype_vec_delete(&imports);
    if (!import_free) return fail(Status::forbidden_import);
    impl_->store = wasmtime_store_new(impl_->engine, nullptr, nullptr);
    if (!impl_->store) return fail(Status::unavailable);
    impl_->context = wasmtime_store_context(impl_->store);
    // Fixed first-reference ceilings: 64 KiB, 65536 table entries, one instance/table/memory.
    wasmtime_store_limiter(impl_->store, 65536, 65536, 1, 1, 1);
    error = wasmtime_context_set_fuel(impl_->context, 100000000);
    if (error) { wasmtime_error_delete(error); return fail(Status::call_failed); }
    wasmtime_context_set_epoch_deadline(impl_->context, 100);
    wasm_trap_t *trap = nullptr;
    error = wasmtime_instance_new(impl_->context, impl_->module, nullptr, 0, &impl_->instance, &trap);
    const bool trapped = trap != nullptr, failed = error != nullptr;
    if (trap) wasm_trap_delete(trap);
    if (error) wasmtime_error_delete(error);
    if (trapped || failed) return fail(trapped ? Status::trapped : Status::instantiate_failed);
    if (!impl_->function("egp_buffer_v2", 0, impl_->buffer) ||
        !impl_->function("egp_exchange_v2", 1, impl_->exchange)) return fail(Status::invalid_export);
    wasmtime_extern_t memory{};
    if (!wasmtime_instance_export_get(impl_->context, &impl_->instance, "memory", 6, &memory))
        return fail(Status::invalid_export);
    const bool is_memory = memory.kind == WASMTIME_EXTERN_MEMORY;
    if (is_memory) impl_->memory = memory.of.memory;
    wasmtime_extern_delete(&memory);
    if (!is_memory) return fail(Status::invalid_export);
    auto *type = wasmtime_memory_type(impl_->context, &impl_->memory);
    if (!type) return fail(Status::invalid_memory);
    const bool memory64 = wasmtime_memorytype_is64(type);
    wasm_memorytype_delete(type);
    if (memory64 || wasmtime_memory_data_size(impl_->context, &impl_->memory) > 65536)
        return fail(Status::invalid_memory);
    return Status::ok;
}
Status WasmtimeScalar::exchange(const Record &request, Record &reply) {
    // Copy input before clearing output, permitting caller input/output aliasing.
    const Record input = request;
    reply.fill(0);
    if (!impl_) return Status::unavailable;
    auto fail = [this](Status status) { close(); return status; };
    auto *error = wasmtime_context_set_fuel(impl_->context, impl_->first ? 100000000 : 100000);
    if (error) { wasmtime_error_delete(error); return fail(Status::call_failed); }
    wasmtime_context_set_epoch_deadline(impl_->context, impl_->first ? 100 : 10);
    impl_->first = false;
    wasmtime_val_t result{};
    auto status = impl_->call(impl_->buffer, nullptr, 0, result);
    if (status != Status::ok) return fail(status);
    const auto offset = static_cast<std::uint32_t>(result.of.i32);
    auto in_range = [this, offset]() {
        const auto size = wasmtime_memory_data_size(impl_->context, &impl_->memory);
        return offset != 0 && size <= 65536 && offset <= size && size - offset >= 64;
    };
    if (!in_range()) return fail(Status::invalid_memory);
    std::memcpy(wasmtime_memory_data(impl_->context, &impl_->memory) + offset, input.data(), input.size());
    wasmtime_val_t arg{}; arg.kind = WASMTIME_I32; arg.of.i32 = 48;
    status = impl_->call(impl_->exchange, &arg, 1, result);
    if (status != Status::ok) return fail(status);
    if (result.of.i32 == 0) return Status::rejected;
    if (result.of.i32 != 48) return fail(Status::invalid_reply_size);
    // A call may grow memory; requery pointer and bounds before reading.
    if (!in_range()) return fail(Status::invalid_memory);
    std::memcpy(reply.data(), wasmtime_memory_data(impl_->context, &impl_->memory) + offset, reply.size());
    return Status::ok;
}
} // namespace egp::guest
