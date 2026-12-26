-- Loaded by the root in the standalone World profile, before the product rules.
local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")

local function world_target()
    set_default(false)
    set_group("native/world")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_includedirs(engine)
    if is_plat("linux") then
        add_cxxflags("-pthread")
    elseif is_plat("windows") then
        set_runtimes(is_mode("debug") and "MDd" or "MD")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "World proof requires native Windows x64 or Linux x86_64")
    end)
end

target("egp-world")
    set_kind("static")
    world_target()
    add_files(path.join(world, "world.cpp"), path.join(world, "scheduler.cpp"))
target_end()

target("egp-world-headless")
    set_kind("binary")
    world_target()
    add_files(path.join(root, "egp-validation/tests/native_world/main.cpp"))
    add_deps("egp-world")
    if is_plat("linux") then
        add_ldflags("-pthread")
    end
target_end()
