-- One managed producer per generated root. The file persists; only this
-- process's OS lock is released. Runtime helpers hold the same lock longer.
function acquire(workspace, generated, python)
    local current = tostring(os.getpid())
    if os.getenv("EGP_MANAGED_LEASE_HELD_BY") == current then return end
    local lockpath = path.join(generated, "cache/xmake/runtime-consumer.lock")
    os.mkdir(path.directory(lockpath))
    local token = os.getenv("EGP_MANAGED_LEASE_TOKEN")
    local owner = os.getenv("EGP_MANAGED_LEASE_PID")
    if token or owner then
        assert(token and owner, "Incomplete inherited managed lease; both owner PID and token are required")
        os.execv(python, {path.join(workspace, "egp-tools/xmake/managed/lease_owner.py"),
                 "--data-root", generated, "--pid", owner, "--token", token, "--caller", current})
        local inherited
        try { function() inherited = io.openlock(lockpath) end,
              catch { function(errors)
                  -- Windows FileShare.None can deny open before trylock.
                  assert(os.isfile(lockpath), errors)
              end } }
        if inherited then
            local available = inherited:trylock()
            inherited:close()
            assert(not available, "Inherited managed lease is stale: the runtime helper no longer holds the lock")
        else
            assert(os.isfile(lockpath), "Inherited managed lease file is absent")
        end
        os.setenv("EGP_MANAGED_LEASE_HELD_BY", current)
        return
    end
    local lease, errors = io.openlock(lockpath)
    assert(lease, errors)
    if not lease:trylock() then
        lease:close()
        raise("Managed producer/runtime lease is busy; preserve its owner and retry after handoff: " .. lockpath)
    end
    os.setenv("EGP_MANAGED_LEASE_HELD_BY", current)
    os.atexit(function() lease:close() end)
end
