-- All paths, identities, and origin records below are authored test data.
assert(loadfile(fixture.helper))()

local workspace = "/declared/workspace"
local source = workspace .. "/profile/mirror"
local engine = workspace .. "/egp-engine"
local engine_commit = string.rep("a", 40)
local root_commit = string.rep("b", 40)
local vendor_commit = string.rep("c", 40)
local id = string.rep("d", 64)
local name = "native_template_release"
local main = "main/main.cpp"
local header = "main/main.h"
local extra_header = "main/extra.h"
local protocol_xml = "platform/wayland/demo.xml"
local generator = "egp-tools/generate_demo.py"
local vendor_prefix = "thirdparty/fixture/"
local shared_c = vendor_prefix .. "src/common.c"
local shared_h = vendor_prefix .. "include/shared.h"
local seed = "thirdparty/data/seed.dat"
local registry = "gen/registry.cpp"
local protocol_c = "gen/demo-protocol.c"
local protocol_h = "gen/demo-protocol.h"
local stage_h = "gen/table.gen.h"

local function profile(row)
    row.name, row.platform, row.mode = name, "linux", "release"
    return row
end

local function blob(digit)
    return {blob = string.rep(digit, 40), mode = "100644"}
end

local root_files = {[generator] = blob("1")}
local engine_files = {
    [main] = blob("2"), [header] = blob("3"), [extra_header] = blob("4"),
    [protocol_xml] = blob("5"), [seed] = blob("6"),
    [shared_c] = blob("7"),  -- A nested index takes precedence over this declaration.
    ["main/unlisted.h"] = blob("0"),
}
local vendor_files = {["src/common.c"] = blob("8"), ["include/shared.h"] = blob("9")}
local manifest = profile({
    core_configuration_id = id,
    sources = {main, registry, protocol_c},
    headers = {header, protocol_h, stage_h},
})
local core = profile({
    configuration_id = id, commit = {git_hash = engine_commit}, compression_provider = "fixture_tables",
    outputs = {registry, protocol_c, protocol_h},
})
local compression = profile({configuration_id = id, produced_outputs = {stage_h}})
local plan = {
    status = "described", source_manifest_matched = true, core_configuration_id = id,
    core_status = "complete", enabled = false, product_enabled = false, startup_verified = false,
    required_generated = {registry, protocol_c, protocol_h, stage_h}, missing_generated = {},
    platform_plan = profile({
        source = source,
        spec = {input_root = engine, generator_inputs = {workspace .. "/" .. generator, engine .. "/" .. protocol_xml}},
        units = {
            {relative = main, origin = "engine"},
            {relative = registry, origin = "module", generated = true},
            {relative = protocol_c, origin = "platform", generated = true},
        },
    }),
    vendors = profile({
        generated_inputs = {stage_h},
        groups = {
            ["jpeg-12"] = {files = {source .. "/" .. shared_c}, headers = {engine .. "/" .. shared_h}},
            ["jpeg-8"] = {files = {engine .. "/" .. shared_c}},
            fixture_data = {files = {}, exports = {generated_headers = {{input = engine .. "/" .. seed}}}},
        },
    }),
}
local inputs = {
    workspace = workspace, source_manifest = manifest, core = core, compression = compression,
    authored_headers = {header, extra_header},
    repositories = {
        {mount = "", commit = root_commit, files = root_files},
        {mount = "egp-engine/" .. vendor_prefix:sub(1, -2), commit = vendor_commit, files = vendor_files},
        {mount = "egp-engine", commit = engine_commit, files = engine_files},
    },
}

local mutate = {
    complete = function() end,
    missing_nested = function()
        vendor_files["src/common.c"] = nil
    end,
    stale_engine = function()
        inputs.repositories[3].commit = string.rep("e", 40)
    end,
    missing_compression = function()
        inputs.compression = nil
        plan.core_status = "partial"
        plan.missing_generated[1] = stage_h
    end,
    wrong_profile = function()
        plan.vendors.mode = "debug"
        return "Mismatched mirror inventory profile"
    end,
    short_manifest = function()
        table.remove(manifest.sources)
        return "Mirror unit count differs"
    end,
    reordered_manifest = function()
        manifest.sources[1], manifest.sources[2] = manifest.sources[2], manifest.sources[1]
        return "Mirror unit order differs at 1"
    end,
    repeated_generated = function()
        table.insert(plan.required_generated, registry)
        return "Repeated generated input: " .. registry
    end,
    authored_overlap = function()
        plan.platform_plan.units[2].generated = false
        return "Authored/generated overlap: " .. registry
    end,
    unplanned_staged = function()
        compression.produced_outputs[1] = "gen/unplanned.h"
        return "Unplanned compression output: gen/unplanned.h"
    end,
}

