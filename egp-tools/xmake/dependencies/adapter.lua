-- Import from callbacks: import("adapter", {rootdir = <this directory>}).
-- No network, no first-party CMake delegation, no live addon installation.
local adapter_module_root=os.scriptdir()

local function selected_jobs()
    import("core.base.option")
    return tonumber(option.get("jobs")) or os.cpuinfo("ncpu")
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
    for _, key in ipairs({"runtime", "cc", "cxx", "cflags", "cxxflags", "cmake", "archive"}) do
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

function attach(target, name, opt)
    opt = opt or options(target)
    local layout = plan(name, opt)
    target:add("includedirs", path.join(layout.prefix, "include"), {public = true})
    target:add("linkdirs", path.join(layout.prefix, "lib"), {public = true})
    local library = ({box2d = "box2d", box3d = "box3d", opus = "opus", duckdb = "duckdb"})[name]
    if library then
        if (opt.mode or "debug") == "debug" then
            if name == "box2d" or name == "box3d" then library = library .. "d" end
            if name == "fastnoise2" then library = library .. "D" end
        end
        target:add("links", library, {public = true})
    end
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
    -- GPUI qualification intentionally contributes headers/source paths only.
    -- Worker2 owns the C11/C++20 native groups, host seams and platform links.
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
