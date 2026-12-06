-- First-party native fixture graph. Vendor headers are consumed without a legacy build.
local root = path.absolute(path.join(os.scriptdir(), "../../.."))
local validation_script = path.join(os.scriptdir(), "validate.py")
for _, key in ipairs({"project", "editor", "checks", "bindings", "pwsh"}) do
    option("egp_validation_" .. key)
        set_showmenu(true)
        set_description("Explicit validation " .. key .. " input (runtime requires project, editor and checks)")
    option_end()
end

option("egp_validation_runtime_only")
    set_default(false)
    set_showmenu(true)
    set_description("Explicit authored runtime-only validation fixture mode")
option_end()

local fixture_names = {}
for _, fixture in ipairs({{"glaze", "test_glaze.cpp"}, {"glaze-formats", "test_glaze_formats.cpp"}}) do
    local name = "egp-test-" .. fixture[1]
    table.insert(fixture_names, name)
    target(name)
        set_kind("binary")
        set_default(false)
        set_languages("cxx23")
        set_targetdir(path.join(root, ".egp-data/build/xmake/$(plat)/$(arch)/$(mode)/validation"))
        set_objectdir(path.join(root, ".egp-data/build/xmake/$(plat)/$(arch)/$(mode)/validation/.objs/" .. name))
        add_files(path.join(root, "egp-gde/gde-glaze/tests/" .. fixture[2]))
        add_includedirs(path.join(root, "egp-gde/gde-glaze/glaze/include"))
        if is_plat("windows") then add_cxxflags("/Zc:preprocessor", "/permissive-", {tools = "cl"}) end
    target_end()
end

option("egp_native_profile")
    set_default("all")
    set_values("all", "glaze")
    set_showmenu(true)
    set_description("Native fixture selection; all preserves physics/audio regressions")
option_end()

if (get_config("egp_native_profile") or "all") == "all" then
    local definitions = {}
    for _, name in ipairs({"body", "cast", "dynamictree", "joints", "shape", "simulation_regression", "world"}) do
        table.insert(definitions, {name = "box2d-" .. name, vendor = "box2d",
            files = {"egp-gde/gde-box2d/tests/native_" .. name .. "_test.cpp"}})
    end
    table.insert(definitions, {name = "box3d-integration", vendor = "box3d",
        files = {"egp-gde/gde-box3d/tests/box3d_integration_tests.cpp"}})
    table.insert(definitions, {name = "box3d-native", vendor = "box3d", files = {
        "egp-gde/gde-box3d/tests/native_api_test.cpp",
        "egp-gde/gde-box3d/src/native/box3d_native_core.cpp",
        "egp-gde/gde-box3d/src/native/box3d_native_core_body_shape.cpp",
        "egp-gde/gde-box3d/src/native/box3d_native_core_joints.cpp",
        "egp-gde/gde-box3d/src/spaces/box3d_live_snapshot.c"}})
    table.insert(definitions, {name = "opus", vendor = "opus", files = {"egp-gde/gde-opus/tests/test_opus.cpp"}})
    for _, definition in ipairs(definitions) do
        local name = "egp-test-" .. definition.name
        table.insert(fixture_names, name)
        target(name)
            set_kind("binary")
            set_default(false)
            set_languages("c17", "cxx17")
            set_targetdir(path.join(root, ".egp-data/build/xmake/$(plat)/$(arch)/$(mode)/validation"))
            set_objectdir(path.join(root, ".egp-data/build/xmake/$(plat)/$(arch)/$(mode)/validation/.objs/" .. name))
            add_deps("egp-vendor-" .. definition.vendor)
            for _, source in ipairs(definition.files) do add_files(path.join(root, source)) end
            add_includedirs(path.join(root, "egp-gde/gde-" .. definition.vendor .. "/src"))
            if definition.vendor == "box3d" then
                add_includedirs(path.join(root, "egp-gde/gde-box3d/box3d/src"))
            end
            if is_plat("linux") then add_syslinks("m", "pthread") end
            on_load(function (target)
                local adapter = import("adapter", {rootdir = path.join(root, "egp-tools/xmake/dependencies")})
                target:data_set("egp.workspace.root", root)
                local options = adapter.options(target)
                options.root = root
                local layout
                if definition.name == "box3d-native" then
                    layout = adapter.attach_private(target, definition.vendor, options)
                else layout = adapter.attach(target, definition.vendor, options) end
                if definition.vendor == "opus" then target:add("includedirs", path.join(layout.prefix, "include/opus")) end
            end)
        target_end()
    end
end

