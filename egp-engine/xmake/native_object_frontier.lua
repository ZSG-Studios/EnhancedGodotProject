-- Isolated invocation frontier. No target declarations or phase activation.
local helpers = os.scriptdir()

function begin(prepared, verified)
    assert(type(prepared) == "table" and type(prepared.plan) == "table"
        and prepared.status == "awaiting_independent_physical_admission", "Missing original prepared plan")
    local plan, id = prepared.plan, prepared.plan.core_configuration_id
    assert(type(verified) == "table" and verified.plan == plan
        and verified.core_configuration_id == id and verified.compile_eligible == true,
        "Independent original-plan verification required")
    local rows, order = {}, {}
    -- Keep full real roster/physical/preview validation in the owning API.
    local names = import("native_object_plan", {rootdir = helpers}).register(plan, verified,
        function(name, configure, configuration_id)
            assert(not rows[name] and type(configure) == "function" and configuration_id == id,
                "Repeated or mismatched configured owner")
            rows[name] = {configure = configure, state = "pending"}
            order[#order + 1] = name
        end)
    assert(#names == #order and #order > 0, "Incomplete native owner roster")
    for index, name in ipairs(order) do assert(names[index] == name, "Changed native owner order") end
    local open, busy = true, false
    local function run(action)
        assert(open, "Native owner invocation closed")
        if busy then open = false; error("Reentrant native owner operation") end
        busy = true
        local ok, result = pcall(action)
        busy = false
        if not ok then open = false; error(result) end
        return result
    end
    local function owner(target)
        assert(prepared.plan == plan and verified.plan == plan
            and plan.core_configuration_id == id and verified.core_configuration_id == id
            and verified.compile_eligible == true, "Stale native invocation identity")
        local name = target:name()
        assert(rows[name] and target:kind() == "object", "Unowned native object target")
        return rows[name], name
    end
    local function on_load(target)
        return run(function()
            local row = owner(target)
            assert(row.state == "pending" and row.handle == nil, "Repeated native owner application")
            row.handle, row.state = target, "applying"
            row.configure(target) -- existing full applicability/physical checks unchanged
            row.state = "applied" -- never reached after closure failure
        end)
    end
    -- Wire ONLY from a later supported phase (on_config or later), never
    -- from on_load or its configure closure. This API does not query tools.
    local function observe(target, observer)
        return run(function()
            local row = owner(target)
            assert(row.handle == target and row.state == "applied" and type(observer) == "function",
                "Early, stale or repeated native owner observation")
            row.state = "observing"
            local batches = target:sourcebatches() -- FIRST batch read, after same-handle apply
            local observed = observer(target, batches)
            assert(type(observed) == "table", "Missing native owner observation")
            row.observed, row.state = observed, "observed"
            return observed
        end)
    end
    local function collect()
        return run(function()
            local targets, observations = {}, {}
            for _, name in ipairs(order) do
                local row = rows[name]
                assert(row.state == "observed" and row.handle and row.observed,
                    "Incomplete native owner observations")
                targets[#targets + 1] = {name = name, handle = row.handle}
                observations[#observations + 1] = row.observed
            end
            open = false
            return {plan = plan, core_configuration_id = id, targets = targets,
                observations = observations, product_enabled = false, startup_verified = false}
        end)
    end
    return {on_load = on_load, observe = observe, collect = collect}
end
