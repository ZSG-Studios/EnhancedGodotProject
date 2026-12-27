-- Unregistered. A future isolated root branch must include only this fragment.
-- Even loading the module inventory checks hashes across the vendor manifest.
if os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") ~= "1" then return end
if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" or os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1" then
    raise("Jolt smoke requires a separate standalone graph")
end

local root = path.absolute(path.join(os.scriptdir(), "../.."))
local engine = path.join(root, "egp-engine")
local world = path.join(engine, "core/egp_world")
local fixture = path.join(root, "egp-validation/tests/native_world/jolt_smoke.cpp")
local recipes = path.join(root, "egp-tools/xmake/dependencies")

-- One target gives the solver, fixture and adapters identical C++ and CRT settings.
target("egp-jolt-smoke")
    set_kind("binary")
    set_default(false)
    set_group("native/jolt")
    set_languages("cxx23")
    set_exceptions("cxx")
    add_defines("NDEBUG")
    add_includedirs(engine)
    if is_plat("linux") then
        set_toolchains("gcc")
        add_cxxflags("-pthread", "-fPIE", "-fno-fast-math", "-ffp-contract=off", {force = true})
        add_ldflags("-pthread", "-pie", {force = true})
    elseif is_plat("windows") then
        set_toolchains("msvc")
        set_runtimes("MD")
        add_defines("NOMINMAX")
        add_cxxflags("/Zc:preprocessor", "/Zc:__cplusplus", "/permissive-", "/utf-8",
                     "/bigobj", "/fp:strict", {force = true})
    end

    on_load(function (target)
        local config = import("core.project.config")
        local plat, arch = target:plat(), target:arch()
        assert(config.get("mode") == "release" and os.host() == plat and
               ((plat == "windows" and arch == "x64") or (plat == "linux" and arch == "x86_64")),
               "Jolt smoke requires native Windows x64 or Linux x86_64 release")
        for _, file in ipairs({fixture,
                               path.join(world, "world.cpp"),
                               path.join(world, "fixed_step.cpp"),
                               path.join(world, "physics_pose.cpp"),
                               path.join(world, "jolt_step.cpp"),
                               path.join(world, "jolt_participant.cpp"),
                               path.join(world, "runtime_restore.cpp"),
                               path.join(world, "scheduler.cpp"),
                               path.join(world, "system_graph.cpp"),
                               path.join(world, "checkpoint.cpp"),
                               path.join(world, "component_snapshot.cpp"),
                               path.join(world, "component_store.cpp"),
                               path.join(world, "type_registry.cpp"),
                               path.join(world, "tag_snapshot.cpp"),
                               path.join(world, "sparse_tags.cpp"),
                               path.join(world, "level_transition.cpp"),
                               path.join(world, "cell_lifecycle.cpp"),
                               path.join(world, "documents.cpp"),
                               path.join(world, "world_runtime.cpp"),
                               path.join(world, "lifecycle.cpp")}) do
            assert(os.isfile(file), "Missing Jolt smoke input " .. file)
            target:add("files", file)
        end

        -- Fail before vendor selection if a partial checkout lacks the inline
        -- cases or the adapter interface. These headers add no translation units.
        for _, header in ipairs({path.join(path.directory(fixture), "jolt_step_cases.h"),
                                 path.join(path.directory(fixture), "jolt_lifetime_cases.h"),
                                 path.join(path.directory(fixture), "jolt_restored_cases.h"),
                                 path.join(path.directory(fixture), "jolt_live_cases.h"),
                                 path.join(path.directory(fixture), "restored_transfer_cases.h"),
                                 path.join(world, "jolt_step.h"),
                                 path.join(world, "jolt_participant.h"),
                                 path.join(world, "physics_participant.h"),
                                 path.join(world, "world.h"),
                                 path.join(world, "fixed_step.h"),
                                 path.join(world, "physics_pose.h"),
                                 path.join(world, "transform.h"),
                                 path.join(world, "runtime_restore.h"),
                                 path.join(world, "scheduler.h"),
                                 path.join(world, "system_graph.h"),
                                 path.join(world, "checkpoint.h"),
                                 path.join(world, "component_snapshot.h"),
                                 path.join(world, "component_state.h"),
                                 path.join(world, "component_store.h"),
                                 path.join(world, "type_registry.h"),
                                 path.join(world, "tag_snapshot.h"),
                                 path.join(world, "sparse_tags.h"),
                                 path.join(world, "runtime_tag_policy.h"),
                                 path.join(world, "level_transition.h"),
                                 path.join(world, "cell_resume.h"),
                                 path.join(world, "cell_link_values.h"),
                                 path.join(world, "authoring_reference.h"),
                                 path.join(world, "document_history.h"),
                                 path.join(world, "cell_lifecycle.h"),
                                 path.join(world, "documents.h"),
                                 path.join(world, "field_migration.h"),
                                 path.join(world, "tick_schedule.h"),
                                 path.join(world, "world_runtime.h"),
                                 path.join(world, "lifecycle.h")}) do
            assert(os.isfile(header), "Missing Jolt smoke header " .. header)
            target:add("headerfiles", header)
        end
        local modules = import("engine_modules", {rootdir = recipes})
        local groups = modules.source_groups(engine, plat, "x86_64", "release",
                                             {workspace = root, editor = false, validate = true})
        local solver
        for _, group in ipairs(groups) do
            if group.name == "jolt-physics" then solver = group end
        end
        assert(solver and #solver.files == 125, "Review changed Jolt smoke source inventory")
        local abi = "JPH_CROSS_PLATFORM_DETERMINISTIC JPH_USE_SSE4_1 JPH_USE_SSE4_2"
        local isa = plat == "windows" and "/d2archSSE42" or "-msse4.2 -mpopcnt"
        assert(table.concat(solver.defines, " ") == abi and table.concat(solver.exports.defines, " ") == abi
               and table.concat(solver.cxflags, " ") == isa and #solver.cxxflags == 0,
               "Review changed Jolt compiler or consumer ABI")
        target:add("defines", solver.defines)
        target:add("includedirs", solver.includedirs)
        for _, flag in ipairs(solver.cxflags) do target:add("cxflags", flag, {force = true}) end
        for _, file in ipairs(solver.files) do target:add("files", file) end
    end)

    before_build(function ()
        assert(os.getenv("EGP_ALLOW_HEAVY_JOLT_BUILD") == "1",
               "Reserve the heavy build lane before compiling the Jolt solver")
    end)
target_end()
