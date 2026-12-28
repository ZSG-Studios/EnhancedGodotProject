-- In-memory handoff only. The caller owns the real registrar and observation source.
local projected_status = {
    enabled = true,
    product_enabled = true,
    compile_eligible = true,
    link_eligible = true,
    link_verified = true,
    startup_verified = true,
}

local function size(values, status_fields)
    assert(type(values) == "table", "Expected an ordered native object array")
    local length = #values
    local has_status = false
    for index, value in pairs(values) do
        if status_fields and status_fields[index] then
            assert(value == false, "Invalid projected native object status")
            has_status = true
        else
            assert(type(index) == "number" and index % 1 == 0 and index >= 1 and index <= length,
                "Expected a dense native object array")
        end
    end
    for index = 1, length do
        assert(values[index] ~= nil, "Expected a dense native object array")
    end
    -- Plain row arrays are supported by the callback contract. A projection
    -- with status metadata must supply the complete inactive status record.
    if has_status then
        for field in pairs(status_fields) do
            assert(rawget(values, field) == false, "Incomplete projected native object status")
        end
    end
    return length
end

local function expected_targets(plan, verified)
    local id = plan.core_configuration_id
    assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$"),
        "Missing native object configuration identity")
    assert(plan.status == "described" and plan.stage == "inventory" and plan.source_manifest_matched == true
        and plan.core_status == "complete" and plan.enabled == false and plan.product_enabled == false
        and plan.startup_verified == false and plan.compile_eligible ~= false
        and size(plan.required_generated) > 0 and size(plan.missing_generated) == 0,
        "Expected a complete inactive native object plan")
    assert(type(verified) == "table" and verified.plan == plan and verified.core_configuration_id == id
        and verified.compile_eligible == true and verified.mirror_verified == true
        and verified.generated_verified == true and verified.platform_verified == true
        and verified.vendor_exports_verified == true and verified.vendor_inputs_verified == true,
        "Missing independent native object verification")

    local vendors = plan.vendors
    local providers = {}
    for name, group in pairs(vendors.groups) do
        assert(type(name) == "string" and name ~= "" and type(group) == "table" and group.name == name,
            "Invalid native object provider identity")
        table.insert(providers, name)
    end
    table.sort(providers)
    assert(size(verified.vendor_groups) == #providers, "Incomplete verified native object providers")
    local count = size(vendors.objects)
    local names = {}
    for index, name in ipairs(providers) do
        assert(verified.vendor_groups[index] == name, "Wrong verified native object provider order")
        local group = vendors.groups[name]
        local files = size(group.files)
        if group.headeronly then
            assert(files == 0 and size(group.headers) > 0, "Invalid header-only native object provider")
        else
            assert(files > 0 and vendors.objects[#names + 1] == name, "Wrong native object provider order")
            table.insert(names, "egp-native-vendor-" .. name)
        end
    end
    assert(count > 0 and #names == count and size(plan.platform_plan.units) > 0,
        "Incomplete native object target inventory")
    table.insert(names, "egp-native-product-objects")
    return names
end

-- Fan out this registrar callback alongside the concrete registrar. Pass the
-- names returned by native_object_plan.register to collect after observation.
function begin(plan, verified)
    assert(type(plan) == "table", "Missing native object plan")
    local names = expected_targets(plan, verified)
    local id = plan.core_configuration_id
    local open, registered = true, 0

    local function registrar(name, configure, configuration_id)
        assert(open, "Native object handoff is closed")
        open = false
        assert(registered < #names and names[registered + 1] == name
            and type(configure) == "function" and configuration_id == id,
            "Wrong native object registration identity or order")
        registered = registered + 1
        open = true
    end

    local function collect(returned_names, observe, project, check)
        assert(open, "Native object handoff is closed")
        open = false
        assert(registered == #names and size(returned_names) == #names, "Incomplete native object registration")
        for index, name in ipairs(names) do
            assert(returned_names[index] == name, "Wrong returned native object registration order")
        end
        assert(type(observe) == "function" and type(project) == "function" and type(check) == "function",
            "Missing native object observation or comparison callback")

        local capture = observe(plan)
        assert(type(capture) == "table" and capture.plan == plan and capture.core_configuration_id == id
            and size(capture.targets) == #names and size(capture.observations) > 0,
            "Missing matched native object observation")
        for index, target in ipairs(capture.targets) do
            assert(type(target) == "table" and target.name == names[index],
                "Wrong observed native object target order")
        end

        local records = project(plan, capture.targets, capture.observations)
        assert(size(records, projected_status) == #names, "Incomplete projected native object records")
        for index, name in ipairs(names) do
            local record = records[index]
            assert(type(record) == "table" and record.name == name, "Wrong projected native object target order")
        end
        local checked = check(plan, records)
        assert(type(checked) == "table" and checked.core_configuration_id == id and checked.targets == #names
            and checked.product_enabled == false and checked.startup_verified == false and checked.link_verified == false,
            "Missing inactive native object comparison")
        return {capture = capture, records = records, checked = checked}
    end

    return {registrar = registrar, collect = collect}
end
