-- Reads the compile and link commands xmake is about to run for the engine and its bundled libraries, and stops
-- the link if a build setting of upstream Godot is missing. The settings were lost once when SCons was replaced,
-- without any error: keep this list and the flags in separate places.
-- rawargs: without it xmake returns only "@<file>" for a Windows command of more than 4096 characters.
-- Sources: upstream 1d0a6fe97 SConstruct, platform/{windows,linuxbsd}/detect.py and the named SCsub files.

local selected_target = "egp-selected-world-objects"
local selected_macro = "EGP_SELECTED_DESKTOP"
-- Keep the expected compiler inputs independent of main_providers.lua.
local bridge_units = {"bridge/provider/project_entry", "bridge/provider/session_bridge", "bridge/provider/editor_mixed", "bridge/provider/editor_document_host"}
local world_units = {
    "change_set", "component_store", "document_history", "documents", "editor_session", "fixed_step",
    "hierarchy", "inspector", "lifecycle", "manipulation", "play_session", "presentation", "query",
    "scheduler", "session_host_60", "session_host", "session_pump", "sparse_tags", "standalone",
    "system_graph", "tag_snapshot", "transform", "type_registry", "viewport_controller",
    "viewport_selection", "world_runtime", "world",
}

local function canonical(file, plat)
    local absolute = path.absolute(file:gsub('^"(.*)"$', "%1"), os.projectdir()):gsub("\\", "/")
    return plat == "windows" and absolute:lower() or absolute
end

-- Commands may encode -I, -D and -U as either a pair or one argument.
local function desktop_arguments(argv, plat)
    local definitions, includes, quotes = {}, {}, {}
    local index = 1
    while index <= #argv do
        local flag, value = argv[index]:match("^%-([DIU])(.*)$")
        if not flag and plat == "linux" then
            flag, value = argv[index]:match("^%-(iquote)(.*)$")
        end
        if flag then
            if value == "" then
                index = index + 1
                value = argv[index] or ""
            end
            local argument = value:gsub('^"(.*)"$', "%1")
            if flag == "I" or flag == "iquote" then
                if argument ~= "" then
                    local roots = flag == "I" and includes or quotes
                    local root = canonical(argument, plat)
                    roots[root] = roots[root] or index
                end
            else
                local key, tail = argument:match("^([%a_][%w_]*)(.*)$")
                if key then definitions[key] = flag == "D" and (tail == "" and "1" or tail:sub(2)) or nil end
            end
        end
        index = index + 1
    end
    return definitions, includes, quotes
end

local function commands_of(plat, ...)
    local result = {}
    for _, value in ipairs(table.join(...)) do
        if plat == "windows" then value = value:gsub("^/", "-") end
        table.insert(result, value)
    end
    return result
end

-- A later flag of the same family wins over an earlier one.
local function last(argv, pattern)
    for i = #argv, 1, -1 do
        if argv[i]:find(pattern) then return argv[i] end
    end
end

local function effective_switch(argv, enable, disable, alias)
    for i = #argv, 1, -1 do
        if argv[i] == enable then return true end
        if argv[i] == disable or argv[i] == alias then return false end
    end
    return false
end

local function selected_dialect(argv, plat)
    if plat == "windows" then
        local standard = last(argv, "^%-std:")
        return standard == "-std:c++latest" or standard == "-std:c++23" or standard == "-std:c++23preview"
    end
    local standard = last(argv, "^%-std=")
    return standard == "-std=gnu++23" or standard == "-std=gnu++2b"
end

