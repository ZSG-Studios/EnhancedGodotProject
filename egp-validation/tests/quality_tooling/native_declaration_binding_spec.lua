-- Reuse only the inert producers from the flow suite. Couple the real phony
-- command output to a separately composed plan and the actual input checker.
local workspace, old_original = "/fixture", original
original = join(workspace, "egp-engine")
local old_prefix = old_original .. "/"
local relocated = {}
for file, value in pairs(present) do
    if file:sub(1, #old_prefix) == old_prefix then
        relocated[join(original, file:sub(#old_prefix + 1))] = value
    end
end
for file, value in pairs(relocated) do present[file] = value end
recipes.bcdec.headers = {join(original, "vendor/bcdec.h")}
present[recipes.bcdec.headers[1]] = true
core.commit = {git_hash = string.rep("b", 40), git_timestamp = 1}
core.output_sha256, core.deferred_jobs = {[api] = id}, {}
manifest.headers = {header}

local function copy(value)
    if type(value) ~= "table" then return value end
    local result = {}
    for key, item in pairs(value) do result[key] = copy(item) end
    return result
end

local options = {
    egp_native_profile = name, mode = mode, egp_engine_target = comparison,
    egp_core_action = "generate", egp_product_configuration = id, egp_profile_output = mirror,
}
local partial = case == "partial"
local status = {
    name=name, platform=plat, mode=mode, arch=arch, comparison=comparison, core_action="generate",
    core_configuration_id=id, stage="complete", enabled=false, product_enabled=false, startup_verified=false,
    core_status=core.generation_status, source_manifest_status=manifest.status,
    core_produced_count=manifest.core_produced_count, core_missing_count=manifest.core_missing_count,
    status=partial and "partial" or "generated",
}
local receipts = {
    ["status.json"] = status, ["selection.json"] = selection,
    ["core-generation.json"] = core, ["sources.json"] = manifest,
}
local function compose(paths)
    local result = import("native_product_plan").describe(paths, selection,
        {arch=arch, core_configuration_id=id, source_manifest=manifest}, core)
    assert(result.status == "described" and result.source_manifest_matched, result.reason)
    return result
end

local declaration, callback, writes
writes = 0
local command_scope = setmetatable({
    os = {scriptdir=function() return workspace .. "/egp-tools/xmake" end,
        host=function() return plat end, isdir=function(path) return path == mirror end,
        isfile=function() return false end},
    path = {join=join, absolute=function() return workspace end, is_absolute=env.path.is_absolute},
    import = function(module)
        if module == "layout" then
            return {generated_root=function() return workspace end,
                contained_path=function(path) return path end}
        elseif module == "core.base.json" then
            return {
                loadfile=function(file) return copy(assert(receipts[relative(file, mirror)])) end,
                savefile=function(file, value)
                    assert(file == mirror .. ".product-plan.json" and writes == 0)
                    declaration, writes = copy(value), writes + 1
                end,
            }
        end
        assert(module == "native_product_plan")
        return import(module)
    end,
    option=function() end, set_showmenu=function() end, set_description=function() end,
    option_end=function() end, target=function(name) assert(name == "egp-native-product-plan") end,
    set_kind=function(kind) assert(kind == "phony") end, set_default=function(value) assert(value == false) end,
    set_group=function() end, on_build=function(fn) assert(not callback); callback=fn end,
    target_end=function() end, get_config=function(key) return options[key] end, print=function() end,
}, {__index=_G})
setfenv(assert(loadstring(command, "native_product_plan command")), command_scope)()
assert(callback)
callback({plat=function() return plat end, arch=function() return arch end})
assert(writes == 1 and declaration)
assert(declaration.compile_eligible == false and declaration.link_eligible == false)
assert(declaration.compile_output == false and declaration.link_output == false)

local layout = {workspace=workspace, original=original, source=mirror, generated=mirror, bin=join(mirror, "bin")}
local plan = compose(layout)
if windows then
    assert(table.contains(declaration.link.msvc_link_flags, "/PDB:" .. mirror .. "/bin/godot.pdb"))
end

local snapshot = {source=original, output=mirror, authored_files={}, sha256={}}
local declared_generated = table.join(manifest.generated_sources, {header, "thirdparty/icu4c/icudata.gen.h"})
local function authored(file)
    if not snapshot.sha256[file] then
        snapshot.authored_files[#snapshot.authored_files + 1] = file
        snapshot.sha256[file] = id
    end
end
for _, file in ipairs(sources) do
    if not table.contains(declared_generated, file) then authored(file) end
end
-- Take provider names and authored identities from the synthetic inputs, not the command output.
local provider_names = table.keys(recipes)
table.sort(provider_names)
for _, key in ipairs(provider_names) do
    local group = recipes[key]
    for _, file in ipairs(group.files) do authored(relative(file, mirror)) end
    for _, file in ipairs(group.headers or {}) do authored(relative(file, original)) end
end

local inputs = {plan=plan, declaration=declaration, core=core, source_manifest=manifest,
    core_configuration_id=id, mirror=snapshot, vendor_groups=provider_names}
local check = import("native_object_inputs").describe
local function blocked(candidate, records, reason, consistent)
    local result = check(candidate, records)
    assert(result.status == "blocked" and result.inventory_consistent == consistent,
        table.concat(result.missing, ","))
    assert(result.enabled == false and result.product_enabled == false and result.startup_verified == false)
    assert(result.compile_eligible == false and result.link_eligible == false)
    assert(table.contains(result.missing, reason), table.concat(result.missing, ","))
    assert(table.contains(result.missing, "independent_native_verification"))
    return result
end

local result = blocked(plan, inputs, partial and "generation_incomplete" or "provider_closure", not partial)
local registration = import("native_object_plan").register
local activations = 0
local function activate() activations = activations + 1 end
-- Do not construct a positive independent verification grant.
local function refuse(verification)
    local ok, failure = pcall(registration, plan, verification, activate)
    local reason = partial and "Incomplete native object inventory" or "Missing native object verification"
    assert(not ok and tostring(failure):find(reason, 1, true), tostring(failure))
    assert(activations == 0, "unexpected object activation")
end
refuse(nil)
refuse(declaration)
refuse(inputs)
refuse(result)

if not partial then
    local function altered(key, value, reason)
        local changed = table.copy(inputs)
        changed[key] = value
        blocked(plan, changed, reason, false)
    end
    altered("vendor_groups", declaration.vendor_groups, "vendor_selection")
    local changed = copy(declaration)
    changed.vendor_groups.zstd.files[1] = join(mirror, "vendor/different.c")
    altered("declaration", changed, "vendor_recipes")
    altered("mirror", nil, "mirror_identity")
    altered("plan", copy(plan), "declaration")
    altered("core_configuration_id", string.rep("c", 64), "generation_identity")
    changed = copy(declaration)
    changed.units[1], changed.units[2] = changed.units[2], changed.units[1]
    altered("declaration", changed, "unit_inventory")

    if windows then
        local sibling_bin = table.copy(layout)
        sibling_bin.bin = join(workspace, "bin")
        local wrong = compose(sibling_bin)
        local wrong_inputs = table.copy(inputs)
        wrong_inputs.plan = wrong
        blocked(wrong, wrong_inputs, "platform_settings", false)
    end
end
