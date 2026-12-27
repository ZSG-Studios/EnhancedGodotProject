-- Standalone lifecycle trial, selected by target name only.
local root = path.absolute(path.join(os.scriptdir(), "../../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixtures = path.join(root, "egp-validation/tests/native_world")
local generated = get_config("egp_generated_root") or path.join(root, ".egp-data")
local output = path.join(generated, "build/xmake/$(plat)/$(arch)/$(mode)/validation")

target("egp-test-utility-terrain")
    set_kind("binary")
    set_default(false)
    set_languages("cxx23")
    set_exceptions("cxx")
    set_targetdir(output)
    set_objectdir(path.join(output, ".objs/egp-test-utility-terrain"))
    set_dependir(path.join(output, ".deps/egp-test-utility-terrain"))
    add_includedirs(engine)
    add_files(path.join(world, "lifecycle.cpp"), path.join(fixtures, "utility_terrain.cpp"))
    add_headerfiles(path.join(world, "lifecycle.h"), path.join(world, "utility_selection.h"),
                    path.join(world, "terrain_sampler.h"), path.join(world, "terrain_service.h"),
                    path.join(fixtures, "utility_terrain_cases.h"),
                    path.join(fixtures, "terrain_service_selection_cases.h"),
                    path.join(fixtures, "terrain_service_refusal_cases.h"))
    if is_plat("windows") then
        set_runtimes("MT")
        add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
    end
    add_deps("egp-vendor-fastnoise2")
    before_build(function (target)
        -- The fenced producer owns the build. Reuse its exact layout and exports.
        local vendor = target:dep("egp-vendor-fastnoise2")
        local prefix = vendor:data("egp.vendor.prefix")
        assert(prefix, "FastNoise2 producer did not complete")
        local adapter = import("adapter", {rootdir = path.join(root, "egp-tools/xmake/dependencies")})
        local layout = adapter.attach(target, "fastnoise2", adapter.options(vendor))
        assert(layout.prefix == prefix and os.isfile(layout.receipt),
               "Terrain trial requires the matching FastNoise2 producer receipt")
    end)
target_end()
