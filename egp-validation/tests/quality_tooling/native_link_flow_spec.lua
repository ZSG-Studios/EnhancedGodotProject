-- Continue the complete object-flow fixture at the link descriptor boundary.
local p = plan.platform_plan
assert(#plan.vendors.objects == 17 and #p.units == 7 and #callbacks == 18)
assert(receipt.targets == 18 and receipt.compiled == (windows and 23 or 25))
assert(receipt.resources == (windows and 1 or 0))

local observed = {
    name = name, platform = plat, arch = arch, mode = mode, core_configuration_id = id,
    links = {}, syslinks = table.copy(fixture.system_links), linkdirs = {}, targets = {},
}
local flattened = {}
local assembly_owner = "egp-native-vendor-zstd"
local assembly_object
for i, callback in ipairs(callbacks) do
    local objectfiles = {}
    local count = i == #callbacks and 7 or 1
    if callback.owner == assembly_owner then
        local batches = records[i].batches
        assert(batches[1].sourcekind == "cc" and #batches[1].sourcefiles == 1)
        if windows then
            assert(#batches == 1)
        else
            local batch = assert(batches[2])
            assert(#batches == 2 and batch.sourcekind == "as" and batch.driver == "gcc"
                and batch.arch == "x86_64" and batch.language == "assembler-with-cpp")
            assert(#batch.sourcefiles == 1 and batch.sourcefiles[1] == zstd_assembly and #batch.objectfiles == 1)
            assembly_object = batch.objectfiles[1]
            count = 2
        end
    end
    for index = 1, count do
        local file = callback.owner .. "/" .. index .. ".o"
        objectfiles[index] = file
        flattened[#flattened + 1] = file
    end
    observed.targets[i] = {name = callback.owner, objectfiles = objectfiles}
end

local expected
if fixture.link_failure == "compiler" then
    table.insert(mp3_flags, "-UDR_MP3_ONLY_MP3")
    expected = "Missing or overridden compiler define"
elseif fixture.link_failure == "observation" then
    local files = observed.targets[#observed.targets].objectfiles
    files[1], files[2] = files[2], files[1]
    expected = "Missing or reordered native object"
end

local describe = import("native_link_plan").describe
local accepted, linked = pcall(describe, plan, records, observed)
if expected then
    assert(not accepted and tostring(linked):find(expected, 1, true), tostring(linked))
    return
end
assert(accepted, linked)
assert(linked.status == "described" and linked.name == name and linked.platform == plat
    and linked.mode == mode and linked.arch == arch and linked.core_configuration_id == id)
assert(#linked.targets == 18 and #linked.objectfiles == (windows and 24 or 25))
local seen = {}
for _, object in ipairs(linked.objectfiles) do
    assert(not seen[object], "Link description repeats an object output")
    seen[object] = true
end
if not windows then
    assert(assembly_object == assembly_owner .. "/2.o" and seen[assembly_object])
end
for i, object in ipairs(flattened) do assert(linked.objectfiles[i] == object) end
for i, target in ipairs(linked.targets) do
    assert(target.name == observed.targets[i].name and target.vendor == plan.vendors.objects[i])
    local objects = observed.targets[i].objectfiles
    assert(#target.objectfiles == #objects)
    for j, object in ipairs(objects) do assert(target.objectfiles[j] == object) end
end
assert(#linked.links == 0 and #linked.linkdirs == 0 and #linked.syslinks == #fixture.system_links)
for i, name in ipairs(fixture.system_links) do assert(linked.syslinks[i] == name) end
assert(linked.desktop.entry == entry and linked.desktop.entry_symbol == manifest.entry_symbol)
if windows then
    assert(linked.desktop.icf == (mode == "release") and linked.desktop.resource == resource)
else
    assert(linked.desktop.gc_sections and linked.desktop.pie and linked.desktop.relro and linked.desktop.bind_now)
end
for _, field in ipairs({"enabled", "product_enabled", "startup_verified", "link_eligible", "link_output", "link_verified"}) do
    assert(linked[field] == false, field)
end
