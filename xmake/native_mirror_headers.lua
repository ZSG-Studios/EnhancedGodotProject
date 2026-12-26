-- Project explicit header declarations and search roots without enumerating
-- directories. Root membership never establishes an include dependency.
local function slash(path)
    return (path:gsub("\\", "/"))
end

function describe(plan, inputs, inventory)
    local p, vendors = plan.platform_plan, plan.vendors
    local core, manifest = inputs.core, inputs.source_manifest
    local id = plan.core_configuration_id
    assert(id and plan.status == "described" and plan.source_manifest_matched == true
        and plan.product_enabled == false and inventory.engine_commit == core.commit.git_hash
        and core.configuration_id == id and manifest.core_configuration_id == id and inventory.core_configuration_id == id,
        "Expected matched native mirror inputs")
    for _, row in ipairs({inventory, manifest, core}) do
        assert(row.name == p.name and row.mode == p.mode and row.platform == p.platform,
            "Mismatched header inventory identity")
    end
    local result = {name = p.name, mode = p.mode, platform = p.platform, core_configuration_id = id,
        enabled = false, product_enabled = false, compile_eligible = false, header_closure_known = false,
        headers = {}, roots = {}, issues = {}, groups_without_headers = {}}
    local function issue(code, file)
        result.issues[#result.issues + 1] = {reason = code, input = file}
    end
    local function relative(path)
        local file = slash(path)
        for _, base in ipairs({p.source, p.spec.input_root}) do
            local root = slash(base)
            if file == root then return "" end
            if file:sub(1, #root + 1) == root .. "/" then return file:sub(#root + 2) end
        end
    end
    local roots = {}
    local function include_dirs(dirs, role)
        for index, dir in ipairs(dirs or {}) do
            local rel = relative(dir)
            if rel == nil then
                issue("non_engine_include_root", role)
            else
                local row = roots[rel]
                if not row then
                    row = {relative = rel, declarations = {}}
                    roots[rel] = row
                    result.roots[#result.roots + 1] = row
                end
                local uses = row.declarations
                uses[#uses + 1] = {role = role, index = index}
            end
        end
    end

    local tracked, generated, missing, headers = {}, {}, {}, {}
    for _, row in ipairs(inventory.tracked) do tracked[row.workspace_path] = row end
    assert(#inventory.generated == #plan.required_generated, "Generated header inventory count differs")
    for i, row in ipairs(inventory.generated) do
        assert(row.relative == slash(plan.required_generated[i]), "Generated header inventory order differs")
        generated[row.relative] = row
    end
    for _, rel in ipairs(plan.missing_generated) do missing[slash(rel)] = true end
    local function header(rel, role, is_generated)
        local row = headers[rel]
        if not row then
            row = {relative = rel, roles = {}, generated = is_generated}
            headers[rel] = row
            result.headers[#result.headers + 1] = row
            if is_generated then
                local output = generated[rel]
                if not output then issue("unplanned_generated_header", rel)
                elseif missing[rel] then issue("missing_generated_header", rel)
                elseif output.roles.core then
                    row.sha256 = (core.output_sha256 or {})[rel]
                    if not row.sha256 then issue("missing_core_digest", rel) end
                end
            else
                local file = tracked["egp-engine/" .. rel]
                if file then
                    row.repository, row.commit, row.blob = file.repository, file.commit, file.blob
                else
                    issue("unresolved_authored_header", rel)
                end
            end
        end
        if row.generated ~= is_generated then issue("header_origin_conflict", rel) end
        row.roles[role] = true
    end

    for _, file in ipairs(manifest.headers) do
        local rel = slash(file)
        header(rel, "manifest", generated[rel] ~= nil)
    end
    for _, file in ipairs(inputs.authored_headers or {}) do header(slash(file), "include", false) end
    for _, file in ipairs(plan.required_generated) do
        local rel = slash(file)
        if rel:match("%.h$") then
            if not headers[rel] or not headers[rel].roles.manifest then issue("missing_manifest_header", rel) end
            header(rel, "required", true)
        end
    end
    if inventory.compression_inventory_missing then issue("missing_compression_inventory", "compression") end
    for _, staged in ipairs(inventory.staged) do
        if staged.output:match("%.h$") then
            local row = headers[staged.output]
            local hashes = inputs.compression and inputs.compression.output_sha256
            if not row or not row.sha256 or not hashes or hashes[staged.output] ~= row.sha256 then
                issue("staged_header_identity", staged.output)
            else
                row.staged = staged.relative
            end
        end
    end
    local names = {}
    for name in pairs(vendors.groups) do names[#names + 1] = name end
    table.sort(names)
    for _, name in ipairs(names) do
        local group = vendors.groups[name]
        local exports = group.exports or {}
        include_dirs(exports.includedirs, "export:" .. name)
        include_dirs(group.includedirs, "vendor:" .. name)
        if #(group.headers or {}) == 0 then
            result.groups_without_headers[#result.groups_without_headers + 1] = name
            if group.headeronly then issue("missing_header_only_declaration", name) end
        end
        for _, file in ipairs(group.headers or {}) do
            local rel = relative(file)
            if rel then header(rel, "vendor:" .. name, false)
            else issue("non_engine_vendor_header", name) end
        end
        -- Recipes identify generated exports by filename. Bind only a
        -- unique declared vendor output, never a search-root guess.
        for _, edge in ipairs(exports.generated_headers or {}) do
            local match, count = nil, 0
            for _, file in ipairs(vendors.generated_inputs) do
                local rel = slash(file)
                if rel:match("[^/]+$") == edge.output then match, count = rel, count + 1 end
            end
            if count == 1 then
                header(match, "export:" .. name, true)
                local input = relative(edge.input)
                local source = input and tracked["egp-engine/" .. input]
                if not source or not source.roles["generator:" .. name] then issue("missing_generator_input", name) end
            else
                issue("unresolved_generated_export", name)
            end
        end
    end
    include_dirs(p.compile.includedirs, "platform")
    for _, unit in ipairs(p.units) do include_dirs((unit.options or {}).includedirs, "unit:" .. unit.relative) end
    return result
end
