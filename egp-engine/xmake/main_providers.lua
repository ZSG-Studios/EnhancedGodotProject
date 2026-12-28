local helpers = os.scriptdir()
local units = {
    "core/egp_world/bridge/provider/project_entry.cpp",
    "core/egp_world/bridge/provider/session_bridge.cpp",
    "core/egp_world/bridge/provider/editor_mixed.cpp",
    "core/egp_world/bridge/provider/editor_document_host.cpp",
    "core/egp_world/change_set.cpp",
    "core/egp_world/component_store.cpp",
    "core/egp_world/document_history.cpp",
    "core/egp_world/documents.cpp",
    "core/egp_world/editor_session.cpp",
    "core/egp_world/fixed_step.cpp",
    "core/egp_world/hierarchy.cpp",
    "core/egp_world/inspector.cpp",
    "core/egp_world/lifecycle.cpp",
    "core/egp_world/manipulation.cpp",
    "core/egp_world/play_session.cpp",
    "core/egp_world/presentation.cpp",
    "core/egp_world/query.cpp",
    "core/egp_world/scheduler.cpp",
    "core/egp_world/session_host_60.cpp",
    "core/egp_world/session_host.cpp",
    "core/egp_world/session_pump.cpp",
    "core/egp_world/sparse_tags.cpp",
    "core/egp_world/standalone.cpp",
    "core/egp_world/system_graph.cpp",
    "core/egp_world/tag_snapshot.cpp",
    "core/egp_world/transform.cpp",
    "core/egp_world/type_registry.cpp",
    "core/egp_world/viewport_controller.cpp",
    "core/egp_world/viewport_selection.cpp",
    "core/egp_world/world_runtime.cpp",
    "core/egp_world/world.cpp",
}

target("egp-selected-world-objects")
    set_kind("object")
    set_default(false)
    set_policy("build.ccache", false)
    add_deps("egp-engine-generated")
    add_defines("EGP_SELECTED_DESKTOP")
    if is_plat("windows") then
        set_languages("cxx23")
        set_runtimes("MT")
        add_defines("_HAS_EXCEPTIONS=0")
        add_cxxflags("/EHs-c-", "/permissive-", "/fp:strict", "/Zc:__cplusplus",
                     "/Zc:preprocessor", "/Zc:lambda", "/utf-8", {force = true})
    else
        set_languages("gnuxx23")
        add_cxxflags("-pipe", "-fno-exceptions", "-fPIE", "-fvisibility=hidden",
                     "-msse4.2", "-ffp-contract=off", "-pthread", {force = true})
    end
    on_load(function (target)
        local graph = import("graph", {rootdir = helpers})
        local paths = import("paths", {rootdir = helpers})
        local config = import("core.project.config")
        local plat, arch = target:plat(), target:arch()
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")), "native desktop only")
        assert(graph.profile().tools and not config.get("egp_engine_tests"), "editor only")
        local p = graph.layout(target)
        target:set("objectdir", path.join(p.base, "objects", target:name()))
        target:set("dependir", path.join(p.base, "dependencies", target:name()))
        target:set("optimize", graph.optimization(plat))
        assert(p.generated == p.source, "World requires the generated engine mirror")
        local platform = import("spec", {rootdir = path.join(p.workspace, "egp-tools/xmake/platforms")})
        local spec = platform.describe(plat, graph.architecture(target), p.source, p.generated, {
            workspace = p.workspace, input_root = p.original, graphics = config.get("egp_graphics"),
            x11 = config.get("egp_x11"), wayland = config.get("egp_wayland"),
            accesskit = config.get("egp_accesskit"),
            accesskit_sdk = config.get("egp_accesskit_sdk") or os.getenv("EGP_ACCESSKIT_SDK")})
        target:add("defines", graph.definitions(plat), spec.defines)
        target:add("includedirs", graph.includes(p.source), spec.includedirs)
        target:add("includedirs", path.join(p.source, "core/egp_world/bridge/caller"))
        if spec.cxflags then target:add("cxflags", spec.cxflags, {force = true}) end
        for _, rel in ipairs(units) do
            paths.add_source(target, path.join(p.source, rel), graph.file_options(rel, p.source, plat))
        end
    end)
target_end()
