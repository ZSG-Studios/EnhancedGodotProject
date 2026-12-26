local workspace = path.directory(path.directory(os.scriptdir()))
local data_root = get_config("egp_generated_root") or path.join(workspace, ".egp-data")
-- C# source staging has no native/compiler/API prerequisite.
target("egp-addon-joltln-compat")
    set_kind("phony")
    set_default(false)
    add_deps("egp-gde-shared")
    on_build(function (target)
        local root = workspace
        local layout = import("layout", {rootdir = path.join(root, "egp-tools/xmake")})
        os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"),
            {path.join(root, "egp-gde/xmake/install.py"), "--root", root, "--data-root", data_root, "--module", "joltln-compat",
             "--platform", target:plat(), "--arch", target:arch(), "--mode", (get_config("mode") or "debug"), "--precision", get_config("egp_precision") or "single",
             "--prefix", layout.install_prefix(root, target:plat(), target:arch(), get_config("mode") or "debug", get_config("egp_install_prefix"), get_config("egp_generated_root"))})
    end)
target_end()
