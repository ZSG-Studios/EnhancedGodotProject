-- Native first-party addon graph. Vendor native builds are separate adapters.
set_allowedplats("linux", "windows")
local root = path.directory(os.scriptdir())
local data_root = get_config("egp_generated_root") or path.join(root, ".egp-data")
includes("xmake/addons.lua")
includes("xmake/cpp-consumers.lua")
includes("gde-*/xmake.lua")

target("egp-base-native")
    set_kind("phony")
    set_default(false)
    add_deps("egp-addon-litenet", "egp-addon-friflo-ecs", "egp-addon-joltln-compat",
             "egp-addon-limboai", "egp-addon-opus")
target_end()

target("egp-base")
    set_kind("phony")
    set_default(false)
    add_deps("egp-base-native", "egp-managed-addon-gde-litenet", "egp-managed-addon-gde-friflo-ecs", "egp-managed-addon-gde-friflo-ln-compat")
target_end()

target("egp-addons-all")
    set_kind("phony")
    set_default(false)
    add_deps("egp-base", "egp-addon-glaze", "egp-addon-fastnoise2")
target_end()

-- Wrapper regeneration depends on the compiled native addon set, and hashes the
-- installed payload/editor/generator inputs before deciding whether to rerun.
for _, name in ipairs({"egp_bindings_prebuilt_inputs", "egp_bindings_prebuilt_inputs_sha256"}) do
    option(name)
        set_showmenu(true)
    option_end()
end
target("egp-addon-bindings")
    set_kind("phony")
    set_default(false)
    if not get_config("egp_bindings_prebuilt_inputs") then
        add_deps("egp-base-native", "egp-managed-csgen")
        if not get_config("egp_editor") then add_deps("egp-editor") end
    end
    on_load(function (target)
        assert(not get_config("egp_bindings_prebuilt_inputs_sha256") or get_config("egp_bindings_prebuilt_inputs"), "Prebuilt SHA256 requires its manifest option")
        if get_config("egp_bindings_prebuilt_inputs") then
            local layout = import("layout", {rootdir = path.join(root, "egp-tools/xmake")})
            local prefix = layout.install_prefix(root, target:plat(), target:arch(), get_config("mode") or "debug", get_config("egp_install_prefix"), get_config("egp_generated_root"))
            local prebuilt = import("bindings_prebuilt", {rootdir = path.join(root, "egp-gde/xmake")})
            target:data_set("egp.bindings.prebuilt", prebuilt.validate(root, prefix, target:plat(), target:arch()))
        end
    end)
    on_build(function (target)
        local prebuilt = target:data("egp.bindings.prebuilt")
        local editor = prebuilt and prebuilt.editor.path or get_config("egp_editor")
        if not editor then
            local bundle = target:dep("egp-editor"):data("egp.editor.bundle")
            assert(bundle and bundle.editor and os.isfile(bundle.editor), "Matching egp-editor bundle must finish before wrapper generation")
            editor = bundle.editor
        end
        local layout = import("layout", {rootdir = path.join(root, "egp-tools/xmake")})
        local prefix = layout.install_prefix(root, target:plat(), target:arch(), get_config("mode") or "debug", get_config("egp_install_prefix"), get_config("egp_generated_root"))
        local output = path.join(prefix, "addons/gde_shared/csharp/GdeGenerated.cs")
        if prebuilt then
            output = path.join(data_root, "build/xmake", target:plat(), target:arch(), get_config("mode") or "debug", "bindings/prebuilt", prebuilt.manifest.sha256, "GdeGenerated.cs")
        end
        local argv = {path.join(root, "egp-gde/xmake/bindings.py"), "--root", root, "--data-root", data_root, "--editor", editor,
             "--mode", get_config("mode") or "debug", "--platform", target:plat(), "--arch", target:arch(), "--precision", get_config("egp_precision") or "single",
             "--prefix", prefix, "--generator", prebuilt and prebuilt.generator or target:dep("egp-managed-csgen"):data("egp.managed.csgen"), "--output", output}
        if prebuilt then
            table.insert(argv, "--prebuilt-inputs"); table.insert(argv, prebuilt.manifest.path)
            table.insert(argv, "--prebuilt-sha256"); table.insert(argv, prebuilt.manifest.sha256)
        end
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
    end)
target_end()
