-- Compiler-only assembly for one independently verified, isolated profile.
-- The caller owns the private object targets and their output directories.
local helpers = os.scriptdir()

local function check_inputs(plan, verified)
    assert(plan.status == "described" and plan.stage == "inventory" and plan.source_manifest_matched == true
        and plan.core_status == "complete" and plan.enabled == false and plan.product_enabled == false
        and plan.startup_verified == false and plan.compile_eligible ~= false
        and #plan.required_generated > 0 and #plan.missing_generated == 0, "Incomplete native object inventory")
    local id = plan.core_configuration_id
    assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$")
        and verified and verified.plan == plan and verified.core_configuration_id == id
        and verified.compile_eligible == true and verified.mirror_verified == true
        and verified.generated_verified == true and verified.platform_verified == true
        and verified.vendor_exports_verified == true and verified.vendor_inputs_verified == true,
        "Missing native object verification")

    -- A matched source declaration can still have missing platform outputs.
    local m, platform = verified.source_manifest, plan.platform_plan
    assert(m and m.schema == 1 and m.status == "listed_inputs_present" and m.parity == true
        and m.enabled == false and m.product_enabled == false and m.startup_verified == false
        and m.name == platform.name and m.mode == platform.mode and m.platform == platform.platform
        and "native_" .. m.comparison == platform.name and m.entry == platform.entry
        and m.core_configuration_id == id and m.core_generation_status == "complete"
        and m.core_produced_count > 0 and m.core_missing_count == 0 and #table.keys(m.core_deferred_jobs) == 0
        and #m.missing_authored == 0 and #m.missing_generated == 0 and #m.sources == #platform.units,
        "Incomplete verified native source manifest")
    local generated = 0
    for i, unit in ipairs(platform.units) do
        assert(unit.relative == m.sources[i]:gsub("\\", "/"), "Changed native unit order")
        if unit.generated then
            generated = generated + 1
            assert(unit.relative == m.generated_sources[generated]:gsub("\\", "/"), "Changed generated unit order")
        end
    end
    assert(generated > 0 and generated == #m.generated_sources, "Incomplete generated unit list")
end

local function check_groups(vendors, expected)
    local names = table.keys(vendors.groups)
    table.sort(names)
    assert(#names == #expected and #vendors.objects > 0, "Incomplete native vendor inventory")
    local count = 0
    for i, name in ipairs(names) do
        local group = vendors.groups[name]
        assert(name == expected[i] and group.name == name, "Mismatched native vendor provider")
        if group.headeronly then
            assert(#group.files == 0 and #group.headers > 0, "Incomplete header-only provider: " .. name)
            for _, header in ipairs(group.headers) do
                assert(os.isfile(header), "Missing native vendor header: " .. header)
            end
        else
            count = count + 1
            assert(vendors.objects[count] == name and #group.files > 0, "Mismatched vendor objects: " .. name)
        end
    end
    assert(count == #vendors.objects, "Repeated or unowned native vendor objects")
end

-- Exercise both actual applicators before the first callback, including
-- the last group's source checks. Never query or mutate a real target here.
local function preview(name, platform, files, configure)
    local tags, count = {}, 0
    local probe = {}
    function probe:name() return name end
    function probe:kind() return "object" end
    function probe:plat() return platform.platform end
    function probe:arch() return platform.arch end
    function probe:is_plat(plat) return plat == platform.platform end
    function probe:data(key) return tags[key] end
    function probe:data_set(key, value) tags[key] = value end
    function probe:get() return nil end
    function probe:set() end
    function probe:fileconfig_set() end
    function probe:add(key, value)
        if key == "files" then
            count = count + 1
            local item = files[count]
            assert(item and value == (type(item) == "table" and item.file or item), "Unexpected native object source")
        end
    end
    configure(probe)
    assert(count > 0 and count == #files, "Incomplete native object provider: " .. name)
end

function register(plan, verified, register_object)
    assert(type(register_object) == "function", "Explicit native object registrar required")
    check_inputs(plan, verified)
    local platform, vendors = plan.platform_plan, plan.vendors
    check_groups(vendors, verified.vendor_groups)
    local engine = import("native_product_compile", {rootdir = helpers})
    local vendor = import("native_vendor_apply", {rootdir = helpers})
    assert(engine and type(engine.apply) == "function" and vendor and type(vendor.apply) == "function",
        "Missing native object applicators")

    local names, callbacks = {}, {}
    local function prepare(name, files, apply)
        local function configure(target)
            assert(target:name() == name and target:kind() == "object", "Mismatched native object target")
            apply(target)
        end
        preview(name, platform, files, configure)
        table.insert(names, name)
        table.insert(callbacks, configure)
    end
    for _, group in ipairs(vendors.objects) do
        local key = group
        prepare("egp-native-vendor-" .. key, vendors.groups[key].files, function(target)
            vendor.apply(target, plan, verified, key)
        end)
    end
    prepare("egp-native-product-objects", platform.units, function(target)
        engine.apply(target, plan, verified)
    end)

    for i, name in ipairs(names) do
        register_object(name, callbacks[i], plan.core_configuration_id)
    end
    return names
end
