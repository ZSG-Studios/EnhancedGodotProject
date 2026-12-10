local bundle_script = path.join(os.scriptdir(), "bundle.py")
local workspace = path.directory(path.directory(path.directory(os.scriptdir())))
target("egp-editor")
    set_kind("phony")
    set_default(false)
    set_group("workspace")
    add_deps("egp-engine", "egp-sdk")
    on_build(function (target)
        local config = import("core.project.config")
        local native = target:dep("egp-engine")
        local managed = target:dep("egp-sdk"):data("egp.managed.out")
        assert(managed, "Matching SDK output receipt is missing")
        local args = {
            bundle_script, "--root", workspace, "--editor", native:targetfile(),
            "--managed-out", managed, "--platform", target:plat(), "--arch", target:arch(),
            "--mode", config.get("mode") or "debug"
        }
        if target:is_plat("windows") then
            -- egp-engine builds the launcher beside the editor (EGP-Engine xmake/templates.lua).
            table.join2(args, {"--console", path.join(path.directory(native:targetfile()), "godot.console.exe")})
        end
        if config.get("egp_generated_root") then table.join2(args, {"--data-root", config.get("egp_generated_root")}) end
        local json = import("core.base.json")
        local result = json.decode(os.iorunv(config.get("egp_python") or (os.host() == "windows" and "python" or "python3"), args))
        target:data_set("egp.editor.bundle", result)
        print("Editor bundle receipt: " .. result.receipt)
    end)
target_end()

includes(path.join(os.scriptdir(),"export_game.lua"))