target("egp-native-tests")
    set_kind("phony")
    set_default(false)
    add_deps(table.unpack(fixture_names))
    on_build(function (target)
        local argv = {path.join(root, "egp-tools/xmake/validation/native.py"), "--root", root}
        for _, name in ipairs(fixture_names) do
            table.insert(argv, "--binary"); table.insert(argv, name)
            table.insert(argv, target:dep(name):targetfile())
        end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
    end)
target_end()

target("egp-validation")
    set_kind("phony")
    set_default(false)
    add_deps("egp-native-tests")
    on_build(function (target)
        local argv = {validation_script, "--root", root}
        local generated_root = get_config("egp_generated_root")
        if generated_root then table.insert(argv, "--generated-root"); table.insert(argv, generated_root) end
        local bindings = get_config("egp_validation_bindings")
        if bindings then table.insert(argv, "--bindings"); table.insert(argv, bindings) end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
    end)
    on_run(function (target)
        local argv = {validation_script, "--root", root, "--runtime"}
        local generated_root = get_config("egp_generated_root")
        if generated_root then table.insert(argv, "--generated-root"); table.insert(argv, generated_root) end
        local pwsh = get_config("egp_validation_pwsh")
        if pwsh then table.insert(argv, "--pwsh"); table.insert(argv, pwsh) end
        if get_config("egp_validation_runtime_only") then table.insert(argv, "--runtime-only") end
        for _, key in ipairs({"project", "editor", "checks"}) do
            local value = get_config("egp_validation_" .. key)
            assert(value, "runtime requires explicit --egp_validation_" .. key)
            table.insert(argv, "--" .. key); table.insert(argv, value)
        end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
    end)
target_end()

-- Independent generator consumer acceptance need not wait for engine/runtime fixtures.
target("egp-validation-bindings")
    set_kind("phony")
    set_default(false)
    on_build(function (target)
        local dll = get_config("egp_validation_bindings")
        assert(dll, "build egp-managed-csgen, then configure --egp_validation_bindings=<generated DLL>")
        local argv = {validation_script, "--root", root, "--bindings", dll}
        local generated_root = get_config("egp_generated_root")
        if generated_root then table.insert(argv, "--generated-root"); table.insert(argv, generated_root) end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
    end)
target_end()

-- Optional modules preserve their independent build entrypoints without adding
-- platform/vendor downloads, windows, or GPU work to the default native suite.
option("egp_validation_optional")
    set_default("none")
    set_values("none", "fastnoise2", "gpui", "duckdb")
    set_showmenu(true)
    set_description("Explicit optional native fixture to compile; run separately after platform qualification")
option_end()
local optional_fixture = get_config("egp_validation_optional") or "none"
if optional_fixture ~= "none" then
    -- Worker2 owns each native graph, including GPUI's private C/C++ core and
    -- DuckDB's first-party database implementation. Never redefine its targets.
    local checks = {gpui="egp-gpui-check", duckdb="egp-duckdb-check", fastnoise2="egp-fastnoise2-check"}
    target("egp-validation-optional")
        set_kind("phony")
        set_default(false)
        add_deps("egp-test-" .. optional_fixture)
        on_load(function (target)
            local contract = import("optional", {rootdir=path.join(root, "egp-tools/xmake/validation")})
            contract.validate(optional_fixture, target:plat(), target:arch(), get_config("egp_precision"), false)
        end)
        on_build(function (target)
            if optional_fixture == "duckdb" then
                local fixture=target:dep("egp-test-duckdb")
                local adapter=import("adapter", {rootdir=path.join(root,"egp-tools/xmake/dependencies")})
                local options=adapter.options(fixture); options.root=root
                local sdk=adapter.plan("duckdb", options)
                os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"),
                    {path.join(root,"egp-tools/xmake/validation/optional.py"),"stage-duckdb","--root",root,
                     "--sdk",sdk.prefix,"--output",fixture:targetdir(),"--arch",fixture:arch(),"--data-root",options.data_root})
            end
        end)
    target_end()
    target("egp-validation-optional-check")
        set_kind("phony")
        set_default(false)
        add_deps(checks[optional_fixture])
        before_build(function (target)
            local contract = import("optional", {rootdir=path.join(root, "egp-tools/xmake/validation")})
            contract.validate(optional_fixture, target:plat(), target:arch(), get_config("egp_precision"), true)
        end)
    target_end()
end

-- Explicit compatibility fixture is not a default native-suite dependency.
includes(path.join(root, "egp-engine/tests/compatibility_test/xmake.lua"))
