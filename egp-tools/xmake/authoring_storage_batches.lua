-- Inactive same-handle source-batch export. No target declarations, writes or tools.
-- Future owner may wire each returned on_config callback ONLY at on_config or later.
local primary_name, shared_name = "egp-world-authoring-storage", "egp-world"
local expected = {
    [primary_name] = {
        "egp-engine/core/egp_world/type_registry.cpp", "egp-engine/core/egp_world/sparse_tags.cpp",
        "egp-engine/core/egp_world/documents.cpp", "egp-engine/core/egp_world/document_history.cpp",
        "egp-engine/core/egp_world/field_migration.cpp", "egp-engine/core/egp_world/document_migration.cpp",
        "egp-validation/tests/native_world/authoring_storage.cpp",
        "egp-validation/tests/native_world/storage_workloads.cpp"},
    [shared_name] = {"egp-engine/core/egp_world/world.cpp", "egp-engine/core/egp_world/scheduler.cpp"}}

local function dense(values)
    assert(type(values) == "table", "Missing ordered batch")
    local count = #values
    for key in pairs(values) do
        assert(type(key) == "number" and key % 1 == 0 and key >= 1 and key <= count, "Sparse batch")
    end
    local actual = 0
    for _ in pairs(values) do actual = actual + 1 end
    assert(actual == count and count > 0 and count <= 8, "Unbounded or empty batch")
    return count
end

function create(context, primary, shared)
    assert(type(context) == "table" and context.enabled == true, "Explicit isolated export required")
    local id, platform, arch, mode = context.configuration_id, context.platform, context.arch, context.mode
    local source_root, output_root = context.source_root, context.output_root
    assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$"), "Missing configuration identity")
    assert((platform == "linux" and arch == "x86_64") or (platform == "windows" and arch == "x64"), "Unsupported platform")
    assert(mode == "debug" or mode == "release", "Missing mode")
    local function key(value)
        assert(type(value) == "string" and #value > 0 and #value <= 4096 and not value:find("%c"), "Malformed path")
        local normalized = value:gsub("\\", "/")
        return platform == "windows" and normalized:lower() or normalized
    end
    assert(path.is_absolute(source_root) and path.is_absolute(output_root), "Absolute roots required")
    local source_key, output_key = key(source_root), key(output_root)
    assert(source_key ~= output_key and not source_key:find(output_key .. "/", 1, true)
        and not output_key:find(source_key .. "/", 1, true)
        and ("/" .. output_key .. "/"):find("/.egp-data/", 1, true), "Invalid separate output scope")
    local handles = {[primary_name] = primary, [shared_name] = shared}
    assert(primary and shared and primary ~= shared and primary:name() == primary_name
        and shared:name() == shared_name, "Exact distinct handles required")
    local rows, seen_objects, seen_sources, products = {}, {}, {}, {}
    local open, busy, poisoned = true, false, false
    local function run(action)
        if busy then
            poisoned, open = true, false
            error("Reentrant export invalidated active attempt")
        end
        assert(open and not poisoned, "Closed or invalidated export")
        busy = true
        local ok, value = pcall(action)
        busy = false
        if not ok then open = false; error(value) end
        if poisoned then open = false; error("Reentrant export invalidated active attempt") end
        return value
    end
    local function absolute(raw, root)
        key(raw) -- validate before the supported xmake normalization
        local value = path.absolute(raw, source_root)
        local identity = key(value)
        local prefix = key(root) .. "/"
        assert(identity:sub(1, #prefix) == prefix, "Observed path outside declared root")
        return value, identity, identity:sub(#prefix + 1)
    end
    local function on_config(target)
        return run(function()
            local name = target:name()
            assert(handles[name] == target and not rows[name], "Stale, unknown or repeated configured handle")
            assert(target:plat() == platform and target:arch() == arch, "Target ABI drift")
            local config = import("core.project.config")
            assert(config.get("mode") == mode, "Configured mode drift")
            local kind = target:kind()
            assert(kind == (name == primary_name and "binary" or "static"), "Target kind drift")
            if name == primary_name then
                assert(target:dep(shared_name) == shared, "Shared dependency handle mismatch")
            end
            -- FIRST batch access: caller must bind this callback to a supported late phase.
            local batches = target:sourcebatches()
            assert(type(batches) == "table", "Missing real configured batches")
            local targetfile, product_key = absolute(target:targetfile(), output_root)
            assert(not products[product_key] and not seen_objects[product_key], "Mixed product/object identity")
            products[product_key] = true
            if name == shared_name then
                assert(product_key:sub(- (platform == "windows" and 4 or 2)) ==
                    (platform == "windows" and ".lib" or ".a"), "Missing shared archive identity")
            end
            local allowed, matched, keys = {}, {}, {}
            for _, source in ipairs(expected[name]) do allowed[key(source)] = true end
            for rule in pairs(batches) do
                assert(type(rule) == "string" and rule ~= "", "Invalid source rule")
                keys[#keys + 1] = rule
            end
            assert(#keys > 0 and #keys <= 16, "Missing or unbounded batch rules")
            table.sort(keys)
            local output = {}
            for _, rule in ipairs(keys) do
                local batch = batches[rule]
                assert(type(batch) == "table" and batch.sourcekind == "cxx", "Unknown source batch")
                local count = dense(batch.sourcefiles)
                assert(dense(batch.objectfiles) == count, "Unaligned source/object batch")
                local row = {sourcekind = "cxx", sourcefiles = {}, objectfiles = {},
                             raw_sourcefiles = {}, raw_objectfiles = {}}
                for index = 1, count do
                    local source, source_id, relative = absolute(batch.sourcefiles[index], source_root)
                    local object, object_id, object_relative = absolute(batch.objectfiles[index], output_root)
                    assert(allowed[relative] and not matched[relative] and not seen_sources[source_id], "Missing, foreign or duplicate source")
                    assert(not seen_objects[object_id] and not products[object_id], "Duplicate/shared object output")
                    assert(object_relative:match("^%.objs/") or object_relative:match("^intermediates/"), "Unsupported object layout")
                    assert(object_id:sub(-(platform == "windows" and 4 or 2)) ==
                        (platform == "windows" and ".obj" or ".o"), "Unexpected object extension")
                    matched[relative], seen_sources[source_id], seen_objects[object_id] = true, true, true
                    row.sourcefiles[index], row.objectfiles[index] = source, object
                    row.raw_sourcefiles[index], row.raw_objectfiles[index] = batch.sourcefiles[index], batch.objectfiles[index]
                end
                output[rule] = row
            end
            for source in pairs(allowed) do assert(matched[source], "Incomplete authored source closure") end
            assert(not poisoned, "Invalidated export cannot commit observations")
            rows[name] = {name = name, kind = kind, platform = platform, arch = arch,
                mode = mode, configuration_id = id, targetfile = targetfile, sourcebatches = output}
        end)
    end
    local function collect()
        return run(function()
            assert(rows[primary_name] and rows[shared_name], "Both configured owners required")
            for product in pairs(products) do assert(not seen_objects[product], "Mixed archive/object identity") end
            open = false
            return {targets = {rows[primary_name], rows[shared_name]}, configuration_id = id,
                cleanup_authorized = false, compile_verified = false,
                retained_shared_target = shared_name}
        end)
    end
    return {on_config = on_config, collect = collect}
end
