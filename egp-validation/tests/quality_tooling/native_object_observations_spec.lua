local function copy(value)
    if type(value) ~= "table" then return value end
    local result = {}
    for key, child in pairs(value) do result[key] = copy(child) end
    return result
end

local function equal(left, right)
    if type(left) ~= "table" or type(right) ~= "table" then return left == right end
    for key, value in pairs(left) do
        if not equal(value, right[key]) then return false end
    end
    for key in pairs(right) do
        if left[key] == nil then return false end
    end
    return true
end

local product_batches = records[#records].batches
local grouped = product_batches[1]
assert(#grouped.sourcefiles > 2 and #product_batches > 1)
local first_slot = {sourcekind=grouped.sourcekind, sourcefiles={table.remove(grouped.sourcefiles, 1)},
    objectfiles={table.remove(grouped.objectfiles, 1)}, flags={table.remove(grouped.flags, 1)}}
table.insert(product_batches, 1, first_slot)
table.insert(product_batches, table.remove(product_batches, 2))

local targets, observations = copy(records), {}
local asm, rc, registration, shim_observed, generated_c, generated_cpp
local jpeg = {}
for owner_index, record in ipairs(records) do
    for batch_index, batch in ipairs(record.batches) do
        local target_batch = targets[owner_index].batches[batch_index]
        target_batch.flags = nil
        for slot, source in ipairs(batch.sourcefiles) do
            local switches = batch.flags[slot]
            if source == join(mirror, etcpak) then
                assert(table.contains(switches, "-DETCPAK_COMPRESS_ENABLED"))
                append(switches, {"-UETCPAK_COMPRESS_ENABLED", "-DETCPAK_COMPRESS_ENABLED",
                    "-UETCPAK_COMPRESS_ENABLED", "-DETCPAK_COMPRESS_ENABLED"})
                registration = true
            elseif source == join(mirror, shim) then
                shim_observed = true
            elseif source == join(mirror, protocol) then
                generated_c = batch.sourcekind == "cc"
            elseif source == join(mirror, api) then
                generated_cpp = batch.sourcekind == "cxx"
            end
            local object = batch.objectfiles[slot]
            if record.name == "egp-native-vendor-jpeg-8" or record.name == "egp-native-vendor-jpeg-12" then
                jpeg[#jpeg + 1] = {source = source, object = object}
            end
            local row = {
                core_configuration_id=id, owner=record.name, source=source, object=object,
                sourcekind=batch.sourcekind, family=record.family, flags=copy(switches),
            }
            if windows then
                row.source = source:upper():gsub("/", "\\")
                row.object = object:upper():gsub("/", "\\")
            end
            table.insert(observations, 1, row)
            if batch.sourcekind == "as" then asm = target_batch end
            if batch.sourcekind == "rc" then rc = row end
        end
    end
end
assert(registration and generated_cpp and #jpeg == 2)
assert(jpeg[1].source == jpeg[2].source and jpeg[1].object ~= jpeg[2].object)
if windows then
    assert(shim_observed and rc and #rc.flags == 0 and not asm)
else
    assert(generated_c and asm and not rc)
end

local function flags_disabled(value)
    for _, key in ipairs({"enabled", "product_enabled", "compile_eligible", "link_eligible",
        "link_verified", "startup_verified"}) do
        assert(value[key] == nil or value[key] == false, key)
    end
end

local function compare_records(projected)
    assert(type(projected) == "table" and #projected == #records)
    for i, record in ipairs(records) do
        assert(equal(record, projected[i]), "Projected record differs at index " .. i)
    end
    for _, key in ipairs({"enabled", "product_enabled", "compile_eligible", "link_eligible",
        "link_verified", "startup_verified"}) do
        assert(projected[key] == false, key)
    end
end

local control, row = fixture.control, observations[1]
local mutations = {
    owner = function() row.owner = "egp-native-vendor-wrong" end,
    family = function() row.family = windows and "gcc" or "msvc" end,
    kind = function() row.sourcekind = "wrong" end,
    id = function() row.core_configuration_id = string.rep("b", 64) end,
    duplicate = function() table.insert(observations, copy(row)) end,
    missing = function() table.remove(observations, 1) end,
    surplus = function()
        local extra = copy(row)
        extra.source = join(mirror, "extra.cpp")
        table.insert(observations, extra)
    end,
    wrong_object = function() row.object = "wrong-object.o" end,
    case_sensitive = function() row.source = row.source:upper() end,
    duplicate_object = function()
        local first_owner, next_owner = targets[1], targets[2]
        local batch = next_owner.batches[1]
        batch.objectfiles[1] = first_owner.batches[1].objectfiles[1]
        for _, observation in ipairs(observations) do
            if observation.owner == next_owner.name then observation.object = batch.objectfiles[1] end
        end
    end,
    assembly = function() asm.language = nil end,
    nonempty_rc = function() table.insert(rc.flags, "-c") end,
    missing_flags = function() row.flags = nil end,
}

local project = import("native_object_observations").project
local mutate = mutations[control]
local errors = {
    owner = "Missing matching compiler observation",
    family = "Wrong observation source kind or family",
    kind = "Wrong observation source kind or family",
    id = "Wrong observation owner or configuration",
    duplicate = "Repeated compiler observation for owner and source",
    missing = "Missing matching compiler observation",
    surplus = "Unused compiler observations",
    wrong_object = "Missing matching compiler observation",
    case_sensitive = "Missing matching compiler observation",
    duplicate_object = "Repeated native object output",
    assembly = "Missing assembly driver, architecture or language",
    nonempty_rc = "Resource observations require empty flags",
    missing_flags = "Expected an ordered observation array",
}
if mutate then mutate() end
local saved_plan, saved_targets, saved_observations = copy(plan), copy(targets), copy(observations)
local ok, projected = pcall(project, plan, targets, observations)
assert(equal(plan, saved_plan) and equal(targets, saved_targets) and equal(observations, saved_observations))
if mutate then
    assert(not ok and tostring(projected):find(errors[control], 1, true), tostring(projected))
    return
end
assert(ok, projected)
compare_records(projected)
local checked = import("native_object_commands").check(plan, projected)
assert(checked.targets == #records and checked.compiled + checked.resources == #observations)
assert(checked.resources == (windows and 1 or 0))
flags_disabled(checked)

-- Recipe order is independent of the interleaved compiler batches above.
local observed = {
    name=name, platform=plat, arch=arch, mode=mode, core_configuration_id=id,
    links={}, syslinks=table.copy(fixture.system_links), linkdirs={}, targets={},
}
for i, callback in ipairs(callbacks) do
    local group = plan.vendors.objects[i]
    local count = group and #plan.vendors.groups[group].files or #plan.platform_plan.units
    local objects = {}
    for slot = 1, count do objects[slot] = callback.owner .. "/" .. slot .. ".o" end
    observed.targets[i] = {name=callback.owner, objectfiles=objects}
end
local describe = import("native_link_plan").describe
if control == "link_order" then
    local files = observed.targets[#observed.targets].objectfiles
    files[1], files[2] = files[2], files[1]
    local linked, reason = pcall(describe, plan, projected, observed)
    assert(not linked and tostring(reason):find("Missing or reordered native object", 1, true), tostring(reason))
else
    assert(control == "complete")
    local linked = describe(plan, projected, observed)
    assert(#linked.objectfiles == #observations)
    flags_disabled(linked)
    local batch = projected[1].batches[1]
    batch.flags[1][1], batch.sourcefiles[1], batch.objectfiles[1] = "changed", "changed", "changed"
    assert(equal(plan, saved_plan) and equal(targets, saved_targets) and equal(observations, saved_observations))
end