function run(target)
    assert(target:name() == "egp-engine" and target:kind() == "binary", "Expected egp-engine binary")
    local compiler = import("core.tool.compiler")
    local linker = import("core.tool.linker")
    local graph = import("graph", {rootdir = os.scriptdir()})
    local plat = target:plat()
    local profile = graph.profile()
    local config = import("core.project.config")
    local selected = config.get("egp_selected_desktop")
    local layout = graph.layout(target)
    local mirror = layout.source
    local caller_rel = "core/egp_world/bridge/caller"
    local platform_rel = plat == "windows" and "platform/windows" or "platform/linuxbsd"
    local caller = canonical(path.join(mirror, caller_rel), plat)
    local include_roots = {
        {caller, canonical(path.join(layout.original, caller_rel), plat), "caller"},
        {canonical(mirror, plat), canonical(layout.original, plat), "engine"},
        {canonical(path.join(mirror, platform_rel), plat),
         canonical(path.join(layout.original, platform_rel), plat), "platform"},
    }
    local expected = {}
    if selected then
        assert(profile.name == "editor" and profile.tools and not config.get("egp_engine_tests"),
            "Selected desktop command check requires editor without internal tests")
        for _, list in ipairs({bridge_units, world_units}) do
            for _, unit in ipairs(list) do
                expected[canonical(path.join(mirror, "core/egp_world", unit .. ".cpp"), plat)] = unit
            end
        end
    end
    local missing, count, checked = {}, 0, 0
    local function fail(where, what)
        count = count + 1
        if count <= 20 then table.insert(missing, where .. ": " .. what) end
    end

    local targets = {}
    local selected_count = 0
    for _, dep in ipairs(target:orderdeps()) do
        if dep:name() == selected_target then
            assert(selected, "Selected desktop object dependency exists while disabled")
            assert(dep:kind() == "object", "Selected desktop dependency must be an object target")
            selected_count = selected_count + 1
            table.insert(targets, dep)
        elseif dep:name():startswith("egp-engine-vendor-") and dep:kind() == "object" then
            table.insert(targets, dep)
        end
    end
    assert(#targets > selected_count, "Command check: no bundled library target found")
    assert(selected_count == (selected and 1 or 0), "Expected exactly one selected desktop object dependency")
    local seen = {}
    table.insert(targets, target)

    for _, current in ipairs(targets) do
        local name = current:name()
        local forced = name == "egp-engine-vendor-astcenc" or name == "egp-engine-vendor-embree-sse2"
        local provider = name == selected_target
        for _, batch in pairs(current:sourcebatches()) do
            if provider and batch.sourcekind ~= "cxx" then
                fail(name, "expected a C++ provider batch")
            end
            if batch.sourcekind == "cc" or batch.sourcekind == "cxx" then
                for _, source in ipairs(batch.sourcefiles) do
                    local argv = commands_of(plat, compiler.compargv(source, "command-check.o", {target = current, sourcefile = source, rawargs = true}))
                    local has = {}
                    for _, value in ipairs(argv) do has[value] = true end
                    local where = name .. " " .. path.filename(source)
                    local unix = source:gsub("\\", "/")
                    local function need(flag)
                        if not has[flag] then fail(where, "no " .. flag) end
                    end
                    local resolved = canonical(source, plat)
                    if provider then
                        if not expected[resolved] then fail(where, "unexpected selected desktop source") end
                        if seen[resolved] then fail(where, "duplicate selected desktop source") end
                        seen[resolved] = true
                    elseif resolved:find("/core/egp_world/", 1, true) then
                        fail(where, "World source outside selected desktop object target")
                    end
                    local definitions, includes, quotes = desktop_arguments(argv, plat)
                    if provider or (selected and current == target) then
                        if definitions[selected_macro] ~= "1" then fail(where, "no effective " .. selected_macro) end
                        for _, roots in ipairs(include_roots) do
                            local generated, authored, role = includes[roots[1]], includes[roots[2]], roots[3]
                            -- Quoted headers search all -iquote directories before any -I.
                            -- A quote-only path cannot supply the ordinary include root.
                            local mirror_quote, source_quote = quotes[roots[1]], quotes[roots[2]]
                            if not generated then
                                fail(where, "no generated " .. role .. " include root")
                            elseif (source_quote and (not mirror_quote or source_quote < mirror_quote))
                                or (authored and authored < generated) then
                                fail(where, "authored " .. role .. " include root shadows generated root")
                            end
                        end
                        if definitions.TOOLS_ENABLED ~= "1" or definitions.THREADS_ENABLED ~= "1"
                            or definitions.TESTS_ENABLED then fail(where, "incorrect selected desktop profile defines") end
                        if provider then
                            if plat == "windows" then
                                if last(argv, "^%-EH") ~= "-EHs-c-" then fail(where, "expected /EHs-c-") end
                            else
                                need("-pthread")
                            end
                            local os_macro = plat == "windows" and "WINDOWS_ENABLED" or "LINUXBSD_ENABLED"
                            if definitions[os_macro] ~= "1" then fail(where, "no effective " .. os_macro) end
                            if not selected_dialect(argv, plat) then fail(where, "expected effective C++23 dialect") end
                        end
                    elseif definitions[selected_macro] or includes[caller] or quotes[caller] then
                        fail(where, "selected desktop compile settings outside enabled target")
                    end
                    if current == target then
                        if definitions.SDL_ENABLED ~= "1" then fail(where, "ineffective SDL_ENABLED") end
                        if plat == "windows" and definitions.ENABLE_PREFER_HIGH_PERFORMANCE_GPU ~= "1" then
                            fail(where, "ineffective ENABLE_PREFER_HIGH_PERFORMANCE_GPU")
                        end
                        if batch.sourcekind == "cxx" then
                            local lang = last(argv, plat == "windows" and "^%-std:" or "^%-std=")
                            if (plat == "windows" and lang ~= "-std:c++17") or
                               (plat == "linux" and lang ~= "-std=gnu++17" and lang ~= "-std=gnu++1z") then
                                fail(where, "expected effective C++17 caller")
                            end
                        end
                    end
                    checked = checked + 1
                    local level
                    if plat == "windows" then
                        level = "-O2"
                    else
                        level = (profile.debug_features and not forced) and "-O2" or "-O3"
                    end
                    if last(argv, "^%-O[%w]*$") ~= level then
                        fail(where, "optimisation is " .. (last(argv, "^%-O[%w]*$") or "not set") .. ", not " .. level)
                    end
                    if plat == "windows" then
                        if last(argv, "^%-fp:") ~= "-fp:strict" then fail(where, "no /fp:strict") end
                        if last(argv, "^%-M[TD]d?$") ~= "-MT" then fail(where, "expected /MT") end
                        if definitions._HAS_EXCEPTIONS ~= "0" then fail(where, "expected _HAS_EXCEPTIONS=0") end
                        if not unix:endswith("platform/windows/cpu_feature_validation.c") then need("-d2archSSE42") end
                    else
                        if not effective_switch(argv, "-fPIE", "-fno-PIE", "-fno-pie") then fail(where, "expected -fPIE") end
                        if not effective_switch(argv, "-msse4.2", "-mno-sse4.2") then fail(where, "expected -msse4.2") end
                        if last(argv, "^%-ffp%-contract=") ~= "-ffp-contract=off" then
                            fail(where, "expected -ffp-contract=off")
                        end
                        if batch.sourcekind == "cxx" then
                            if not effective_switch(argv, "-fno-exceptions", "-fexceptions") then
                                fail(where, "exceptions enabled or missing -fno-exceptions")
                            end
                        end
                    end
                    if current == target and unix:find("/modules/mp3/", 1, true) and definitions.DR_MP3_ONLY_MP3 ~= "1" then
                        fail(where, "ineffective DR_MP3_ONLY_MP3")
                    end
                    if name == "egp-engine-vendor-freetype" then
                        local flag = "-DFT_CONFIG_OPTION_ERROR_STRINGS"
                        if profile.debug_features then
                            if definitions.FT_CONFIG_OPTION_ERROR_STRINGS ~= "1" then
                                fail(where, "ineffective FT_CONFIG_OPTION_ERROR_STRINGS")
                            end
                        elseif has[flag] or definitions.FT_CONFIG_OPTION_ERROR_STRINGS then
                            fail(where, flag .. " in a release template")
                        end
                    end
                end
            end
        end
    end

    for _, file in ipairs(table.keys(expected)) do
        if not seen[file] then fail(selected_target, "missing selected desktop source " .. expected[file]) end
    end

    local link = commands_of(plat, linker.linkargv("binary", target:sourcekinds(), {"command-check.o"}, target:targetfile(), {target = target, rawargs = true}))
    local has = {}
    for _, value in ipairs(link) do has[value] = true end
    local function need(flag)
        if not has[flag] then fail("link", "no " .. flag) end
    end
    if plat == "windows" then
        need("-STACK:8388608")
        need("-SUBSYSTEM:WINDOWS")
        need("-OPT:REF")
        local icf = profile.debug_features and "-OPT:NOICF" or "-OPT:ICF"
        if last(link, "^%-OPT:N?O?ICF") ~= icf then fail("link", "no " .. icf) end
    else
        need("-pie")
        need("-Wl,-z,relro")
        need("-Wl,-z,now")
        if selected then need("-pthread") end
        if has["-no-pie"] then fail("link", "-no-pie") end
    end

    assert(count == 0, "Command check: " .. count .. " missing build setting(s):\n  " .. table.concat(missing, "\n  "))
    cprint("command check: %d compile commands and the link command have the upstream settings", checked)
end
