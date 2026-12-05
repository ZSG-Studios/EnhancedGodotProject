-- Headless/dummy rendering does not disable editor debugger/IDE listeners.
-- Only a separately coordinator-scheduled runner may opt into Windows import.
function check(platform, host, scheduled_runner)
    assert((platform ~= "windows" and host ~= "windows") or scheduled_runner == true,
        "Windows egp-project-import is blocked: editor startup opens debugger/IDE listeners; " ..
        "use egp-project for compile-only checks. A separately coordinator-scheduled runner " ..
        "must explicitly configure --egp_managed_import_scheduled_runner=y before import")
    return true
end
