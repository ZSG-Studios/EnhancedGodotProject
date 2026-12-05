-- Explicit receipt request; no editor/SDK dependency rebuild or live installation.
option("egp_export_request")
    set_showmenu(true)
    set_description("Absolute immutable Linux/Windows Mono export request JSON")
option_end()
local export_script=path.join(os.scriptdir(),"export.py")
for _,action in ipairs({"plan","execute"}) do
    target("egp-export-"..action)
        set_kind("phony")
        set_default(false)
        on_build(function()
            local request=get_config("egp_export_request")
            assert(request and path.is_absolute(request),"Explicit absolute --egp_export_request required")
            os.execv(get_config("egp_python") or (is_host("windows") and "python" or "python3"),{export_script,action,"--request",request})
        end)
    target_end()
end
