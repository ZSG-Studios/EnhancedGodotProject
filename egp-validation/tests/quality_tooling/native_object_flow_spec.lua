-- In-memory fixture boundaries. No host paths, compiler, discovery or xmake targets.
local plat, mode, case = fixture.platform, fixture.mode, fixture.case
local windows = plat == "windows"
local arch = windows and "x64" or "x86_64"
local comparison = "template_" .. mode
local name, id = "native_" .. comparison, string.rep("a", 64)
local mirror, original = "/fixture/mirror", "/fixture/original"
local present, cache = {}, {}
local function join(...) return table.concat({...}, "/") end
local function relative(file, root)
    assert(file:sub(1, #root + 1) == root .. "/")
    return file:sub(#root + 2)
end
local function append(out, values)
    for _, v in ipairs(values or {}) do out[#out + 1] = v end
end
function table.join(...)
    local out = {}
    for _, values in ipairs({...}) do append(out, values) end
    return out
end
function table.copy(t)
    local out = {}
    for k, v in pairs(t) do out[k] = v end
    return out
end
function table.keys(t)
    local out = {}
    for k in pairs(t) do out[#out + 1] = k end
    return out
end
function table.contains(t, value)
    for _, v in ipairs(t) do if v == value then return true end end
    return false
end
table.unpack = table.unpack or unpack
local env = {
    os = {host = function() return plat end, scriptdir = function() return "/helpers" end,
        projectdir = function() return "/fixture" end, isfile = function(file) return present[file] == true end},
    path = {join = join, relative = relative, normalize = function(p) return p end,
        is_absolute = function(p) return p:sub(1, 1) == "/" end},
    hash = {sha256 = function() return id end},
    try = function(t) local ok, err = pcall(t[1]); if not ok then t[2](err) end end,
    catch = function(t) return t[1] end,
}
setmetatable(env, {__index = _G})
local function import(module)
    if not cache[module] then
        local scope = setmetatable({}, {__index = env})
        local chunk = assert(loadstring(assert(modules[module], module), module))
        setfenv(chunk, scope)()
        cache[module] = scope
    end
    return cache[module]
end
env.import = import
cache["core.project.config"] = {get = function(k) return ({mode=mode, plat=plat, arch=arch})[k] end}
local service = {name=name, tools=false, debug_features=mode=="debug", mode=mode, required_vendor_groups={},
    enabled=false, product_enabled=false, mono=false, gde=false, engine_tests=false}
local selection = {name=name, platform=plat, mode=mode, enabled=false, product_enabled=false,
    modules={"bcdec", "jpg", "mp3"}, sources={"modules/mp3/demo.cpp"}, module_inputs_ready=true, service_profile=service}
cache.native_module_graph = {describe = function() return selection end}
local graph = import("graph")
graph.profile = function() return {name=comparison, tools=false, debug_features=mode=="debug", mode=mode} end
local api = "platform/register_platform_apis.gen.cpp"
local first = {"main/main.cpp", "modules/mp3/demo.cpp", "modules/register_module_types.gen.cpp", api}
graph.native_firstparty = function() return table.copy(first) end
local entry = windows and "platform/windows/godot_windows.cpp" or "platform/linuxbsd/godot_linuxbsd.cpp"
local shim, resource = "platform/windows/cpu_feature_validation.c", "platform/windows/godot_res_template.rc"
local desktop = windows and {entry, shim, resource} or {entry, "platform/linuxbsd/wayland/display_server_wayland.cpp"}
local protocol = "platform/linuxbsd/wayland/protocol/demo.gen.c"
local generated = windows and {} or {protocol}
local function absolute(list)
    local files = {}
    for _, rel in ipairs(list) do files[#files+1] = join(mirror, rel) end
    return files
end
cache.spec = {describe = function(_, _, root, output, opts)
    assert(root == mirror and output == mirror and opts.accesskit == false and opts.wayland == (not windows))
    return {input_root=original, compile_root=mirror, arch="x86_64", graphics="vulkan",
        defines={"VULKAN_ENABLED"}, includedirs={}, links={}, sources=absolute(desktop), generated_sources=absolute(generated)}
end}
local names = {"bcdec","brotli","clipper2","fsr2","jpeg-12","jpeg-8","jpeg-common","libpng","misc","pcre2",
    "qoa","re-spirv","sdl","spirv-reflect","volk","vulkan-allocator","zlib","zstd"}
local recipes = {}
for _, key in ipairs(names) do
    local bits = key:match("^jpeg%-(%d+)$")
    local file = join(mirror, "vendor", (bits and "jpeg" or key) .. ".c")
    present[file] = true
    recipes[key] = {name=key, files={file}, includedirs={}, defines=bits and {"BITS_IN_JSAMPLE=" .. bits} or {},
        cxflags=windows and {"/d2archSSE42"} or {"-msse4.2", "-mpopcnt"}}
end
local zstd_assembly = join(mirror, "thirdparty/zstd/decompress/huf_decompress_amd64.S")
if not windows then
    table.insert(recipes.zstd.files, zstd_assembly)
    present[zstd_assembly] = true
end
recipes.bcdec = {name="bcdec", files={}, headeronly=true, headers={"/fixture/bcdec.h"}, exports={defines={"FIXTURE_HEADER"}}}
present["/fixture/bcdec.h"] = true
cache.vendor = {validate = function() return recipes end}
local sources = table.join(first, desktop, generated)
for _, rel in ipairs(sources) do present[join(original,rel)], present[join(mirror,rel)] = true, true end
local header = "modules/modules_enabled.gen.h"
for _, rel in ipairs({header,"thirdparty/icu4c/icudata.gen.h",(protocol:gsub("%.c$", ".h"))}) do
    present[join(mirror,rel)] = true
end
local fingerprints = {}
for _, rel in ipairs({"COPYRIGHT.txt","LICENSE.txt","thirdparty/README.md","inventory.json"}) do
    fingerprints[rel:match("[^/]+$")] = id
    present[rel=="inventory.json" and "/fixture/egp-tools/xmake/dependencies/inventory.json" or join(original,rel)] = true
end
local core = {name=name, platform=plat, mode=mode, product_enabled=false, modules=selection.modules,
    configuration_id=id, generation_status="complete", input_sha256=fingerprints, outputs={api},
    produced_outputs={api}, missing_outputs={}}
local manifest = {schema=1, name=name, platform=plat, comparison=comparison, mode=mode, parity=true,
    enabled=false, product_enabled=false, startup_verified=false, status="listed_inputs_present",
    entry=entry, entry_symbol=windows and "ShimMainCRTStartup" or "main", firstparty=first, sources=sources,
    generated_sources=table.join({first[3], api},generated), missing_generated={}, missing_authored={},
    core_generation_status="complete", core_configuration_id=id, core_produced_count=1, core_missing_count=0,
    core_deferred_jobs={}}
if windows then
    manifest.shim, manifest.resource = shim, resource
    manifest.required_shim_flag, manifest.required_entry_flag = "/arch:SSE2", "/ENTRY:ShimMainCRTStartup"
end
if case=="partial" then
    present[join(mirror,header)] = nil
    manifest.status, manifest.missing_generated = "missing_generated", {header}
end
local layout = {workspace="/fixture", original=original, source=mirror, generated=mirror, bin="/fixture/bin"}
local plan = import("native_product_plan").describe(layout, selection,
    {arch=arch, core_configuration_id=id, source_manifest=manifest}, core)
assert(plan.status=="described" and plan.source_manifest_matched, plan.reason)
assert(#plan.missing_generated == (case=="partial" and 1 or 0))
local verified = {plan=plan, core_configuration_id=id, source_manifest=manifest, vendor_groups=names,
    compile_eligible=true, mirror_verified=true, generated_verified=true, platform_verified=true,
    vendor_exports_verified=true, vendor_inputs_verified=true}
if case=="missing_vendor" then present[recipes.zstd.files[1]] = nil end
if case=="missing_unit" then present[join(mirror,entry)] = nil end

local callbacks = {}
local ok, result = pcall(import("native_object_plan").register, plan, verified, function(owner, configure, expected_id)
    assert(expected_id == id)
    callbacks[#callbacks+1] = {owner=owner, configure=configure}
end)
if case=="partial" or case=="missing_vendor" or case=="missing_unit" then
    local reason = ({partial="Incomplete native object inventory", missing_vendor="Missing or repeated vendor source",
        missing_unit="Duplicate, incomplete or missing product unit"})[case]
    assert(not ok and #callbacks==0 and tostring(result):find(reason,1,true), tostring(result))
    return
end
assert(ok, result)
assert(#callbacks==#names and #result==#callbacks)
local function capture(owner)
    local t = {tags={}, files={}, configs={}, sets={}, adds={}}
    function t:name() return owner end
    function t:kind() return "object" end
    function t:plat() return plat end
    function t:arch() return arch end
    function t:is_plat(p) return p==plat end
    function t:get(k) return nil end
    function t:data(k) return self.tags[k] end
    function t:data_set(k,v) self.tags[k]=v end
    function t:set(k,...) self.sets[k]={...} end
    function t:fileconfig_set(k,v) self.configs[k]=v end
    function t:add(k,...)
        if k=="files" then self.files[#self.files+1]=select(1,...); return end
        assert(k~="deps" and k~="links" and k~="ldflags")
        self.adds[k]=self.adds[k] or {}
        for _,v in ipairs({...}) do
            if type(v)=="table" then append(self.adds[k],v) else table.insert(self.adds[k],v) end
        end
    end
    return t
end

-- Translate only the recorded target/file settings into synthetic driver switches.
local function project(t, kind, options)
    if kind=="rc" then return {} end
    if kind=="as" then return {"-c", "-m64"} end
    local flags = {"-c", (windows or t.sets.optimize[1]=="faster") and "-O2" or "-O3"}
    local standards = {c17="/std:c17", clatest="/std:clatest", cxx17="/std:c++17",
        gnuxx17="-std=gnu++17", gnuxx20="-std=gnu++20", cxx20="/std:c++20"}
    if windows then
        table.insert(flags, "/" .. t.sets.runtimes[1])
        table.insert(flags, assert(standards[t.sets.languages[kind=="cc" and 1 or 2]]))
    elseif kind=="cxx" then
        table.insert(flags, assert(standards[t.sets.languages[1]]))
    end
    for _, settings in ipairs({t.adds,options}) do
        for _, value in ipairs(settings.defines or {}) do table.insert(flags,"-D"..value) end
        append(flags, settings.cxflags)
        append(flags, settings[kind=="cc" and "cflags" or "cxxflags"])
    end
    return flags
end

local records, mp3_flags = {}, nil
for i, callback in ipairs(callbacks) do
    local owner = i==#names and "egp-native-product-objects" or "egp-native-vendor-" .. names[i+1]
    assert(result[i]==owner and callback.owner==owner)
    local target = capture(owner)
    callback.configure(target)
    local batches, by_kind = {}, {}
    for index, file in ipairs(target.files) do
        local options = assert(target.configs[relative(file,"/fixture")])
        assert(options.always_added)
        local kind
        if file == zstd_assembly then
            assert(not windows and owner == "egp-native-vendor-zstd" and index == #target.files)
            kind = "as"
        else
            kind = file:match("%.rc$") and "rc" or (file:match("%.cpp$") and "cxx" or "cc")
        end
        if not by_kind[kind] then
            by_kind[kind]={sourcekind=kind, sourcefiles={}, objectfiles={}, flags={}}
            if kind == "as" then
                by_kind[kind].driver = "gcc"
                by_kind[kind].arch = arch
                by_kind[kind].language = "assembler-with-cpp"
            end
            table.insert(batches,by_kind[kind])
        end
        local batch = by_kind[kind]
        local flags = project(target,kind,options)
        if file==join(mirror,first[2]) then
            assert(options~=plan.platform_plan.units[2].options and table.contains(options.defines,"DR_MP3_ONLY_MP3"))
            assert(table.contains(flags,"-DFIXTURE_HEADER"))
            mp3_flags=flags
        end
        if file==join(mirror,shim) then assert(options.cxflags[1]=="/arch:SSE2") end
        table.insert(batch.sourcefiles,file)
        table.insert(batch.objectfiles,owner.."/"..index..".o")
        table.insert(batch.flags,flags)
    end
    records[i]={name=owner,kind="object",platform=plat,arch=arch,mode=mode,core_configuration_id=id,
        family=windows and "msvc" or "gcc",batches=batches}
end
assert(mp3_flags)
local expected
if case=="abi" then
    table.insert(mp3_flags,windows and "/MD" or "-m32")
    expected=windows and "Wrong Windows CRT" or "Wrong optimization or ABI"
elseif case=="vendor_order" then
    records[1],records[2]=records[2],records[1]
    expected="Wrong native object owner"
elseif case=="lost_define" then
    table.insert(mp3_flags,"-UDR_MP3_ONLY_MP3")
    expected="Missing or overridden compiler define"
elseif case=="shared_output" then
    records[2].batches[1].objectfiles[1]=records[1].batches[1].objectfiles[1]
    expected="Repeated native object output"
end
local receipt
local checked, err = pcall(function() receipt=import("native_object_commands").check(plan,records) end)
if expected then
    assert(not checked and receipt==nil and tostring(err):find(expected,1,true),tostring(err))
else
    assert(checked,err)
    assert(receipt.core_configuration_id==id and receipt.targets==#names)
    local assembly_count = windows and 0 or 1
    local resource_count = windows and 1 or 0
    assert(receipt.resources == resource_count)
    assert(receipt.compiled == #sources + #names - 1 + assembly_count - resource_count)
    assert(receipt.product_enabled==false and receipt.startup_verified==false and receipt.link_verified==false)
end
