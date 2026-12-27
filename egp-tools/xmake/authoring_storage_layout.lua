-- Inactive fresh-job layout only. No target enrollment, file moves or cleanup.
local owner_name = "egp-world-authoring-storage"
local marker = "egp.storage.authoring.layout"

function create(context, reservation)
    assert(type(context) == "table" and context.enabled == true, "Explicit isolated layout required")
    local root, generation, id = context.job_root, context.generation, context.configuration_id
    local platform, arch, mode = context.platform, context.arch, context.mode
    assert(type(generation) == "string" and #generation == 32 and generation:match("^[0-9a-f]+$"), "Missing generation")
    assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$"), "Missing configuration identity")
    assert((platform == "linux" and arch == "x86_64") or (platform == "windows" and arch == "x64"), "Unsupported native ABI")
    assert(mode == "debug" or mode == "release", "Missing native mode")
    assert(type(reservation) == "table" and type(reservation.claim) == "function", "Independent fresh-scope reservation required")
    local function key(value)
        assert(type(value) == "string" and value ~= "" and #value <= 4096 and not value:find("%c"), "Malformed layout path")
        value = value:gsub("\\", "/")
        assert(path.is_absolute(value) and not value:find("//", 1, true) and value:sub(-1) ~= "/", "Canonical absolute path required")
        if platform == "windows" then
            assert(value:match("^%a:/") and not value:sub(3):find(":", 1, true), "Invalid native drive path")
        else
            assert(value:sub(1, 1) == "/" and not value:find(":", 1, true), "Invalid native absolute path")
        end
        for part in value:gmatch("[^/]+") do
            assert(part ~= "." and part ~= ".." and not part:match("[%. ]$"), "Ambiguous layout path")
        end
        return platform == "windows" and value:lower() or value
    end
    local root_key = key(root)
    assert(("/" .. root_key .. "/"):find("/.egp-data/", 1, true), "Generated job scope required")
    local objectdir = path.join(root, "intermediates", generation, owner_name)
    local object_key = key(objectdir)
    local request = {job_root = root, generation = generation, configuration_id = id,
        target = owner_name, objectdir = objectdir, platform = platform, arch = arch, mode = mode}
    local open, busy, poisoned, state, handle, proof = true, false, false, "pending", nil, nil
    local function run(action)
        if busy then
            poisoned, open, state = true, false, "invalid"
            error("Reentrant layout invalidated active attempt")
        end
        assert(open and not poisoned, "Closed or invalidated layout")
        busy = true
        local ok, result = pcall(action)
        busy = false
        if not ok then open, state = false, "invalid"; error(result) end
        if poisoned then open, state = false, "invalid"; error("Reentrant layout invalidated active attempt") end
        return result
    end
    local function valid()
        assert(open and not poisoned, "Invalidated layout cannot mutate or observe")
    end
    local function selected(target)
        assert(os.getenv("EGP_NATIVE_WORLD_ONLY") == "1", "Standalone World route required")
        assert(target:name() == owner_name and target:kind() == "binary"
            and target:plat() == platform and target:arch() == arch, "Foreign target or native ABI")
        local config = import("core.project.config")
        assert(config.get("mode") == mode, "Configured mode drift")
    end
    local function on_load(target)
        return run(function()
            selected(target)
            valid()
            assert(state == "pending" and not target:data(marker), "Repeated or previously enrolled layout")
            valid() -- target:data may have caught a nested refusal
            -- claim() belongs to the admitted real job owner, NOT to this helper.
            local query = {}
            for k,v in pairs(request) do query[k] = v end
            local receipt = reservation.claim(query)
            valid() -- no setter after a caught reservation reentry
            assert(type(receipt) == "table" and receipt.state == "RESERVED"
                and type(receipt.proof_id) == "string" and #receipt.proof_id == 64
                and receipt.proof_id:match("^[0-9a-f]+$"), "Missing actual reserved-scope proof")
            for k,v in pairs(request) do assert(receipt[k] == v, "Wrong reserved generation/scope") end
            valid() -- receipt access must also complete without reentry
            proof, handle = receipt.proof_id, target
            target:set("objectdir", objectdir) -- naturally generated objects, no batch rewriting
            valid() -- no marker/transition after a caught setter reentry
            target:data_set(marker, {generation = generation, configuration_id = id, proof_id = proof,
                objectdir = objectdir})
            valid()
            state = "applied"
        end)
    end
    local function on_config(target)
        return run(function()
            selected(target)
            valid()
            assert(state == "applied" and target == handle, "Early, stale or repeated layout observation")
            local observed = target:data(marker)
            valid()
            assert(observed and observed.generation == generation and observed.configuration_id == id
                and observed.proof_id == proof and observed.objectdir == objectdir, "Changed layout identity")
            local observed_objectdir = target:objectdir()
            valid()
            local actual = key(path.absolute(observed_objectdir))
            assert(actual == object_key or actual:sub(1, #object_key + 1) == object_key .. "/", "Object directory escaped reserved scope")
            valid()
            state, open = "observed", false
            return {target = owner_name, generation = generation, configuration_id = id, proof_id = proof,
                objectdir = objectdir, observed_objectdir = observed_objectdir,
                cleanup_authorized = false, compile_verified = false}
        end)
    end
    return {on_load = on_load, on_config = on_config}
end
