-- Declaration-only comparison of a matched native plan and registration schedule.
local array_tag = {}

local function list(values, convert)
    local result = setmetatable({}, array_tag)
    for i, value in ipairs(values or {}) do
        result[i] = convert and convert(value) or value
    end
    return result
end

local function utf8_order(left, right)
    for i = 1, math.min(#left, #right) do
        local a, b = left:byte(i), right:byte(i)
        if a ~= b then return a < b end
    end
    return #left < #right
end

local function quote(value)
    return '"' .. value:gsub('[%z\1-\31\\"]', function (character)
        if character == '"' or character == "\\" then return "\\" .. character end
        return string.format("\\u%04x", character:byte())
    end) .. '"'
end

local function encode(value)
    if type(value) == "string" then return quote(value) end
    if type(value) == "boolean" then return tostring(value) end
    if type(value) == "number" then
        assert(value == 1, "Unexpected graph schema number")
        return "1"
    end
    assert(type(value) == "table", "Unsupported graph declaration value")
    local parts = {}
    if getmetatable(value) == array_tag then
        for i, item in ipairs(value) do parts[i] = encode(item) end
        return "[" .. table.concat(parts, ",") .. "]"
    end
    local keys = {}
    for key in pairs(value) do
        assert(type(key) == "string", "Expected graph declaration field name")
        table.insert(keys, key)
    end
    table.sort(keys, utf8_order)
    for i, key in ipairs(keys) do parts[i] = quote(key) .. ":" .. encode(value[key]) end
    return "{" .. table.concat(parts, ",") .. "}"
end

local function slash(value)
    assert(type(value) == "string" and value ~= "", "Missing graph path")
    return (value:gsub("\\", "/"))
end

local function absolute(value)
    return value:sub(1, 1) == "/" or value:match("^%a:/") ~= nil
end

local function relative(value)
    value = slash(value)
    assert(not absolute(value) and not value:match("^%a:"), "Expected graph-relative path")
    for part in value:gmatch("[^/]+") do
        assert(part ~= ".." and part ~= ".", "Expected canonical graph path")
    end
    return value
end

local function bind_paths(roots, windows)
    -- For equal mirror and generated roots, generic include paths use mirror.
    -- Source units and prerequisite fields carry their more specific roles.
    local roles = {"mirror", "generated", "original", "bin"}
    if roots.workspace ~= nil then table.insert(roles, "workspace") end
    local prefixes = {}
    for _, role in ipairs(roles) do
        local root = slash(roots[role])
        assert(absolute(root), "Expected absolute graph root")
        prefixes[role] = root:gsub("/+$", "") .. "/"
    end
    return function (value, expected_role)
        value = slash(value)
        assert(absolute(value), "Expected absolute declared path")
        local key = windows and value:lower() or value
        local chosen, size = nil, 0
        for _, role in ipairs(roles) do
            if expected_role == role or (expected_role == nil and role ~= "workspace") then
                local prefix = prefixes[role]
                local match = windows and prefix:lower() or prefix
                if #match > size and (key == match:sub(1, -2) or key:sub(1, #match) == match) then
                    chosen, size = role, #match
                end
            end
        end
        assert(chosen, "Declared path lies outside its graph roots")
        local suffix = value:sub(size + 1)
        return {role = chosen, relative = suffix == "" and "" or relative(suffix)}
    end
end

local function flags(options, path_id)
    return {includedirs = list(options.includedirs, path_id), defines = list(options.defines),
        cflags = list(options.cflags), cxflags = list(options.cxflags), cxxflags = list(options.cxxflags)}
end

local function registration_rows(registration)
    local function level(row)
        return {level = row.level, modules = list(row.modules)}
    end
    local dependencies, reserved = {}, {}
    for name, providers in pairs(registration.dependencies) do dependencies[name] = list(providers) end
    for name, policy in pairs(registration.reserved) do
        reserved[name] = {id = policy.id, level = policy.level, provider = policy.provider,
            initialize = list(policy.initialize), uninitialize = list(policy.uninitialize)}
    end
    return {initialize = list(registration.initialize, level), uninitialize = list(registration.uninitialize, level),
        dependencies = dependencies, reserved = reserved, unavailable = list(registration.unavailable)}
end

function describe(plan, registration, roots)
    assert(plan.status == "described" and plan.source_manifest_matched == true
        and plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false,
        "Expected a matched inactive product declaration")
    local platform, vendors = plan.platform_plan, plan.vendors
    local windows = platform.platform == "windows"
    assert((windows and platform.arch == "x64") or (platform.platform == "linux" and platform.arch == "x86_64"),
        "Unsupported graph comparison platform")
    assert(registration.status == "described" and registration.enabled == false
        and registration.name == platform.name and registration.platform == platform.platform
        and registration.mode == platform.mode, "Expected matching inactive registration")

    local path_id = bind_paths(roots, windows)
    local function prerequisite(value) return {role = "generated", relative = relative(value)} end
    local spec = platform.spec or {}
    local function platform_generator_input(value)
        local file = slash(value)
        local workspace_input = (spec.wayland_generator and file == slash(spec.wayland_generator))
            or (spec.wayland_manifest and file == slash(spec.wayland_manifest))
        return path_id(file, workspace_input and "workspace" or "original")
    end
    local function generated_header(edge)
        -- Vendor recipes name the output by basename. Resolve it against the
        -- declared generated paths without collapsing repeated edges.
        local output = relative(edge.output)
        local matched
        for _, declared in ipairs(vendors.generated_inputs) do
            local file = relative(declared)
            if file:match("[^/]+$") == output then
                assert(not matched or matched == file, "Ambiguous generated vendor header output")
                matched = file
            end
        end
        assert(matched, "Missing generated vendor header output")
        return {input = path_id(edge.input, "original"), output = prerequisite(matched), owner = edge.owner}
    end
    local function link_name(value)
        if absolute(slash(value)) then return path_id(value) end
        return value
    end
    local function link_flag(value)
        if value:sub(1, 5):upper() == "/PDB:" then
            assert(windows, "Unexpected PDB declaration")
            return {option = "/PDB:", path = path_id(value:sub(6), "bin")}
        end
        return value
    end
    local function unit_row(unit)
        local identity = path_id(unit.file, unit.generated and "generated" or "mirror")
        assert(identity.relative == relative(unit.relative), "Mismatched native source identity")
        return {source = identity, origin = unit.origin, generated = unit.generated,
            options = flags(unit.options, path_id)}
    end

    local groups, seen = {}, {}
    local targets = list(vendors.objects, function (name)
        local group = vendors.groups[name]
        assert(group and not group.headeronly and not seen[name], "Invalid vendor target order")
        seen[name] = true
        return "egp-native-vendor-" .. name
    end)
    table.insert(targets, "egp-native-product-objects")
    for name, group in pairs(vendors.groups) do
        assert(seen[name] or group.headeronly, "Missing vendor target")
        groups[name] = {files = list(group.files, path_id), headers = list(group.headers, path_id),
            headeronly = group.headeronly == true, options = flags(group, path_id), optimize = group.optimize,
            exports = {includedirs = list(group.exports.includedirs, path_id),
                defines = list(group.exports.defines),
                generated_headers = list(group.exports.generated_headers, generated_header)}}
    end

    local compile = flags(platform.compile, path_id)
    compile.languages, compile.runtimes = list(platform.compile.languages), platform.compile.runtimes
    compile.symbols, compile.optimize = platform.compile.symbols, platform.compile.optimize
    local warnings = platform.compile.warnings or {}
    compile.warnings = {c_and_cxx = list(warnings.c_and_cxx), c = list(warnings.c), cxx = list(warnings.cxx)}
    local linkage = platform.link
    local payload = {schema = 1, name = platform.name, platform = platform.platform,
        arch = platform.arch, mode = platform.mode, tools = platform.tools,
        debug_features = platform.debug_features, renderer = platform.renderer,
        entry = platform.entry, shim = platform.shim, resource = platform.resource,
        targets = targets, units = list(platform.units, unit_row), vendor_groups = groups,
        compile = compile, link = {syslinks = list(linkage.syslinks, link_name), links = list(linkage.links, link_name),
            linkdirs = list(linkage.linkdirs, path_id), ldflags = list(linkage.ldflags, link_flag),
            msvc_link_flags = list(linkage.msvc_link_flags, link_flag)},
        required_generated = list(plan.required_generated, prerequisite),
        missing_generated = list(plan.missing_generated, prerequisite),
        vendor_generated = list(vendors.generated_inputs, prerequisite),
        platform_generator_inputs = list(spec.generator_inputs, platform_generator_input),
        registration = registration_rows(registration),
        enabled = false, product_enabled = false, compile_eligible = false,
        link_eligible = false, link_verified = false, startup_verified = false}
    return {schema = 1, canonical = encode(payload), enabled = false, product_enabled = false,
        compile_eligible = false, link_eligible = false, link_verified = false, startup_verified = false}
end
