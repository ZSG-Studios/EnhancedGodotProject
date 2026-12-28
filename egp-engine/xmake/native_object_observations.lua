-- Join trusted in-memory batch and compiler observations without host actions.
local function array_size(values)
    assert(type(values) == "table", "Expected an ordered observation array")
    local size, count = #values, 0
    for index in pairs(values) do
        assert(type(index) == "number" and index % 1 == 0 and index >= 1 and index <= size,
            "Expected a dense observation array")
        count = count + 1
    end
    assert(count == size, "Expected a dense observation array")
    return size
end

local function path_key(value, windows)
    assert(type(value) == "string" and value ~= "", "Missing source or object identity")
    local normalized = value:gsub("\\", "/")
    return windows and normalized:lower() or normalized
end

local function flags_for(observation)
    local flags = {}
    local count = array_size(observation.flags)
    assert(observation.sourcekind ~= "rc" or count == 0, "Resource observations require empty flags")
    for index = 1, count do
        local value = observation.flags[index]
        assert(type(value) == "string" and value ~= "", "Expected a compiler flag string")
        flags[index] = value
    end
    return flags
end

-- Membership and switch semantics are checked separately by native_object_commands.check.
function project(plan, targets, observations)
    local platform = plan.platform_plan
    local id = plan.core_configuration_id
    local windows = platform.platform == "windows"
    assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$"), "Missing native configuration identity")
    assert((windows and platform.arch == "x64") or
        (platform.platform == "linux" and platform.arch == "x86_64"), "Unsupported native object ABI")
    assert(platform.mode == "debug" or platform.mode == "release", "Missing native object mode")
    assert(array_size(targets) > 0, "Missing native object targets")

    local remaining = array_size(observations)
    local by_owner = {}
    for _, row in ipairs(observations) do
        assert(row.core_configuration_id == id and type(row.owner) == "string" and row.owner ~= "",
            "Wrong observation owner or configuration")
        local source = path_key(row.source, windows)
        local object = path_key(row.object, windows)
        local rows = by_owner[row.owner] or {}
        assert(not rows[source], "Repeated compiler observation for owner and source")
        rows[source] = {object = object, row = row}
        by_owner[row.owner] = rows
    end

    local records = {enabled = false, product_enabled = false, compile_eligible = false,
        link_eligible = false, link_verified = false, startup_verified = false}
    local seen_owners, seen_objects = {}, {}
    for _, target in ipairs(targets) do
        local name = target.name
        assert(type(name) == "string" and name ~= "" and not seen_owners[name], "Invalid or repeated object target")
        assert(target.kind == "object" and target.platform == platform.platform and target.arch == platform.arch
            and target.mode == platform.mode and target.core_configuration_id == id
            and target.family == (windows and "msvc" or "gcc"), "Wrong target configuration or compiler family")
        assert(array_size(target.batches) > 0, "Missing native source batches")
        seen_owners[name] = true
        local record = {name = name, kind = target.kind, platform = target.platform, arch = target.arch,
            mode = target.mode, core_configuration_id = target.core_configuration_id, family = target.family,
            batches = {}}
        local rows = by_owner[name] or {}
        for _, batch in ipairs(target.batches) do
            local count = array_size(batch.sourcefiles)
            assert(count > 0 and array_size(batch.objectfiles) == count, "Unaligned source batch")
            local kind = batch.sourcekind
            assert(kind == "cc" or kind == "cxx" or (windows and kind == "rc")
                or (not windows and kind == "as"), "Unsupported native source kind")
            if kind == "as" then
                assert(batch.driver == "gcc" and batch.arch == target.arch and batch.language == "assembler-with-cpp",
                    "Missing assembly driver, architecture or language")
            end
            local output = {sourcekind = kind, driver = batch.driver, arch = batch.arch, language = batch.language,
                sourcefiles = {}, objectfiles = {}, flags = {}}
            for index = 1, count do
                local source = path_key(batch.sourcefiles[index], windows)
                local object = path_key(batch.objectfiles[index], windows)
                assert(not seen_objects[object], "Repeated native object output")
                local match = rows[source]
                assert(match and match.object == object, "Missing matching compiler observation")
                local row = match.row
                assert(row.sourcekind == kind and row.family == target.family, "Wrong observation source kind or family")
                output.sourcefiles[index] = batch.sourcefiles[index]
                output.objectfiles[index] = batch.objectfiles[index]
                output.flags[index] = flags_for(row)
                seen_objects[object], rows[source] = true, nil
                remaining = remaining - 1
            end
            table.insert(record.batches, output)
        end
        table.insert(records, record)
    end
    assert(remaining == 0, "Unused compiler observations")
    return records
end
