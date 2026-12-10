-- Import from callbacks: import("adapter", {rootdir = <this directory>}).
-- No network, no first-party CMake delegation, no live addon installation.
local adapter_module_root=os.scriptdir()

local function selected_jobs()
    import("core.base.option")
    return tonumber(option.get("jobs")) or os.cpuinfo("ncpu")
end
-- The engine's warning flags for one platform, read from egp-engine/xmake/warnings.lua of this
-- source tree through its own apply(target) with a recording target, so that file stays the one source.
function warning_flags(plat)
    local recorded = {c = {}, cxx = {}}
    local data = {}
    local stub = {
        data = function (self, key) return data[key] end,
        data_set = function (self, key, value) data[key] = value end,
        is_plat = function (self, value) return value == plat end,
        add = function (self, kind, flags)
            flags = type(flags) == "table" and flags or {flags}
            for _, lang in ipairs(kind == "cxflags" and {"c", "cxx"} or kind == "cflags" and {"c"} or kind == "cxxflags" and {"cxx"} or {}) do
                table.join2(recorded[lang], flags)
            end
            assert(kind == "cxflags" or kind == "cflags" or kind == "cxxflags", "warnings.lua adds an unexpected " .. kind)
        end}
    import("warnings", {rootdir = path.join(adapter_module_root, "../../../egp-engine/xmake"), anonymous = true}).apply(stub)
    assert(#recorded.c > 0 and #recorded.cxx > 0, "warnings.lua gave no warning flags for " .. plat)
    return recorded
end

function arguments(name, opt)
    opt = opt or {}
    local root = opt.root or os.projectdir()
    local args = {path.join(root, "egp-tools/xmake/dependencies/runner.py"), name,
        "--root", root, "--plat", opt.plat or os.host(), "--arch", opt.arch or os.arch(),
        "--mode", opt.mode or "debug", "--jobs", tostring(opt.jobs or selected_jobs()),
        "--precision", opt.precision or "single"}
    table.join2(args,{"--xmake",opt.xmake or os.programfile()})
    if opt.data_root then table.join2(args,{"--data-root",opt.data_root}) end
    if opt.disable_simd then table.join2(args, {"--disable-simd"}) end
    local warnings = opt.warnings or warning_flags(opt.plat or os.host())
    for _, flag in ipairs(warnings.c) do table.insert(args, "--warning-c=" .. flag) end
    for _, flag in ipairs(warnings.cxx) do table.insert(args, "--warning-cxx=" .. flag) end
    for _, key in ipairs({"runtime", "cc", "cxx", "cflags", "cxxflags", "cmake"}) do
        if opt[key] then
            -- A flag value may itself begin with '-' or look like a runner option.
            -- Keep the exact string attached to its option for argparse.
            if key == "cflags" or key == "cxxflags" then table.insert(args, "--" .. key .. "=" .. opt[key])
            else table.join2(args, {"--" .. key, opt[key]}) end
        end
    end
    -- Same roots as the egp.pathmap rule: vendor objects carry no host paths.
    for _, entry in ipairs(opt.prefix_map or {}) do
        table.join2(args, {"--prefix-map=" .. entry[1] .. "=" .. entry[2]})
    end
    for _, definition in ipairs(opt.defines or {}) do
        table.join2(args, {"--define", definition})
    end
    return args
end

function plan(name, opt)
    import("core.base.json")
    local args = arguments(name, opt)
    table.insert(args, "--plan")
    return json.decode(os.iorunv((opt or {}).python or (is_host("windows") and "python" or "python3"), args))
end

function build(name, opt)
    local layout = plan(name, opt)
    os.vrunv((opt or {}).python or (is_host("windows") and "python" or "python3"), arguments(name, opt))
    return layout.prefix
end

function options(target)
    import("core.project.config")
    local root=target:data("egp.workspace.root") or config.get("egp_workspace") or path.absolute(path.join(adapter_module_root,"../../.."))
    root=path.normalize(path.absolute(root))
    local layout=import("layout",{rootdir=path.join(adapter_module_root,"..")})
    local data_root=layout.generated_root(root,config.get("egp_generated_root"))
    local prefix_map={{root, "egp"}, {data_root, "egp-data"}}
    if config.builddir then
        table.insert(prefix_map, {path.normalize(path.absolute(config.builddir(), root)), "egp-build"})
    end
    return {root = root, data_root=data_root, prefix_map=prefix_map, plat = target:plat(), arch = target:arch(),
        mode = config.get("mode") or "debug", precision = config.get("egp_precision") or "single", jobs = selected_jobs(),
        python = config.get("egp_python")}
end

-- What a consumer links by name from a vendor prefix. Only libraries linked by name get the prefix's
-- lib directory: glaze is header-only and FastNoise2 links its receipt's full paths, so neither gets a
-- link directory that may not exist.
function link_plan(name, mode, prefix)
    local library = ({box2d = "box2d", box3d = "box3d", opus = "opus"})[name]
    if not library then return {linkdirs = {}, links = {}} end
    if (mode or "debug") == "debug" and (name == "box2d" or name == "box3d") then library = library .. "d" end
    return {linkdirs = {path.join(prefix, "lib")}, links = {library}}
end

function attach(target, name, opt)
    opt = opt or options(target)
    local layout = plan(name, opt)
    target:add("includedirs", path.join(layout.prefix, "include"), {public = true})
    local linking = link_plan(name, opt.mode, layout.prefix)
    for _, dir in ipairs(linking.linkdirs) do target:add("linkdirs", dir, {public = true}) end
    for _, library in ipairs(linking.links) do target:add("links", library, {public = true}) end
    local library = linking.links[1]
    if opt.precision == "double" and (name == "box2d" or name == "box3d") then
        target:add("defines", name:upper() .. "_DOUBLE_PRECISION", {public = true})
    end
    if opt.disable_simd and (name == "box2d" or name == "box3d") then
        target:add("defines", name:upper() .. "_DISABLE_SIMD", {public = true})
    end
    if name == "fastnoise2" then target:add("defines", "FASTNOISE_STATIC_LIB", {public = true}) end
    if name == "fastnoise2" and os.isfile(layout.receipt) then
        import("core.base.json")
        local receipt=json.loadfile(layout.receipt)
        assert(receipt.state=="DONE" and receipt.library_outputs and #receipt.library_outputs==3,
            "FastNoise2 requires successful exact-pin producer receipt with all three transitive vendor targets")
        for _,item in ipairs(receipt.library_outputs) do
            if not item.interface_only then target:add("links",path.join(layout.prefix,item.path),{public=true}) end
        end
        target:add("defines",receipt.consumer_defines or {},{public=true})
    end
    if opt.plat == "linux" and library then target:add("syslinks", "m", {public = true}) end
    return layout
end

function attach_private(target, name, opt)
    local layout = attach(target, name, opt)
    target:add("includedirs", layout.private_includedirs)
    target:add("defines", layout.private_defines)
    if #layout.private_cflags > 0 then target:add("cflags", layout.private_cflags, {force=true}) end
    return layout
end
