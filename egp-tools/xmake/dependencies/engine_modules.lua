-- Authored bundled module metadata. No source-tree build scripts are read or run.
local metadata_directory = os.scriptdir()
local refresh_command = "python3 -B egp-tools/xmake/dependencies/refresh_module_hashes.py"

-- Every vendored input named in input_sha256 must hash to its recorded value: a mismatch fails the
-- build with file, expected and actual hash. Refresh the record with refresh_command, never skip it.
function check_input_hashes(data, source_root)
    local expected = data.input_sha256
    assert(type(expected) == "table", "engine_modules: input_sha256 missing from the metadata manifest")
    local files, mismatches = table.orderkeys(expected), {}
    for _, file in ipairs(files) do
        local absolute = path.absolute(file, source_root)
        local actual = os.isfile(absolute) and hash.sha256(absolute):lower() or "missing"
        if actual ~= expected[file] then
            table.insert(mismatches, file .. " expected " .. tostring(expected[file]) .. " actual " .. actual)
        end
    end
    if #mismatches > 0 then
        raise("engine_modules: %d vendored input(s) differ from engine-modules.json input_sha256 (refresh: %s)\n%s",
            #mismatches, refresh_command, table.concat(mismatches, "\n"))
    end
    return #files
end

function source_groups(source_root, plat, arch, mode, opt)
    local json = import("core.base.json")
    opt = opt or {}
    assert(plat == "linux" or plat == "windows", "engine_modules: supported platforms are linux/windows")
    assert(arch == "x86_64", "engine_modules: only x86_64 baseline SIMD is qualified")
    assert(mode == "debug" or mode == "release", "engine_modules: mode must be debug/release")
    assert(type(source_root) == "string" and #source_root > 0, "engine_modules: explicit engine source root required")
    local manifest = opt.workspace and path.join(opt.workspace, "egp-tools/xmake/dependencies/engine-modules.json")
        or path.join(metadata_directory, "engine-modules.json")
    assert(os.isfile(manifest), "engine_modules: metadata manifest missing: " .. manifest)
    local data = json.loadfile(manifest)
    assert(data and data.version == 1, "engine_modules: unsupported metadata manifest version")
    check_input_hashes(data, source_root)
    local editor = opt.editor ~= false
    local vulkan = opt.vulkan
    if vulkan == nil then vulkan = plat == "linux" end
    local webp, jpg = opt.webp ~= false, opt.jpg ~= false
    local groups, names, objects = {}, {}, {}
    local function absolute(list)
        local result = {}
        for _, item in ipairs(list or {}) do table.insert(result, path.absolute(item, source_root)) end
        return result
    end
    local function define(g, value, exported)
        table.insert(g.defines, value)
        if exported then table.insert(g.exports.defines, value) end
    end
    for _, item in ipairs(data.groups) do
        local group = {name = item.name, files = table.copy(item.files), includedirs = table.copy(item.includedirs),
            defines = table.copy(item.defines), cxflags = table.copy(data.baseline_x86_64[plat]),
            cflags = {}, cxxflags = {}, exports = {includedirs = table.copy(item.exports.includedirs),
            defines = table.copy(item.exports.defines)}, headeronly = item.headeronly or false,
            headers = table.copy(item.headers or {}), notes = table.copy(item.notes or {})}
        assert(not names[group.name], "engine_modules: duplicate group name " .. group.name)
        names[group.name] = true
        if group.name == "astcenc" then
            if not editor then define(group, "ASTCENC_DECOMPRESS_ONLY") end
            if editor or mode == "debug" then group.optimize = plat == "windows" and "fastest" or item.optimize_debug end
        elseif group.name == "basis-universal" then
            if not editor then
                group.files = {}
                group.includedirs = {"thirdparty/basis_universal", "thirdparty/zstd"}
            end
            table.insert(group.files, item.transcoder)
            if plat ~= "windows" then table.insert(group.cxflags, "-fno-strict-aliasing") end
        elseif group.name == "etcpak" then
            if editor or opt.etcpak_export_templates then
                table.insert(group.exports.defines, "ETCPAK_COMPRESS_ENABLED")
            end
        elseif group.name == "libktx" then
            if editor then define(group, "MINIZ_HEADER_FILE_ONLY", true) end
            table.insert(group.exports.defines, "KHRONOS_STATIC=1")
            if vulkan then
                table.insert(group.includedirs, "thirdparty/vulkan/include")
            else define(group, "LIBKTX", true) end
        elseif group.name == "jolt-physics" then
            -- Jolt aborts at start-up when its feature bits differ between the library and its
            -- callers; egp-engine checks these exports against its module defines (graph.jolt_defines).
            if editor then define(group, "JPH_DEBUG_RENDERER", true) end
        elseif group.name == "thorvg" then
            for _, enabled in ipairs({{webp, "webp", "libwebp/src"}, {jpg, "jpg", "libjpeg-turbo/src"}}) do
                if enabled[1] then
                    table.insert(group.files, "thirdparty/thorvg/src/loaders/external_" .. enabled[2] .. "/tvg" .. (enabled[2] == "webp" and "Webp" or "Jpg") .. "Loader.cpp")
                    table.insert(group.includedirs, "thirdparty/thorvg/src/loaders/external_" .. enabled[2])
                    table.insert(group.includedirs, "thirdparty/" .. enabled[3])
                    define(group, "THORVG_" .. enabled[2]:upper() .. "_LOADER_SUPPORT", true)
                end
            end
        end
        for _, list in ipairs({group.files, group.headers}) do
            for _, file in ipairs(list) do
                assert(data.input_sha256[file], "engine_modules: selected input has no input_sha256 entry: " .. file
                    .. " (refresh: " .. refresh_command .. ")")
            end
        end
        group.files = absolute(group.files)
        group.includedirs = absolute(group.includedirs)
        group.headers = absolute(group.headers)
        group.exports.includedirs = absolute(group.exports.includedirs)
        for _, file in ipairs(group.files) do
            assert(not objects[file], "engine_modules: duplicate source needs a separately named ABI variant: " .. file)
            objects[file] = group.name
            if opt.validate then assert(os.isfile(file), "engine_modules: missing selected source " .. file) end
        end
        if opt.validate then
            for _, file in ipairs(group.headers) do assert(os.isfile(file), "engine_modules: missing header " .. file) end
            for _, dir in ipairs(table.join(group.includedirs, group.exports.includedirs)) do
                assert(os.isdir(dir), "engine_modules: missing selected include directory " .. dir)
            end
        end
        table.insert(groups, group)
    end
    return groups
end
