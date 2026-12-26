for name, source in pairs(registrar_modules) do modules[name] = source end
local registrar = import("native_object_registrar")
local plan_api = import("native_object_plan")
local control = fixture.control
local function refuses(fn, diagnostic)
    local ok, reason = pcall(fn)
    assert(not ok and tostring(reason):find(diagnostic, 1, true), tostring(reason))
end

local expected = {}
for _, provider in ipairs(names) do
    if provider ~= "bcdec" then expected[#expected + 1] = "egp-native-vendor-" .. provider end
end
expected[#expected + 1] = "egp-native-product-objects"
assert(plan.vendors.groups.bcdec.headeronly and #plan.vendors.groups.bcdec.files == 0)

if control == "vendor_edge" then
    -- Compare the matched declaration before issuing a registrar handoff.
    -- The registrar itself accepts a verified roster, not a generator receipt.
    local baseline = copy(plan)
    local group = copy(baseline.vendors.groups.zstd)
    group.name = "icu4c"
    group.files = {join(mirror, "thirdparty/icu4c/fixture.c")}
    baseline.vendors.groups.icu4c = group
    table.insert(baseline.vendors.objects, "icu4c")
    table.sort(baseline.vendors.objects)
    group.exports.generated_headers = {{
        input=join(original, "thirdparty/icu4c/icudt_godot.dat"), output="icudata.gen.h", owner="egp-engine-generated",
    }}
    local changed = copy(baseline)
    changed.vendors.groups.icu4c.exports.generated_headers[1].input = join(original, "thirdparty/icu4c/other_godot.dat")
    assert(equal(baseline.vendors.objects, changed.vendors.objects))
    assert(equal(group.files, changed.vendors.groups.icu4c.files))
    assert(equal(baseline.vendors.generated_inputs, changed.vendors.generated_inputs))
    local schedule = {
        status="described", enabled=false, name=name, mode=mode, platform=plat,
        initialize={{level="scene", modules=selection.modules}},
        uninitialize={{level="scene", modules=selection.modules}},
        dependencies={}, reserved={}, unavailable={},
    }
    local roots = {workspace=layout.workspace, original=original, mirror=mirror, generated=mirror, bin=layout.bin}
    local describe = import("native_graph_comparison").describe
    assert(describe(baseline, schedule, roots).canonical ~= describe(changed, schedule, roots).canonical)
    return
end

local begin_changes = {
    copied_plan = {"Missing independent native object verification", function(v) v.plan = copy(plan) end},
    wrong_verification_id = {"Missing independent native object verification", function(v) v.core_configuration_id = "wrong" end},
    missing_header_owner = {"Incomplete verified native object providers", function(v) table.remove(v.vendor_groups, 1) end},
    wrong_provider = {"Wrong verified native object provider order", function(v) v.vendor_groups[1] = "fixture-other" end},
    extra_provider = {"Incomplete verified native object providers", function(v) table.insert(v.vendor_groups, "fixture-extra") end},
    provider_order = {"Wrong verified native object provider order", function(v)
        v.vendor_groups[1], v.vendor_groups[2] = v.vendor_groups[2], v.vendor_groups[1]
    end},
    partial = {"Expected a complete inactive native object plan", function(v) v.plan.core_status = "partial" end},
}
if begin_changes[control] then
    local change = begin_changes[control]
    local candidate = table.copy(verified)
    candidate.vendor_groups = copy(verified.vendor_groups)
    if control == "partial" then candidate.plan = copy(plan) end
    change[2](candidate)
    refuses(function() registrar.begin(control == "partial" and candidate.plan or plan, candidate) end, change[1])
    return
end

local handoff = registrar.begin(plan, verified)
local function sentinel() error("handoff must never invoke this configure function") end
local function closed()
    refuses(function() handoff.registrar(expected[1], sentinel, id) end, "Native object handoff is closed")
    refuses(function() handoff.collect(expected, sentinel, sentinel, sentinel) end, "Native object handoff is closed")
end
local registrar_changes = {
    duplicate_callback = function() handoff.registrar(expected[1], sentinel, id); return expected[1], sentinel, id end,
    reordered_callback = function() return expected[2], sentinel, id end,
    header_callback = function() return "egp-native-vendor-bcdec", sentinel, id end,
    extra_callback = function()
        for _, owner in ipairs(expected) do handoff.registrar(owner, sentinel, id) end
        return expected[#expected], sentinel, id
    end,
    wrong_callback_id = function() return expected[1], sentinel, "wrong" end,
    wrong_callback_type = function() return expected[1], true, id end,
}
if registrar_changes[control] then
    local owner, fn, configuration = registrar_changes[control]()
    refuses(function() handoff.registrar(owner, fn, configuration) end, "Wrong native object registration identity or order")
    closed()
    return
elseif control == "missing_callback" then
    for index = 1, #expected - 1 do handoff.registrar(expected[index], sentinel, id) end
    refuses(function() handoff.collect(expected, sentinel, sentinel, sentinel) end, "Incomplete native object registration")
    closed()
    return
end

if control == "late_preflight" then
    present[recipes.zstd.files[#recipes.zstd.files]] = nil
    refuses(function()
        plan_api.register(plan, verified, function() error("preflight emitted a registrar callback") end)
    end, "Missing or repeated vendor source")
    return
end

local callback_count = 0
local returned = plan_api.register(plan, verified, function(owner, configure, configuration)
    callback_count = callback_count + 1
    assert(owner == expected[callback_count] and type(configure) == "function" and configuration == id)
    handoff.registrar(owner, configure, configuration)
    if owner == "egp-native-product-objects" and control == "configure_refusal" then
        local wrong = capture("wrong-owner")
        refuses(function() configure(wrong) end, "Mismatched native object target")
        assert(next(wrong.tags) == nil and #wrong.files == 0 and next(wrong.configs) == nil and
            next(wrong.sets) == nil and next(wrong.adds) == nil)
    end
    local target = capture(owner)
    configure(target)
    local prior = assert(configured[owner])
    for _, field in ipairs({"files", "configs", "sets", "adds", "tags"}) do
        assert(equal(prior[field], target[field]), owner .. " differs at " .. field)
    end
    if owner == "egp-native-product-objects" then
        local settings = assert(target.configs[relative(join(mirror, etcpak), "/fixture")])
        assert(table.contains(project(target, "cxx", settings), "-DETCPAK_COMPRESS_ENABLED"),
            "Registration compile settings lost the selected ETCpak define")
    end
end)
assert(callback_count == #expected and equal(returned, expected))
if control == "configure_refusal" then return end
if control == "returned_order" then
    returned[1], returned[2] = returned[2], returned[1]
    refuses(function() handoff.collect(returned, sentinel, sentinel, sentinel) end, "Wrong returned native object registration order")
    closed()
    return
end

local projected_faults = {
    unknown_projected_field = {2, "Expected a dense native object array", function(rows)
        rows.extra = false
    end},
    extra_projected_record = {2, "Incomplete projected native object records", function(rows)
        table.insert(rows, copy(rows[1]))
    end},
    active_projected_status = {2, "Invalid projected native object status", function(rows)
        rows.link_verified = true
    end},
    missing_projected_status = {2, "Incomplete projected native object status", function(rows)
        rows.compile_eligible = nil
    end},
    projected_hole = {2, "Expected a dense native object array", function(rows)
        rows[2] = nil
    end},
    reordered_projected_records = {2, "Wrong projected native object target order", function(rows)
        rows[1], rows[2] = rows[2], rows[1]
    end},
    duplicate_projected_source = {3, "Extra, repeated or misclassified native source", function(rows)
        local batch = rows[1].batches[1]
        table.insert(batch.sourcefiles, batch.sourcefiles[1])
        table.insert(batch.objectfiles, batch.objectfiles[1])
        table.insert(batch.flags, copy(batch.flags[1]))
    end},
}
local projected_fault = projected_faults[control]

local snapshot = {plan=plan, core_configuration_id=id, targets=copy(targets), observations=copy(observations)}
local expected_stage, diagnostic = 3, nil
if control == "wrong_capture_id" then
    snapshot.core_configuration_id, expected_stage, diagnostic = "wrong", 1, "Missing matched native object observation"
elseif control == "copied_capture_plan" then
    snapshot.plan, expected_stage, diagnostic = copy(plan), 1, "Missing matched native object observation"
elseif control == "empty_observation" then
    snapshot.observations, expected_stage, diagnostic = {}, 1, "Missing matched native object observation"
elseif control == "missing_target" then
    table.remove(snapshot.targets)
    expected_stage, diagnostic = 1, "Missing matched native object observation"
elseif control == "extra_target" then
    table.insert(snapshot.targets, copy(snapshot.targets[1]))
    expected_stage, diagnostic = 1, "Missing matched native object observation"
elseif control == "reordered_targets" then
    snapshot.targets[1], snapshot.targets[2] = snapshot.targets[2], snapshot.targets[1]
    expected_stage, diagnostic = 1, "Wrong observed native object target order"
elseif control == "missing_observation" then
    table.remove(snapshot.observations)
    expected_stage, diagnostic = 2, "Missing matching compiler observation"
elseif control == "duplicate_observation" then
    table.insert(snapshot.observations, copy(snapshot.observations[1]))
    expected_stage, diagnostic = 2, "Repeated compiler observation for owner and source"
elseif control == "wrong_output" then
    snapshot.observations[1].object = "wrong-output.o"
    expected_stage, diagnostic = 2, "Missing matching compiler observation"
elseif control == "surplus_source" then
    local extra = copy(snapshot.observations[1])
    extra.source = "/fixture/mirror/extra.cpp"
    table.insert(snapshot.observations, extra)
    expected_stage, diagnostic = 2, "Unused compiler observations"
elseif control == "changed_setting" then
    local found
    for _, row in ipairs(snapshot.observations) do
        if row.source:lower():gsub(string.char(92), "/") == join(mirror, etcpak) then
            table.insert(row.flags, "-UETCPAK_COMPRESS_ENABLED")
            found = true
        end
    end
    assert(found)
    diagnostic = "Missing or overridden compiler define"
elseif control == "changed_source" then
    local batch = snapshot.targets[1].batches[1]
    local previous = table.remove(batch.sourcefiles)
    local replacement = "/fixture/mirror/independent.c"
    table.insert(batch.sourcefiles, replacement)
    local found
    for _, row in ipairs(snapshot.observations) do
        if row.owner == snapshot.targets[1].name and row.source:lower():gsub(string.char(92), "/") == previous then
            row.source = replacement
            found = true
        end
    end
    assert(found)
    diagnostic = "Extra, repeated or misclassified native source"
elseif control == "observer_error" then
    expected_stage, diagnostic = 1, "fixture observer failed"
elseif control == "checker_error" then
    diagnostic = "fixture checker failed"
elseif projected_fault then
    expected_stage, diagnostic = projected_fault[1], projected_fault[2]
else
    assert(control == "complete")
end

local stage, projected, checked = 0, nil, nil
local observed_before = copy(snapshot)
local function observe(candidate)
    assert(stage == 0 and rawequal(candidate, plan))
    stage = 1
    if control == "observer_error" then error(diagnostic) end
    return snapshot
end
local function project(candidate, target_rows, compiler_rows)
    assert(stage == 1 and rawequal(candidate, plan) and rawequal(target_rows, snapshot.targets)
        and rawequal(compiler_rows, snapshot.observations))
    stage = 2
    projected = import("native_object_observations").project(plan, target_rows, compiler_rows)
    for _, status in ipairs({"enabled", "product_enabled", "compile_eligible", "link_eligible",
        "link_verified", "startup_verified"}) do
        assert(projected[status] == false, "Missing inactive projection status: " .. status)
    end
    if projected_fault then projected_fault[3](projected) end
    return projected
end
local function check(candidate, projected_rows)
    assert(stage == 2 and rawequal(candidate, plan) and rawequal(projected_rows, projected))
    stage = 3
    if control == "checker_error" then error(diagnostic) end
    checked = import("native_object_commands").check(plan, projected_rows)
    return checked
end
local ok, result = pcall(handoff.collect, returned, observe, project, check)
assert(equal(snapshot, observed_before), "Observation was mutated")
assert(stage == expected_stage, string.format("Stopped at stage %d, expected %d: %s", stage, expected_stage, tostring(result)))
if diagnostic then
    assert(not ok and tostring(result):find(diagnostic, 1, true), tostring(result))
else
    assert(ok, result)
    assert(rawequal(result.capture, snapshot) and rawequal(result.records, projected) and rawequal(result.checked, checked))
    assert(checked.targets == #expected and checked.compiled + checked.resources == #observations)
    compare_records(result.records)
end
closed()
