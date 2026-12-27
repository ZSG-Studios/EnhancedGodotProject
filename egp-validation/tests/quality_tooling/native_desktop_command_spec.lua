-- Inert command-check fixtures. No xmake or compiler runs here.
local base, caller
local platform
local original
local active
local tests_enabled
local profile
local link_flags

function table.join(...)
    local output = {}
    for _, array in ipairs({...}) do
        for _, value in ipairs(array) do output[#output + 1] = value end
    end
    return output
end
function table.keys(mapping)
    local keys = {}
    for key in pairs(mapping) do keys[#keys + 1] = key end
    return keys
end
function string.startswith(value, prefix) return value:sub(1, #prefix) == prefix end
function string.endswith(value, suffix) return value:sub(-#suffix) == suffix end
os.scriptdir = function() return "/engine/xmake" end
os.projectdir = function() return "/" end
path = {
    join = function(...) return table.concat({...}, "/") end,
    absolute = function(file, root) return (file:match("^[/\\]") or file:match("^%a:")) and file or root .. file end,
    filename = function(file) return file:match("[^/\\]+$") end,
}
function cprint() end

function import(name)
    if name == "core.tool.compiler" then
        return {compargv = function(file, _, options)
            assert(options.rawargs and options.sourcefile == file)
            return options.target.argv[file]
        end}
    elseif name == "core.tool.linker" then
        return {linkargv = function(_, _, _, _, options)
            assert(options.rawargs)
            return link_flags
        end}
    elseif name == "core.project.config" then
        return {get = function(key)
            if key == "egp_selected_desktop" then return active end
            if key == "egp_engine_tests" then return tests_enabled end
            error(key)
        end}
    elseif name == "graph" then
        return {
            profile = function() return profile end,
            layout = function() return {source = base, original = original} end,
        }
    end
    error(name)
end

local function target(name, kind)
    return {
        name = function() return name end, kind = function() return kind end,
        plat = function() return platform end, targetfile = function() return "unused" end,
        sourcekinds = function() return {"cxx"} end,
        orderdeps = function(self) return self.deps end,
        sourcebatches = function(self) return self.batches end,
        batches = {{sourcekind = "cxx", sourcefiles = {}}}, argv = {}, deps = {},
    }
end

local function add(group, file, selected)
    group.batches[1].sourcefiles[#group.batches[1].sourcefiles + 1] = file
    local flags
    if platform == "windows" then
        flags = {"/O2", "/fp:strict", "/MT", "/D_HAS_EXCEPTIONS=0", "/d2archSSE42"}
    else
        flags = {profile.debug_features and "-O2" or "-O3",
                 "-fPIE", "-msse4.2", "-ffp-contract=off", "-fno-exceptions"}
    end
    if group:name() == "egp-engine" then
        if platform == "windows" then
            flags = table.join(flags, {"/DSDL_ENABLED", "/DENABLE_PREFER_HIGH_PERFORMANCE_GPU", "/std:c++17"})
        else
            flags = table.join(flags, {"-DSDL_ENABLED", "-std=gnu++17"})
        end
    elseif group:name() == "egp-engine-vendor-freetype" and profile.debug_features then
        flags[#flags + 1] = "-DFT_CONFIG_OPTION_ERROR_STRINGS"
    end
    if group:name() == "egp-engine" or group:name() == "egp-selected-world-objects" then
        local prefix = platform == "windows" and "/D" or "-D"
        table.insert(flags, prefix .. "THREADS_ENABLED")
        if profile.tools then table.insert(flags, prefix .. "TOOLS_ENABLED") end
        if tests_enabled then table.insert(flags, prefix .. "TESTS_ENABLED") end
    end
    if selected then
        local option = platform == "windows" and "/" or "-"
        flags = table.join(flags, {option .. "D", "EGP_SELECTED_DESKTOP", option .. 'I"' .. caller .. '"'})
        flags = table.join(flags, {
            option .. "I", base,
            option .. "I" .. base .. (platform == "windows" and "/platform/windows" or "/platform/linuxbsd"),
        })
        if group:name() == "egp-selected-world-objects" then
            flags = table.join(flags, {
                platform == "windows" and "/EHs-c-" or "-pthread",
                platform == "windows" and "/DWINDOWS_ENABLED" or "-DLINUXBSD_ENABLED",
                platform == "windows" and "/std:c++latest" or "-std=gnu++23",
            })
        end
    end
    group.argv[file] = flags
    return flags
end

local function fixture(plat, selected, name)
    platform, active, tests_enabled = plat, selected, false
    base = (plat == "windows" and "C:" or "") .. "/projection build/source"
    caller = base .. "/core/egp_world/bridge/caller"
    original = (plat == "windows" and "C:" or "") .. "/authored checkout/egp-engine"
    profile = {name = name, tools = name == "editor", debug_features = name ~= "template_release"}
    link_flags = plat == "windows"
        and {"/STACK:8388608", "/SUBSYSTEM:WINDOWS", "/OPT:REF", profile.debug_features and "/OPT:NOICF" or "/OPT:ICF"}
        or {"-pie", "-Wl,-z,relro", "-Wl,-z,now"}
    if selected and plat == "linux" then link_flags[#link_flags + 1] = "-pthread" end
    local engine = target("egp-engine", "binary")
    local vendor = target("egp-engine-vendor-freetype", "object")
    local group = target("egp-selected-world-objects", "object")
    local main = add(engine, base .. "/main/main.cpp", selected)
    if profile.tools then
        add(engine, base .. "/editor/editor_node.cpp", selected)
        add(engine, base .. "/editor/run/editor_run_bar.cpp", selected)
    end
    local vendor_flags = add(vendor, base .. "/thirdparty/freetype/example.cpp", false)
    local files = group.batches[1].sourcefiles
    for _, file in ipairs(provider_files) do add(group, base .. "/" .. file, selected) end
    engine.deps = selected and {vendor, group} or {vendor}
    return engine, group, files, main, vendor_flags
end

local unpack_values = table.unpack or unpack
local positives, negatives = 0, 0
if command_cases == "profiles" then
    for _, plat in ipairs({"windows", "linux"}) do
        for _, name in ipairs({"editor", "template_debug", "template_release"}) do
            run(fixture(plat, false, name))
            positives = positives + 1
        end
        local engine, provider, files, main = fixture(plat, true, "editor")
        local option = plat == "windows" and "/" or "-"
        -- Authored roots after their generated counterparts do not take precedence.
        table.insert(main, option .. "I" .. original)
        table.insert(provider.argv[files[1]], option .. "I" .. original)
        -- A real engine batch can contain C units, which keep their C dialect.
        local c_file = base .. "/core/example.c"
        engine.batches[2] = {sourcekind = "cc", sourcefiles = {c_file}}
        engine.argv[c_file] = {}
        for _, arg in ipairs(main) do
            if not arg:find("std", 1, true) then table.insert(engine.argv[c_file], arg) end
        end
        table.insert(engine.argv[c_file], plat == "windows" and "/std:c17" or "-std=gnu17")
        run(engine)
        positives = positives + 1
    end

    assert(positives == 8)
    return
end

assert(command_cases == "boundaries")
local function reject(plat, enabled, profile_name, message, mutate)
    local args = {fixture(plat, enabled, profile_name)}
    mutate(unpack_values(args))
    local ok, failure = pcall(run, args[1])
    assert(not ok and tostring(failure):find(message, 1, true), tostring(failure))
    negatives = negatives + 1
end
local function selected(message, mutate) reject("linux", true, "editor", message, mutate) end
local function append(group, files, ...) group.argv[files[1]] = table.join(group.argv[files[1]], {...}) end
selected("exactly one selected desktop", function(e) table.remove(e.deps) end)
selected("exactly one selected desktop", function(e, g) e.deps[3] = g end)
selected("must be an object", function(_, g) g.kind = function() return "static" end end)
selected("missing selected desktop source", function(_, _, files) table.remove(files) end)
selected("duplicate selected desktop source", function(_, _, files) files[#files + 1] = files[1] end)
selected("unexpected selected desktop source", function(_, g) add(g, caller .. "/extra.cpp", true) end)
selected("outside selected desktop object target", function(e, _, files) add(e, files[1], true) end)
selected("C++ provider batch", function(_, g) g.batches[1].sourcekind = "cc" end)
selected("effective C++23", function(_, g, files) append(g, files, "-std=gnu++17") end)
selected("effective EGP_SELECTED_DESKTOP", function(_, g, files) append(g, files, "-U", "EGP_SELECTED_DESKTOP") end)
selected("incorrect selected desktop profile defines", function(_, g, files) append(g, files, "-DTESTS_ENABLED") end)
selected("effective LINUXBSD_ENABLED", function(_, g, files) append(g, files, "-ULINUXBSD_ENABLED") end)
selected("no generated platform include root", function(_, g, files)
    local args = g.argv[files[1]]
    for index, flag in ipairs(args) do
        if flag == "-I" .. base .. "/platform/linuxbsd" then args[index] = "-I/engine/platform/linuxbsd" end
    end
end)
selected("no generated caller include root", function(_, _, _, main)
    for index, flag in ipairs(main) do
        if flag == '-I"' .. caller .. '"' then main[index] = '-I"/engine/core/egp_world/bridge/caller"' end
    end
end)
selected("outside enabled target", function(_, _, _, _, vendor) vendor[#vendor + 1] = "-DEGP_SELECTED_DESKTOP" end)
selected("link: no -pthread", function() table.remove(link_flags) end)
selected("requires editor without internal tests", function() tests_enabled = true end)
reject("windows", true, "template_release", "requires editor without internal tests", function() end)
reject("windows", true, "editor", "effective C++23", function(_, g, files) append(g, files, "/std:c++20") end)
reject("linux", false, "editor", "while disabled", function(e, g) e.deps[2] = g end)
reject("windows", false, "template_debug", "outside enabled target", function(_, _, _, main)
    main[#main + 1] = "/DEGP_SELECTED_DESKTOP=0"
end)
reject("linux", false, "template_release", "outside enabled target", function(_, _, _, main)
    main[#main + 1] = "-I" .. caller
end)
reject("linux", false, "template_release", "in a release template", function(_, _, _, _, vendor)
    vendor[#vendor + 1] = "-DFT_CONFIG_OPTION_ERROR_STRINGS"
end)
reject("linux", true, "editor", "C++17 caller", function(e, g, files, main) main[#main+1]="-std=gnu++23" end)
reject("windows", true, "editor", "C++17 caller", function(e, g, files, main) main[#main+1]="/std:c++20" end)
reject("linux", true, "editor", "exceptions enabled", function(e, g, files, main) append(g,files,"-fexceptions") end)
reject("linux", true, "editor", "-ffp-contract=off", function(e, g, files, main) append(g,files,"-ffp-contract=fast") end)
reject("windows", true, "editor", "expected /MT", function(e, g, files, main) append(g,files,"/MD") end)
reject("windows", true, "editor", "expected _HAS_EXCEPTIONS", function(e, g, files, main) append(g,files,"/U_HAS_EXCEPTIONS") end)
reject("windows", true, "editor", "expected _HAS_EXCEPTIONS", function(e, g, files, main) append(g,files,"/D_HAS_EXCEPTIONS=1") end)
reject("windows", true, "editor", "expected /EHs-c-", function(e, g, files, main) append(g,files,"/EHsc") end)
reject("linux", true, "editor", "no bundled library", function(e, g, files, main) e.deps={g} end)
reject("linux", true, "editor", "Expected egp-engine binary", function(e, g, files, main) e.name=function() return "other" end end)
reject("linux", true, "editor", "Expected egp-engine binary", function(e, g, files, main) e.kind=function() return "static" end end)
reject("linux", true, "editor", "ineffective SDL_ENABLED", function(e, g, files, main) main[#main+1]="-USDL_ENABLED" end)
reject("windows", false, "template_release", "C++17 caller", function(_, _, _, main)
    table.insert(main, "/std:c++latest")
end)
reject("linux", false, "editor", "C++17 caller", function(_, _, _, main)
    table.insert(main, "-std=gnu++23")
end)
selected("authored engine include root shadows generated root", function(_, group, files)
    table.insert(group.argv[files[1]], 1, "-I" .. original)
end)
selected("authored engine include root shadows generated root", function(_, _, _, main)
    table.insert(main, 1, "-I" .. original)
end)
reject("windows", true, "editor", "authored caller include root shadows generated root", function(_, _, _, main)
    table.insert(main, 1, '/I"' .. original .. '/core/egp_world/bridge/caller"')
end)
selected("authored platform include root shadows generated root", function(_, group, files)
    table.insert(group.argv[files[1]], 1, "-I" .. original .. "/platform/linuxbsd")
end)
reject("windows", true, "editor", "ineffective ENABLE_PREFER_HIGH_PERFORMANCE_GPU", function(_, _, _, main)
    table.insert(main, "/UENABLE_PREFER_HIGH_PERFORMANCE_GPU")
end)
selected("no -pthread", function(_, group, files)
    local args = group.argv[files[1]]
    for i, arg in ipairs(args) do
        if arg == "-pthread" then table.remove(args, i); break end
    end
end)
selected("missing selected desktop source bridge/provider/editor_document_host", function(_, _, files)
    assert(files[4] == base .. "/core/egp_world/bridge/provider/editor_document_host.cpp")
    table.remove(files, 4)
end)
reject("windows", true, "editor", "editor_document_host.cpp: duplicate selected desktop source", function(_, _, files)
    assert(files[4] == base .. "/core/egp_world/bridge/provider/editor_document_host.cpp")
    files[#files + 1] = files[4]
end)
assert(negatives == 45)


-- Each option trial starts with the unchanged 30-provider fixture. Collect all
-- mismatches so a checker that misses one option can still be tested for the rest.
local option_positives, option_negatives = 0, 0
local mismatches = {}
local function option_pair(label, plat, enabled, profile_name, diagnostic, mutate)
    for _, invalid in ipairs({false, true}) do
        local engine, group, files, main, vendor = fixture(plat, enabled, profile_name)
        mutate(invalid, engine, group, files, main, vendor)
        local ok, failure = pcall(run, engine)
        if invalid then
            if not ok and tostring(failure):find(diagnostic, 1, true) then
                option_negatives = option_negatives + 1
            else
                mismatches[#mismatches + 1] = label .. ": expected " .. diagnostic ..
                    (ok and ", accepted" or ", got " .. tostring(failure))
            end
        elseif ok then
            option_positives = option_positives + 1
        else
            mismatches[#mismatches + 1] = label .. " positive: " .. tostring(failure)
        end
    end
end

for _, plat in ipairs({"windows", "linux"}) do
    local prefix = plat == "windows" and "/" or "-"
    for _, name in ipairs({"editor", "template_debug", "template_release"}) do
        local release = name == "template_release"
        local freetype = "FT_CONFIG_OPTION_ERROR_STRINGS"
        local expected = release and "in a release template" or "ineffective " .. freetype
        option_pair("FreeType " .. plat .. "/" .. name, plat, false, name, expected,
            function(invalid, _, _, _, _, vendor)
                if release then
                    if invalid then table.insert(vendor, prefix .. "D" .. freetype .. "=1") end
                else
                    table.insert(vendor, prefix .. "U" .. freetype)
                    if not invalid then table.insert(vendor, prefix .. "D" .. freetype) end
                end
            end)

        option_pair("MP3 " .. plat .. "/" .. name, plat, false, name, "ineffective DR_MP3_ONLY_MP3",
            function(invalid, engine)
                local args = add(engine, base .. "/modules/mp3/audio_stream_mp3.cpp", false)
                -- Keep the original define in argv to distinguish ordered checking
                -- from a presence check. The platform spelling applies to the override.
                table.insert(args, "-DDR_MP3_ONLY_MP3")
                if invalid then table.insert(args, prefix .. "UDR_MP3_ONLY_MP3") end
            end)
    end
end

option_pair("Linux terminal PIE override", "linux", true, "editor", "-fPIE",
    function(invalid, _, _, _, main)
        if invalid then table.insert(main, "-fno-PIE")
        else table.insert(main, 1, "-fno-PIE") end
    end)
option_pair("Linux terminal SSE4.2 override", "linux", true, "editor", "-msse4.2",
    function(invalid, _, _, _, main)
        if invalid then table.insert(main, "-mno-sse4.2")
        else table.insert(main, 1, "-mno-sse4.2") end
    end)
option_pair("Linux authored quoted caller root", "linux", true, "editor",
    "authored caller include root shadows generated root",
    function(invalid, _, _, _, main)
        local authored_caller = original .. "/core/egp_world/bridge/caller"
        if invalid then
            table.insert(main, 1, authored_caller)
            table.insert(main, 1, "-iquote")
        else
            table.insert(main, "-iquote")
            table.insert(main, caller)
            table.insert(main, "-iquote")
            table.insert(main, authored_caller)
        end
    end)

assert(#mismatches == 0, table.concat(mismatches, "\n"))
assert(option_positives == 15 and option_negatives == 15)

-- Strike the declared tools macro from the actual editor caller sample, or
-- override it later in argv while leaving the earlier definition present.
local profile_misses = {}
local profile_refusals = 0
for _, sample in ipairs({
    {"linux", "editor/editor_node.cpp", "-"},
    {"windows", "editor/run/editor_run_bar.cpp", "/"},
}) do
    for _, omit in ipairs({true, false}) do
        local engine = fixture(sample[1], true, "editor")
        local args = engine.argv[base .. "/" .. sample[2]]
        local define = sample[3] .. "DTOOLS_ENABLED"
        local position
        for index, value in ipairs(args) do
            if value == define then
                assert(not position, "duplicate modeled TOOLS_ENABLED")
                position = index
            end
        end
        assert(position, "selected editor requires TOOLS_ENABLED in its positive sample")
        if omit then
            table.remove(args, position)
        else
            table.insert(args, sample[3] .. "UTOOLS_ENABLED")
        end
        local ok, failure = pcall(run, engine)
        if ok then
            profile_misses[#profile_misses + 1] = sample[1] .. " " .. sample[2] ..
                (omit and " accepted absent TOOLS_ENABLED" or " accepted late TOOLS_ENABLED undef")
        else
            local message = tostring(failure)
            assert(message:find(path.filename(sample[2]), 1, true), message)
            assert(message:find("incorrect selected desktop profile defines", 1, true), message)
            profile_refusals = profile_refusals + 1
        end
    end
end
assert(#profile_misses == 0, table.concat(profile_misses, "\n"))
assert(profile_refusals == 4)

-- Check that the selected binary uses the final macro state for threads and
-- internal tests, including restoration after an earlier override.
local profile_order_positives, profile_order_negatives = 0, 0
for _, plat in ipairs({"linux", "windows"}) do
    local prefix = plat == "windows" and "/" or "-"
    local function profile_order(name, overrides, restore, expected)
        for _, repair in ipairs({false, true}) do
            local engine, _, _, main = fixture(plat, true, "editor")
            local args = table.join(main, overrides, repair and {restore} or {})
            engine.argv[base .. "/main/main.cpp"] = args
            local ok, failure = pcall(run, engine)
            local label = plat .. " " .. name
            if repair then
                assert(ok, label .. ": " .. tostring(failure))
                profile_order_positives = profile_order_positives + 1
            else
                local message = tostring(failure)
                assert(not ok and message:find("egp-engine main.cpp", 1, true)
                    and message:find(expected, 1, true), label .. ": " .. message)
                profile_order_negatives = profile_order_negatives + 1
            end
        end
    end
    profile_order("threads undef then restored", {prefix .. "U", "THREADS_ENABLED"},
        prefix .. "DTHREADS_ENABLED", "incorrect selected desktop profile defines")
    profile_order("tests value zero then removed", {prefix .. "DTESTS_ENABLED=0"},
        prefix .. "UTESTS_ENABLED", "incorrect selected desktop profile defines")
end
assert(profile_order_positives == 4 and profile_order_negatives == 4)
