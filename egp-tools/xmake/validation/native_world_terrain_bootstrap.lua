-- Isolated WorldRuntime and terrain service startup trial.
local root = path.absolute(path.join(os.scriptdir(), "../../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")
local generated = get_config("egp_generated_root") or path.join(root, ".egp-data")
local output = path.join(generated, "build/xmake/$(plat)/$(arch)/$(mode)/validation/terrain-bootstrap")

target("egp-world-terrain-bootstrap")
    set_kind("binary")
    set_default(false)
    set_languages("cxx23")
    set_exceptions("cxx")
    set_targetdir(output)
    set_objectdir(path.join(output, ".objs"))
    set_dependir(path.join(output, ".deps"))
    add_includedirs(engine)
    add_files(
        path.join(world, "world.cpp"),
        path.join(world, "type_registry.cpp"),
        path.join(world, "component_store.cpp"),
        path.join(world, "component_snapshot.cpp"),
        path.join(world, "sparse_tags.cpp"),
        path.join(world, "tag_snapshot.cpp"),
        path.join(world, "checkpoint.cpp"),
        path.join(world, "lifecycle.cpp"),
        path.join(world, "fixed_step.cpp"),
        path.join(world, "scheduler.cpp"),
        path.join(world, "system_graph.cpp"),
        path.join(world, "world_runtime.cpp"),
        path.join(fixtures, "terrain_bootstrap.cpp"))
    add_headerfiles(
        path.join(world, "world.h"),
        path.join(world, "type_registry.h"),
        path.join(world, "component_store.h"),
        path.join(world, "component_state.h"),
        path.join(world, "component_snapshot.h"),
        path.join(world, "sparse_tags.h"),
        path.join(world, "runtime_tag_policy.h"),
        path.join(world, "tag_snapshot.h"),
        path.join(world, "checkpoint.h"),
        path.join(world, "world_runtime.h"),
        path.join(world, "fixed_step.h"),
        path.join(world, "system_graph.h"),
        path.join(world, "scheduler.h"),
        path.join(world, "lifecycle.h"),
        path.join(world, "terrain_identity.h"),
        path.join(world, "terrain_sampler.h"),
        path.join(world, "terrain_service.h"),
        path.join(world, "terrain_regeneration.h"),
        path.join(world, "physics_participant.h"),
        path.join(world, "utility_selection.h"),
        path.join(fixtures, "terrain_identity_cases.h"),
        path.join(fixtures, "terrain_regeneration_cases.h"),
        path.join(fixtures, "terrain_bootstrap_cases.h"))
    if is_plat("linux") then
        add_cxxflags("-pthread")
        add_ldflags("-pthread")
    elseif is_plat("windows") then
        set_runtimes("MT")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    add_deps("egp-vendor-fastnoise2")
    on_load(function (target)
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")),
            "Terrain bootstrap requires native Windows x64 or Linux x86_64")
    end)
    before_build(function (target)
        local vendor = target:dep("egp-vendor-fastnoise2")
        local prefix = vendor:data("egp.vendor.prefix")
        assert(prefix, "FastNoise2 producer did not complete")
        local adapter = import("adapter", {rootdir = path.join(root, "egp-tools/xmake/dependencies")})
        local layout = adapter.attach(target, "fastnoise2", adapter.options(vendor))
        assert(layout.prefix == prefix and os.isfile(layout.receipt),
               "Terrain bootstrap trial requires the matching FastNoise2 producer receipt")
    end)
target_end()
