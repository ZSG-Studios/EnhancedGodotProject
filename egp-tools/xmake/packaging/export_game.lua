-- Export one game from a make_export_request.py request: no editor/SDK rebuild, no live installation.
option("egp_export_request")
    set_showmenu(true)
    set_description("Absolute exported-game request JSON written by make_export_request.py")
option_end()
option("egp_export_work")
    set_showmenu(true)
    set_description("Absolute folder for egp-export-execute; it must not exist yet")
option_end()
local export_script=path.join(os.scriptdir(),"export_game.py")
for _,action in ipairs({"plan","execute"}) do
    target("egp-export-"..action)
        set_kind("phony")
        set_default(false)
        on_build(function()
            local request=get_config("egp_export_request")
            assert(request and path.is_absolute(request),"Explicit absolute --egp_export_request required")
            local argv={export_script,action,"--request",request}
            if action=="execute" then
                local work=get_config("egp_export_work")
                assert(work and path.is_absolute(work),"Explicit absolute --egp_export_work required (a folder that does not exist yet)")
                table.insert(argv,"--work")
                table.insert(argv,work)
            end
            os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"),argv)
        end)
    target_end()
end
