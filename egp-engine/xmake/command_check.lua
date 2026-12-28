-- Reads the compile and link commands xmake is about to run for the engine and its bundled libraries, and stops
-- the link if a build setting of upstream Godot is missing. The settings were lost once when SCons was replaced,
-- without any error: keep this list and the flags in separate places.
-- rawargs: without it xmake returns only "@<file>" for a Windows command of more than 4096 characters.
-- Sources: upstream 1d0a6fe97 SConstruct, platform/{windows,linuxbsd}/detect.py and the named SCsub files.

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

function run(target)
    local compiler = import("core.tool.compiler")
    local linker = import("core.tool.linker")
    local graph = import("graph", {rootdir = os.scriptdir()})
    local plat = target:plat()
    local profile = graph.profile()
    local missing, count, checked = {}, 0, 0
    local function fail(where, what)
        count = count + 1
        if count <= 20 then table.insert(missing, where .. ": " .. what) end
    end

    local targets = {}
    for _, dep in ipairs(target:orderdeps()) do
        if dep:name():startswith("egp-engine-vendor-") and dep:kind() == "object" then table.insert(targets, dep) end
    end
    assert(#targets > 0, "Command check: no bundled library target found")
    table.insert(targets, target)

    for _, current in ipairs(targets) do
        local name = current:name()
        local forced = name == "egp-engine-vendor-astcenc" or name == "egp-engine-vendor-embree-sse2"
        for _, batch in pairs(current:sourcebatches()) do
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
                        need("-MT")
                        need("-D_HAS_EXCEPTIONS=0")
                        if not unix:endswith("platform/windows/cpu_feature_validation.c") then need("-d2archSSE42") end
                        if current == target then
                            need("-DSDL_ENABLED")
                            need("-DENABLE_PREFER_HIGH_PERFORMANCE_GPU")
                        end
                    else
                        need("-fPIE")
                        need("-msse4.2")
                        need("-ffp-contract=off")
                        if batch.sourcekind == "cxx" then need("-fno-exceptions") end
                        if current == target then need("-DSDL_ENABLED") end
                    end
                    if current == target and unix:find("/modules/mp3/", 1, true) then need("-DDR_MP3_ONLY_MP3") end
                    if name == "egp-engine-vendor-freetype" then
                        local flag = "-DFT_CONFIG_OPTION_ERROR_STRINGS"
                        if profile.debug_features then
                            need(flag)
                        elseif has[flag] then
                            fail(where, flag .. " in a release template")
                        end
                    end
                end
            end
        end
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
        if has["-no-pie"] then fail("link", "-no-pie") end
    end

    assert(count == 0, "Command check: " .. count .. " missing build setting(s):\n  " .. table.concat(missing, "\n  "))
    cprint("command check: %d compile commands and the link command have the upstream settings", checked)
end
