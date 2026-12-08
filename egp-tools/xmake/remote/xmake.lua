-- SSH only; no xmake service or game/network listener is launched.
local remote_script = path.join(os.scriptdir(), "windows.py")
for _, action in ipairs({"inventory", "bootstrap", "stage", "configure", "build", "collect"}) do
    target("egp-remote-" .. action)
        set_kind("phony")
        set_default(false)
        set_group("remote")
        on_build(function ()
            if action == "configure" or action == "build" then
                raise("Legacy remote configure/build is retired; use egp-server xmake --platform windows -- <xmake argv>. Collect existing runs with their original frozen controller.")
            end
            local remote = get_config("egp_remote_workspace")
            assert(remote, "Explicit --egp_remote_workspace=<isolated Windows workspace> required")
            local ssh_host = get_config("egp_remote_ssh_host")
            local ssh_config = get_config("egp_remote_ssh_config")
            assert(ssh_host and ssh_host ~= "", "Explicit --egp_remote_ssh_host=<SSH alias or DNS host> required")
            assert(ssh_config and ssh_config ~= "", "Explicit --egp_remote_ssh_config=<user SSH configuration> required")
            local argv = {
                remote_script, action, "--root", os.projectdir(), "--remote-workspace", remote,
                "--ssh-host", ssh_host, "--ssh-config", ssh_config,
                "--jobs", get_config("egp_remote_jobs") or "auto",
                "--profile", get_config("egp_remote_profile") or "engine",
                "--target", get_config("egp_remote_target") or "egp-engine",
                "--engine-target", get_config("egp_engine_target") or "editor",
                "--mode", get_config("mode") or "debug",
                "--remote-python", get_config("egp_remote_python") or "python"
            }
            for option, flag in pairs({egp_remote_output_root = "--output-root", egp_remote_addon_clearance = "--addon-clearance"}) do
                local value = get_config(option)
                if value then table.insert(argv, flag); table.insert(argv, value) end
            end
            os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"), argv)
        end)
    target_end()
end
