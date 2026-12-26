-- Pure consistency checks on trusted, already decoded project records.
-- This never issues the verification record consumed by native_object_plan.
local function record(value)
    return type(value) == "table" and value or {}
end

local function same(a, b)
    if a == b then return true end
    if type(a) ~= "table" or type(b) ~= "table" then return false end
    for k, v in pairs(a) do if not same(v, b[k]) then return false end end
    for k in pairs(b) do if a[k] == nil then return false end end
    return true
end

local function empty(value)
    return same(value, {})
end

local function digest(value)
    return type(value) == "string" and #value == 64 and value:match("^[0-9a-f]+$")
end

local function slash(value)
    if type(value) ~= "string" then return "" end
    return (value:gsub("\\", "/"))
end

local function identity(p, row)
    return row.name == p.name and row.platform == p.platform and row.mode == p.mode
end

local function disabled(row)
    return row.enabled == false and row.product_enabled == false and row.startup_verified == false
        and not row.link_eligible and not row.compile_output and not row.link_output
end

-- Snapshot paths use the host separator. Vendor files use the compile
-- mirror, but header-only recipe metadata may name the authored root.
local function inventory(check, p, mirror, required)
    local root, original = slash(p.source), slash(record(p.spec).input_root)
    check(root ~= "" and original ~= "" and root ~= original and root == slash(p.generated)
        and root == slash(mirror.output) and original == slash(mirror.source)
        and root == slash(record(p.spec).compile_root), "mirror_identity")
    local authored, generated = {}, {}
    for _, file in ipairs(record(mirror.authored_files)) do
        local rel = slash(file)
        check(rel ~= "" and not authored[rel] and digest(record(mirror.sha256)[file]), "mirror_inventory")
        authored[rel] = true
    end
    check(#record(mirror.authored_files) > 0, "mirror_inventory")
    for _, file in ipairs(record(required)) do
        local rel = slash(file)
        check(rel ~= "" and not generated[rel] and not authored[rel], "generated_inventory")
        generated[rel] = true
    end
    local function vendor_file(file, header)
        local path = slash(file)
        local base = root .. "/"
        if header and path:sub(1, #original + 1) == original .. "/" then base = original .. "/" end
        check(path:sub(1, #base) == base and authored[path:sub(#base + 1)], "vendor_mirror_input")
    end
    return authored, generated, vendor_file
end

local function check_units(check, p, m, d, authored, generated)
    local units, sources = record(p.units), record(m.sources)
    check(#units > 0 and same(units, d.units) and #units == #sources, "unit_inventory")
    local seen, emitted, first = {}, {}, {}
    for i, item in ipairs(units) do
        local unit = record(item)
        local rel = slash(unit.relative)
        local key = p.platform == "windows" and rel:lower() or rel
        check(rel ~= "" and not seen[key] and rel == slash(sources[i])
            and slash(unit.file) == slash(p.source) .. "/" .. rel and type(unit.options) == "table", "unit_identity")
        seen[key] = true
        if unit.origin == "firstparty" then first[#first + 1] = rel end
        if unit.generated == true then
            emitted[#emitted + 1] = rel
            check(generated[rel], "generated_unit")
        else
            check(unit.generated == false and authored[rel], "authored_unit")
        end
    end
    check(#emitted > 0 and same(emitted, m.generated_sources) and #first > 0 and same(first, m.firstparty),
        "source_partition")
    check(#record(m.headers) > 0, "header_inventory")
    for _, file in ipairs(record(m.headers)) do
        local rel = slash(file)
        check(authored[rel] or generated[rel], "header_input")
    end
end

local function check_vendors(check, v, d, expected, generated, vendor_file)
    local groups, names, objects = record(v.groups), {}, {}
    for name in pairs(groups) do names[#names + 1] = name end
    table.sort(names)
    check(#names > 0 and same(names, expected) and same(names, d.required_vendor_groups), "vendor_selection")
    check(same(groups, d.vendor_groups), "vendor_recipes")
    for _, name in ipairs(names) do
        local group = record(groups[name])
        local files, headers = record(group.files), record(group.headers)
        check(group.name == name, "vendor_group_identity")
        if group.headeronly then
            check(empty(group.files) and #headers > 0, "header_only_provider")
            for _, file in ipairs(headers) do vendor_file(file, true) end
        else
            objects[#objects + 1] = name
            check(#files > 0, "empty_vendor_group")
            for _, file in ipairs(files) do vendor_file(file, false) end
        end
    end
    check(#objects > 0 and same(objects, v.objects) and same(objects, d.vendor_objects), "vendor_objects")
    check(#record(v.generated_inputs) > 0, "vendor_generated_input")
    for _, file in ipairs(record(v.generated_inputs)) do check(generated[file], "vendor_generated_input") end
end

function describe(plan, inputs)
    plan, inputs = record(plan), record(inputs)
    local p, v = record(plan.platform_plan), record(plan.vendors)
    local d, c, m = record(inputs.declaration), record(inputs.core), record(inputs.source_manifest)
    local result = {enabled = false, product_enabled = false, startup_verified = false,
        compile_eligible = false, link_eligible = false, status = "blocked", missing = {}}
    local seen = {}
    local function check(condition, reason)
        if not condition and not seen[reason] then
            seen[reason] = true
            result.missing[#result.missing + 1] = reason
        end
    end
    check(inputs.plan == plan and plan.status == "described" and plan.stage == "inventory"
        and plan.source_manifest_matched == true and plan.compile_eligible ~= false
        and d.schema == 1 and d.status == "described", "declaration")
    check(disabled(plan) and disabled(p) and disabled(m) and disabled(d) and d.compile_eligible == false
        and d.link_eligible == false and d.compile_output == false and d.link_output == false
        and v.enabled == false and v.product_enabled == false and c.product_enabled == false, "activation")
    local editor = p.name == "native_editor"
    check(((p.platform == "windows" and p.arch == "x64") or (p.platform == "linux" and p.arch == "x86_64"))
        and (p.mode == "debug" or p.mode == "release") and (editor or p.name == "native_template_" .. p.mode)
        and p.tools == editor and p.debug_features == (editor or p.mode == "debug")
        and identity(p, d) and identity(p, c) and identity(p, m) and identity(p, v)
        and d.arch == p.arch and v.arch == p.arch and v.tools == p.tools and v.debug_features == p.debug_features
        and p.renderer == "forward_plus" and v.renderer == p.renderer and v.graphics == "vulkan"
        and type(m.comparison) == "string" and p.name == "native_" .. m.comparison, "platform_identity")
    check(p.entry and p.entry == d.entry and p.entry == m.entry and same(p.compile, d.compile)
        and #record(record(p.compile).defines) > 0 and same(p.link, d.link), "platform_settings")
    local id, commit = plan.core_configuration_id, record(c.commit)
    check(digest(id) and inputs.core_configuration_id == id and d.core_configuration_id == id
        and c.configuration_id == id and m.core_configuration_id == id
        and type(commit.git_hash) == "string" and #commit.git_hash == 40 and commit.git_hash:match("^[0-9a-f]+$")
        and type(commit.git_timestamp) == "number" and commit.git_timestamp >= 0
        and same(d.engine_commit, c.commit), "generation_identity")
    check((d.core_action == "full" or d.core_action == "generate")
        and plan.core_status == "complete" and d.core_status == "complete" and d.profile_status == "generated"
        and c.generation_status == "complete" and empty(c.missing_outputs) and empty(c.deferred_jobs)
        and m.core_generation_status == "complete" and m.core_missing_count == 0 and empty(m.core_deferred_jobs)
        and m.schema == 1 and m.status == "listed_inputs_present" and m.parity == true
        and empty(m.missing_authored) and empty(m.missing_generated), "generation_incomplete")
    check(#record(plan.required_generated) > 0 and same(plan.required_generated, d.required_generated)
        and empty(plan.missing_generated) and empty(d.missing_generated), "generated_inventory")
    local authored, generated, vendor_file = inventory(check, p, record(inputs.mirror), plan.required_generated)
    local outputs, hashes = record(c.outputs), {}
    check(#outputs > 0 and same(outputs, c.produced_outputs) and m.core_produced_count == #outputs, "core_outputs")
    for _, file in ipairs(outputs) do
        local hash = record(c.output_sha256)[file]
        check(generated[file] and not hashes[file] and digest(hash), "core_output_identity")
        hashes[file] = hash
    end
    check(same(hashes, c.output_sha256), "core_output_identity")
    check_units(check, p, m, d, authored, generated)
    check_vendors(check, v, d, inputs.vendor_groups, generated, vendor_file)
    -- A coherent object inventory is distinct from full product closure.
    result.inventory_consistent = #result.missing == 0
    check(plan.full_vendor_closure_known == true and v.full_vendor_closure_known == true
        and d.full_vendor_closure_known == true and empty(plan.unavailable) and empty(v.unavailable)
        and empty(d.unavailable), "provider_closure")
    -- No current project record establishes physical verification here.
    check(false, "independent_native_verification")
    return result
end
