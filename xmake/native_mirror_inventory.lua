-- Data projection only. The caller supplies trusted, immutable repository
-- indexes and the same in-memory profile tables used for object inspection.
local function slash(value)
    return (value:gsub("\\", "/"))
end

local function relative(file, base)
    local prefix = slash(base) .. "/"
    if file:sub(1, #prefix) == prefix then return file:sub(#prefix + 1) end
end

-- Repository mounts are workspace-relative. A nested tree owns its files
-- even if its parent index has only a gitlink at the mount.
local function repository(file, indexes)
    local selected, name
    for _, index in ipairs(indexes) do
        local rel = index.mount == "" and file or relative(file, index.mount)
        if rel and (not selected or #index.mount > #selected.mount) then
            selected, name = index, rel
        end
    end
    return selected, name
end

function describe(plan, inputs)
    local platform, vendors = plan.platform_plan, plan.vendors
    local manifest, core = inputs.source_manifest, inputs.core
    local id = plan.core_configuration_id
    assert(plan.status == "described" and plan.source_manifest_matched == true and id
        and plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false
        and manifest.core_configuration_id == id and core.configuration_id == id,
        "Expected one matched native inventory")
    for _, record in ipairs({manifest, core, vendors}) do
        assert(record.name == platform.name and record.platform == platform.platform
            and record.mode == platform.mode, "Mismatched mirror inventory profile")
    end
    local result = {name = platform.name, mode = platform.mode, platform = platform.platform,
        core_configuration_id = id, core_status = plan.core_status, enabled = false,
        product_enabled = false, compile_eligible = false, header_closure_known = false,
        engine_commit = core.commit.git_hash, compression_inventory_missing = core.compression_provider ~= nil
            and inputs.compression == nil,
        tracked = {}, unresolved = {}, generated = {}, staged = {}, missing_generated = {}}
    local entries, generated = {}, {}
    local function add(list, row)
        list[#list + 1] = row
        return row
    end
    local function authored(file, role)
        local row = entries[file]
        if not row then
            local index, rel = repository(file, inputs.repositories)
            local object = index and index.files[rel]
            row = {workspace_path = file, roles = {}}
            if index and index.commit and object then
                row.repository, row.commit, row.relative = index.mount, index.commit, rel
                row.blob, row.mode = object.blob, object.mode
            end
            if not row.blob or not row.mode then
                row.reason = "missing_tracked_identity"
            elseif relative(file, "egp-engine") and index.mount == "" then
                row.reason = "missing_engine_mount"
            elseif index.mount == "egp-engine" and index.commit ~= core.commit.git_hash then
                row.reason = "engine_revision_differs"
            end
            add(row.reason and result.unresolved or result.tracked, row)
            entries[file] = row
        end
        row.roles[role] = true
    end
    local function engine(rel, role)
        assert(not generated[rel], "Authored/generated overlap: " .. rel)
        authored("egp-engine/" .. rel, role)
    end
    local function dependency(path, role)
        local file = slash(path)
        local rel = relative(file, platform.source) or relative(file, platform.spec.input_root)
        if rel then
            engine(rel, role)
        else
            local workspace_file = relative(file, inputs.workspace)
            assert(workspace_file, "No declared workspace origin for " .. role)
            authored(workspace_file, role)
        end
    end

    for _, file in ipairs(plan.required_generated) do
        local rel = slash(file)
        assert(not generated[rel], "Repeated generated input: " .. rel)
        generated[rel] = add(result.generated, {relative = rel, roles = {}})
    end
    for _, file in ipairs(plan.missing_generated) do add(result.missing_generated, slash(file)) end
    for _, file in ipairs(core.outputs) do generated[slash(file)].roles.core = true end
    assert(#manifest.sources == #platform.units, "Mirror unit count differs")
    for i, unit in ipairs(platform.units) do
        local rel = slash(unit.relative)
        assert(rel == slash(manifest.sources[i]), "Mirror unit order differs at " .. i)
        if unit.generated then
            generated[rel].roles[unit.origin] = true
        else
            engine(rel, unit.origin)
        end
    end
    for _, header in ipairs(manifest.headers) do
        local rel = slash(header)
        if generated[rel] then generated[rel].roles.header = true
        else engine(rel, "header") end
    end
    for _, file in ipairs(platform.spec.generator_inputs) do dependency(file, "platform_generator") end
    for _, file in ipairs(vendors.generated_inputs) do generated[slash(file)].roles.vendor = true end
    local names = {}
    for name in pairs(vendors.groups) do names[#names + 1] = name end
    table.sort(names)
    for _, name in ipairs(names) do
        local group = vendors.groups[name]
        for _, file in ipairs(group.files) do dependency(file, "vendor:" .. name) end
        for _, file in ipairs(group.headers or {}) do dependency(file, "header:" .. name) end
        for _, edge in ipairs((group.exports or {}).generated_headers or {}) do
            dependency(edge.input, "generator:" .. name)
        end
    end
    -- Only explicit dependency observations can extend the producer header list.
    for _, file in ipairs(inputs.authored_headers or {}) do engine(slash(file), "include") end
    if inputs.compression then
        assert(inputs.compression.configuration_id == id and inputs.compression.name == platform.name
            and inputs.compression.platform == platform.platform and inputs.compression.mode == platform.mode,
            "Mismatched compression stage")
        for _, file in ipairs(inputs.compression.produced_outputs) do
            local rel = slash(file)
            assert(generated[rel], "Unplanned compression output: " .. rel)
            add(result.staged, {relative = "compression/" .. rel, output = rel})
        end
    end
    return result
end
