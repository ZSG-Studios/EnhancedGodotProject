-- Inert regression function; supplied factory uses only mocked registration.
function exercise(factory)
    local checks = 0
    local function setup(fail)
        local prepared = {status = "awaiting_independent_physical_admission",
            plan = {core_configuration_id = string.rep("1", 64)}}
        local verified = {plan = prepared.plan, core_configuration_id = prepared.plan.core_configuration_id,
            compile_eligible = true, fixture_only = true}
        local frontier = factory(prepared, verified, fail)
        local reads = 0
        local function target(name)
            local handle = {configured = false}
            function handle:name() return name end
            function handle:kind() return "object" end
            function handle:sourcebatches()
                assert(self.configured, "Batch read before application")
                reads = reads + 1
                return {owner = name}
            end
            return handle
        end
        return frontier, target, function() return reads end, prepared, verified
    end
    local function refuses(fn) assert(not pcall(fn)); checks = checks + 1 end
    local function observer(handle, batches) return {owner = handle:name(), batches = batches} end
    local f, target = setup()
    local a, b = target("owner-a"), target("owner-b")
    f.on_load(b); f.on_load(a); f.observe(b, observer); f.observe(a, observer)
    local captured = f.collect()
    assert(captured.targets[1].handle == a and captured.targets[2].handle == b
        and captured.observations[1].owner == "owner-a" and captured.observations[2].owner == "owner-b")
    checks = checks + 1
    refuses(f.collect)
    local g, make, reads = setup()
    local x = make("owner-a")
    refuses(function() g.observe(x, observer) end); assert(reads() == 0)
    refuses(function() g.on_load(x) end)
    g, make = setup(); x = make("owner-a");g.on_load(x)
    refuses(function() g.observe(make("owner-a"), observer) end)
    g, make = setup();x = make("owner-a");g.on_load(x)
    refuses(function() g.on_load(x) end)
    g, make, reads = setup(true);x = make("owner-a")
    refuses(function() g.on_load(x) end);assert(reads() == 0)
    refuses(function() g.observe(x, observer) end)
    g, make = setup(); refuses(function() g.on_load(make("unknown")) end)
    local prepared
    g, make, reads, prepared = setup();prepared.plan = {}
    refuses(function() g.on_load(make("owner-a")) end)
    print("native_object_frontier: " .. checks .. " inert controls passed")
end
