local helper_root=os.scriptdir()
local cache={}
function describe(original,python)
    if not cache[original] then
        local json=import("core.base.json")
        cache[original]=json.decode(os.iorunv(python or "python3",{path.join(helper_root,"internal_tests.py"),"--engine",original},{envs={PYTHONDONTWRITEBYTECODE="1"}}))
    end
    return cache[original]
end