local case = fixture.case
local diagnostic = assert(mutate[case], "unknown fixture case")()
local ok, result = pcall(describe, plan, inputs)
if diagnostic then
    assert(not ok, case .. " unexpectedly accepted")
    assert(tostring(result):find(diagnostic, 1, true), case .. ": " .. tostring(result))
    return
end
assert(ok, tostring(result))

local function indexed(rows, field)
    local by_id = {}
    for _, row in ipairs(rows) do
        local key = assert(row[field], "missing row identity")
        assert(not by_id[key], "duplicate result row: " .. key)
        by_id[key] = row
    end
    return by_id
end

local function exact_roles(row, ...)
    local expected = {}
    for _, role in ipairs({...}) do
        expected[role] = true
        assert(row.roles[role] == true, "missing role: " .. role)
    end
    for role in pairs(row.roles) do
        assert(expected[role], "unexpected role: " .. role)
    end
end

assert(result.name == name and result.platform == "linux" and result.mode == "release")
assert(result.core_configuration_id == id and result.engine_commit == engine_commit)
assert(result.enabled == false and result.product_enabled == false)
assert(result.compile_eligible == false and result.header_closure_known == false)

local tracked = indexed(result.tracked, "workspace_path")
local unresolved = indexed(result.unresolved, "workspace_path")
local generated = indexed(result.generated, "relative")
local function engine_row(relative, ...)
    local rel = "egp-engine/" .. relative
    local row = case == "stale_engine" and unresolved[rel] or tracked[rel]
    assert(row and row.repository == "egp-engine" and row.relative == relative)
    assert(row.commit == inputs.repositories[3].commit)
    assert(row.blob == engine_files[relative].blob and row.mode == engine_files[relative].mode)
    exact_roles(row, ...)
    if case == "stale_engine" then
        assert(tracked[rel] == nil and row.reason == "engine_revision_differs")
    else
        assert(unresolved[rel] == nil and row.reason == nil)
    end
end

engine_row(main, "engine")
engine_row(header, "header", "include")
engine_row(extra_header, "include")
engine_row(protocol_xml, "platform_generator")
engine_row(seed, "generator:fixture_data")
assert(not tracked["egp-engine/main/unlisted.h"] and not unresolved["egp-engine/main/unlisted.h"])

local root_row = assert(tracked[generator])
assert(root_row.repository == "" and root_row.commit == root_commit and root_row.relative == generator)
assert(root_row.blob == root_files[generator].blob and root_row.mode == root_files[generator].mode)
exact_roles(root_row, "platform_generator")

local common_key = "egp-engine/" .. shared_c
local common = case == "missing_nested" and unresolved[common_key] or tracked[common_key]
assert(common)
exact_roles(common, "vendor:jpeg-8", "vendor:jpeg-12")
if case == "missing_nested" then
    assert(not tracked[common_key] and common.reason == "missing_tracked_identity" and not common.blob)
else
    assert(common.repository == inputs.repositories[2].mount and common.commit == vendor_commit)
    assert(common.relative == "src/common.c" and common.blob == vendor_files["src/common.c"].blob)
    assert(common.mode == vendor_files["src/common.c"].mode and unresolved[common_key] == nil)
end
local vendor_header = assert(tracked["egp-engine/" .. shared_h])
assert(vendor_header.repository == inputs.repositories[2].mount and vendor_header.commit == vendor_commit)
assert(vendor_header.relative == "include/shared.h" and vendor_header.blob == vendor_files["include/shared.h"].blob)
exact_roles(vendor_header, "header:jpeg-12")
assert(#result.tracked == (case == "stale_engine" and 3 or case == "missing_nested" and 7 or 8))
assert(#result.unresolved == (case == "stale_engine" and 5 or case == "missing_nested" and 1 or 0))

assert(#result.generated == 4)
for i, relative in ipairs(plan.required_generated) do
    assert(result.generated[i].relative == relative and not tracked["egp-engine/" .. relative])
end
exact_roles(assert(generated[registry]), "core", "module")
exact_roles(assert(generated[protocol_c]), "core", "platform")
exact_roles(assert(generated[protocol_h]), "core", "header")
exact_roles(assert(generated[stage_h]), "vendor", "header")
if case == "missing_compression" then
    assert(result.core_status == "partial" and result.compression_inventory_missing == true)
    assert(#result.staged == 0 and #result.missing_generated == 1 and result.missing_generated[1] == stage_h)
else
    assert(result.core_status == "complete" and result.compression_inventory_missing == false)
    assert(#result.missing_generated == 0 and #result.staged == 1)
    assert(result.staged[1].relative == "compression/" .. stage_h and result.staged[1].output == stage_h)
end
