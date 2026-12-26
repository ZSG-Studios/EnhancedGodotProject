-- Extend the reduced object records with authored ETCpak declarations and observations.
local macro = "ETCPAK_COMPRESS_ENABLED"
local define = (windows and "/D" or "-D") .. macro
local undefine = (windows and "/U" or "-U") .. macro
local consumers = {
    "modules/etcpak/image_compress_etcpak.cpp",
    "modules/etcpak/image_decompress_etcpak.cpp",
    "modules/etcpak/register_types.cpp",
}
local implementation = "thirdparty/etcpak/fixture.c"
local tools = fixture.name == "native_editor"
local debug = tools or fixture.mode == "debug"

local function clone(value)
    if type(value) ~= "table" then return value end
    local result = {}
    for key, item in pairs(value) do result[key] = clone(item) end
    return result
end

local function build(enabled)
    local candidate, observations = clone(plan), clone(records)
    local p, v = candidate.platform_plan, candidate.vendors
    for _, profile in ipairs({p, v}) do
        profile.name, profile.mode = fixture.name, fixture.mode
        profile.tools, profile.debug_features = tools, debug
    end
    p.compile.optimize = (windows or not debug) and "fastest" or "faster"
    local recipe = {name="etcpak", files={"/fixture/" .. implementation},
        exports={defines=enabled and {macro} or {}}}
    v.groups.etcpak = recipe
    table.insert(v.objects, 1, "etcpak")
    table.insert(observations, 1, record("egp-native-vendor-etcpak",
        {batch("cc", {implementation}, {flags("zlib")})}))
    local engine_observations = observations[#observations]
    local cpp = engine_observations.batches[1]
    for _, file in ipairs(consumers) do
        p.units[#p.units + 1] = unit(file, {defines=enabled and {macro} or {}})
        cpp.sourcefiles[#cpp.sourcefiles + 1] = "/fixture/" .. file
        cpp.objectfiles[#cpp.objectfiles + 1] = "/objects/" .. file .. ".obj"
        cpp.flags[#cpp.flags + 1] = flags("main")
    end
    local prefix = windows and "/D" or "-D"
    for _, target in ipairs(observations) do
        target.mode = fixture.mode
        for _, sources in ipairs(target.batches) do
            if sources.sourcekind ~= "rc" then
                for _, row in ipairs(sources.flags) do
                    if not windows and debug then
                        for i, flag in ipairs(row) do if flag == "-O3" then row[i] = "-O2" end end
                    end
                    if tools then
                        table.insert(row, prefix .. "TOOLS_ENABLED")
                        table.insert(row, prefix .. "NO_EDITOR_SPLASH")
                    end
                    if debug then table.insert(row, prefix .. "DEBUG_ENABLED") end
                    if enabled and target == engine_observations then table.insert(row, define) end
                end
            end
        end
    end
    return candidate, observations, {
        compressor=cpp.flags[3], decoder=cpp.flags[4], registration=cpp.flags[5], main=cpp.flags[1],
        implementation=observations[1].batches[1].flags[1],
        export=recipe.exports.defines, group=recipe, decoder_options=p.units[#p.units - 1].options,
    }
end

local function test(enabled, label, mutate, diagnostic)
    local candidate, observations, fields = build(enabled)
    if mutate then mutate(candidate, observations, fields) end
    local ok, result = pcall(check, candidate, observations)
    local context = table.concat({fixture.platform, fixture.name, fixture.mode, label}, " ")
    if diagnostic then
        assert(not ok and tostring(result):find(diagnostic, 1, true), context .. ": " .. tostring(result))
    else
        assert(ok, context .. ": " .. tostring(result))
        assert(result.targets == 4 and result.compiled == (windows and 9 or 8))
        assert(result.resources == (windows and 1 or 0) and result.core_configuration_id == id)
        assert(result.product_enabled == false and result.startup_verified == false and result.link_verified == false)
    end
    fixture.count = fixture.count + 1
end

if not tools then
    test(false, "template default")
    test(false, "stray define on compressor", function(_, _, f) table.insert(f.compressor, define) end,
        "Unexpected profile define")
    test(false, "valued stray define on decoder", function(_, _, f) table.insert(f.decoder, define .. "=0") end,
        "Unexpected profile define")
    test(false, "late undef restores template decoder", function(_, _, f)
        table.insert(f.decoder, define)
        table.insert(f.decoder, undefine)
    end)
    test(false, "unrelated unit retains scope", function(_, _, f) table.insert(f.main, define) end)
    test(false, "declared decoder disagrees with disabled export", function(_, _, f)
        f.decoder_options.defines = {macro}
    end, "Mismatched ETCpak consumer and export")
else
    test(false, "editor missing export", nil, "Missing editor ETCpak compression export")
end

test(true, tools and "editor enabled" or "template opt-in")
test(true, "late undef on compressor", function(_, _, f) table.insert(f.compressor, undefine) end,
    "Missing or overridden compiler define")
test(true, "valued overwrite on decoder", function(_, _, f) table.insert(f.decoder, define .. "=0") end,
    "Missing or overridden compiler define")
test(true, "late bare define restores decoder", function(_, _, f)
    table.insert(f.decoder, undefine)
    table.insert(f.decoder, define)
end)
test(true, "decoder declaration disagrees despite valid observation", function(_, _, f)
    f.decoder_options.defines = {}
end, "Mismatched ETCpak consumer and export")
test(true, "implementation observation does not inherit export", function(_, _, f)
    table.insert(f.implementation, define)
end, "Unexpected profile define")
test(true, "implementation declaration does not inherit export", function(_, _, f)
    f.group.defines = {macro}
end, "Unexpected ETCpak implementation define")
test(true, "valued export declaration", function(_, _, f) f.export[1] = macro .. "=0" end,
    "Invalid ETCpak compression declaration")
test(true, "duplicate export declaration", function(_, _, f) table.insert(f.export, macro) end,
    "Invalid ETCpak compression declaration")
end

local count = 0
for _, platform in ipairs({"linux", "windows"}) do
    for _, profile in ipairs({
        {"native_editor", "debug"}, {"native_editor", "release"},
        {"native_template_debug", "debug"}, {"native_template_release", "release"},
    }) do
        local fixture = {platform=platform, name=profile[1], mode=profile[2], count=0}
        run(fixture)
        count = count + fixture.count
    end
end
assert(count == 100)
print(("native ETCpak commands: PASS (%d cases)"):format(count))
