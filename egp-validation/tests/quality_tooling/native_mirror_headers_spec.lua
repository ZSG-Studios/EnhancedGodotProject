-- All input records are inert declarations. No runtime path is opened.
local input_root, mirror = "/fixture/engine", "/fixture/mirror"
local engine_commit, nested_commit = string.rep("a", 40), string.rep("b", 40)
local id = string.rep("c", 64)
local profile = "native_template_release"
local main = "main/main.h"
local extra = "main/extra.h"
local bcdec = "thirdparty/misc/bcdec.h"
local jpeg = "thirdparty/libjpeg-turbo/src/jpeglib.h"
local jpeg_root = "thirdparty/libjpeg-turbo/src"
local icu_header = "thirdparty/icu4c/icudata.gen.h"
local icu_input = "thirdparty/icu4c/icudt_godot.dat"
local protocol = "gen/demo-protocol.h"
local icu_digest = string.rep("d", 64)

local function identity(record)
    record.name, record.mode, record.platform = profile, "release", "linux"
    return record
end

local function tracked(relative, digit, nested)
    return {
        workspace_path = "egp-engine/" .. relative,
        repository = nested and "egp-engine/thirdparty/libjpeg-turbo" or "egp-engine",
        commit = nested and nested_commit or engine_commit,
        blob = string.rep(digit, 40),
        roles = relative == icu_input and {["generator:icu4c"] = true} or {},
    }
end

local function inputs_for_case()
    local plan = {
        core_configuration_id = id, status = "described", source_manifest_matched = true, product_enabled = false,
        required_generated = {icu_header, protocol}, missing_generated = {},
        platform_plan = identity({
            source = mirror, spec = {input_root = input_root},
            compile = {includedirs = {mirror, mirror .. "/" .. jpeg_root}},
            units = {{relative = "main/main.cpp", options = {includedirs = {input_root .. "/" .. jpeg_root}}}},
        }),
        vendors = {
            generated_inputs = {icu_header},
            groups = {
                bcdec = {
                    headeronly = true, headers = {input_root .. "/" .. bcdec},
                    includedirs = {mirror .. "/thirdparty/misc"}, exports = {includedirs = {mirror}},
                },
                icu4c = {
                    exports = {generated_headers = {{input = input_root .. "/" .. icu_input, output = "icudata.gen.h"}}},
                },
                ["jpeg-8"] = {headers = {input_root .. "/" .. jpeg}, includedirs = {input_root .. "/" .. jpeg_root}},
                ["jpeg-12"] = {headers = {mirror .. "/" .. jpeg}, includedirs = {mirror .. "/" .. jpeg_root}},
            },
        },
    }
    local inputs = {
        core = identity({commit = {git_hash = engine_commit}, configuration_id = id,
            output_sha256 = {[icu_header] = icu_digest}}),
        source_manifest = identity({core_configuration_id = id, headers = {main, icu_header, protocol}}),
        authored_headers = {main, extra},
        compression = {output_sha256 = {[icu_header] = icu_digest}},
    }
    local inventory = identity({
        core_configuration_id = id, engine_commit = engine_commit, compression_inventory_missing = false,
        tracked = {tracked(main, "1"), tracked(extra, "2"), tracked(bcdec, "3"), tracked(jpeg, "4", true),
            tracked(icu_input, "5"), tracked("main/unlisted.h", "6")},
        generated = {{relative = icu_header, roles = {core = true, vendor = true}},
            {relative = protocol, roles = {platform = true}}},
        staged = {{output = icu_header, relative = "compression/" .. icu_header}},
    })
    return plan, inputs, inventory
end

local function exact_roles(row, ...)
    local expected = {}
    for _, role in ipairs({...}) do
        expected[role] = true
        assert(row.roles[role] == true, "missing header role: " .. role)
    end
    for role in pairs(row.roles) do assert(expected[role], "unexpected header role: " .. role) end
end

local function inspect(result)
    assert(result.name == profile and result.mode == "release" and result.platform == "linux")
    assert(result.core_configuration_id == id)
    assert(result.enabled == false and result.product_enabled == false)
    assert(result.compile_eligible == false and result.header_closure_known == false)
    local headers = {}
    for _, row in ipairs(result.headers) do
        assert(not headers[row.relative], "duplicate header: " .. row.relative)
        headers[row.relative] = row
    end
    return headers
end

local function exact_root(row, relative, declarations)
    assert(row.relative == relative and #row.declarations == #declarations, "wrong root group: " .. relative)
    for i, expected in ipairs(declarations) do
        local observed = row.declarations[i]
        assert(observed.role == expected[1] and observed.index == expected[2], "wrong root declaration")
    end
end

do
    local result = describe(inputs_for_case())
    local headers = inspect(result)
    assert(#result.issues == 0 and #result.headers == 6 and not headers["main/unlisted.h"])
    assert(#result.groups_without_headers == 1 and result.groups_without_headers[1] == "icu4c")
    exact_roles(headers[main], "manifest", "include")
    exact_roles(headers[extra], "include")
    exact_roles(headers[bcdec], "vendor:bcdec")
    assert(headers[bcdec].generated == false and headers[bcdec].repository == "egp-engine")
    assert(headers[bcdec].commit == engine_commit and headers[bcdec].blob == string.rep("3", 40))
    exact_roles(headers[jpeg], "vendor:jpeg-12", "vendor:jpeg-8")
    assert(headers[jpeg].generated == false and headers[jpeg].repository == "egp-engine/thirdparty/libjpeg-turbo")
    assert(headers[jpeg].commit == nested_commit and headers[jpeg].blob == string.rep("4", 40))
    exact_roles(headers[icu_header], "manifest", "required", "export:icu4c")
    assert(headers[icu_header].generated and headers[icu_header].sha256 == icu_digest)
    assert(headers[icu_header].staged == "compression/" .. icu_header and headers[icu_header].blob == nil)
    exact_roles(headers[protocol], "manifest", "required")
    assert(headers[protocol].generated and headers[protocol].sha256 == nil and headers[protocol].staged == nil)
    assert(#result.roots == 3)
    exact_root(result.roots[1], "", {{"export:bcdec", 1}, {"platform", 1}})
    exact_root(result.roots[2], "thirdparty/misc", {{"vendor:bcdec", 1}})
    exact_root(result.roots[3], jpeg_root,
        {{"vendor:jpeg-12", 1}, {"vendor:jpeg-8", 1}, {"platform", 2}, {"unit:main/main.cpp", 1}})
end

local issue_cases = {
    {"missing header-only declaration", function(plan)
        plan.vendors.groups.bcdec.headers = {}
    end, {{"missing_header_only_declaration", "bcdec"}}, function(headers, result)
        assert(not headers[bcdec] and #result.groups_without_headers == 2)
        assert(result.groups_without_headers[1] == "bcdec" and result.groups_without_headers[2] == "icu4c")
    end},
    {"ambiguous generated leaf", function(plan)
        table.insert(plan.vendors.generated_inputs, "other/icudata.gen.h")
    end, {{"unresolved_generated_export", "icu4c"}}, function(headers)
        exact_roles(headers[icu_header], "manifest", "required")
    end},
    {"missing generator role", function(_, _, inventory)
        inventory.tracked[5].roles = {}
    end, {{"missing_generator_input", "icu4c"}}},
    {"mismatched digest", function(_, inputs)
        inputs.compression.output_sha256[icu_header] = string.rep("e", 64)
    end, {{"staged_header_identity", icu_header}}, function(headers)
        assert(headers[icu_header].sha256 == icu_digest and headers[icu_header].staged == nil)
    end},
    {"missing core digest", function(_, inputs)
        inputs.core.output_sha256[icu_header] = nil
    end, {{"missing_core_digest", icu_header}, {"staged_header_identity", icu_header}}, function(headers)
        assert(headers[icu_header].sha256 == nil and headers[icu_header].staged == nil)
    end},
    {"missing generated header", function(plan)
        plan.missing_generated = {protocol}
    end, {{"missing_generated_header", protocol}}, function(headers)
        exact_roles(headers[protocol], "manifest", "required")
    end},
    {"missing manifest header", function(_, inputs)
        table.remove(inputs.source_manifest.headers)
    end, {{"missing_manifest_header", protocol}}, function(headers)
        exact_roles(headers[protocol], "required")
    end},
    {"conflicting origins", function(_, inputs)
        table.insert(inputs.authored_headers, icu_header)
    end, {{"header_origin_conflict", icu_header}}, function(headers)
        assert(headers[icu_header].generated and headers[icu_header].sha256 == icu_digest)
        exact_roles(headers[icu_header], "manifest", "include", "required", "export:icu4c")
    end},
}

for _, case in ipairs(issue_cases) do
    local label, mutate, expected, verify = case[1], case[2], case[3], case[4]
    local plan, inputs, inventory = inputs_for_case()
    mutate(plan, inputs, inventory)
    local result = describe(plan, inputs, inventory)
    local headers = inspect(result)
    assert(#result.issues == #expected, label .. ": wrong issue count")
    for i, issue in ipairs(result.issues) do
        assert(issue.reason == expected[i][1] and issue.input == expected[i][2], label .. ": wrong issue")
    end
    if verify then verify(headers, result) end
end

local rejection_cases = {
    {"mismatched configuration", function(_, _, inventory)
        inventory.core_configuration_id = string.rep("e", 64)
    end, "Expected matched native mirror inputs"},
    {"wrong generated count", function(_, _, inventory)
        table.remove(inventory.generated)
    end, "Generated header inventory count differs"},
    {"wrong generated order", function(_, _, inventory)
        local rows = inventory.generated
        rows[1], rows[2] = rows[2], rows[1]
    end, "Generated header inventory order differs"},
}

for _, case in ipairs(rejection_cases) do
    local label, mutate, diagnostic = case[1], case[2], case[3]
    local plan, inputs, inventory = inputs_for_case()
    mutate(plan, inputs, inventory)
    local ok, failure = pcall(describe, plan, inputs, inventory)
    assert(not ok and tostring(failure):find(diagnostic, 1, true), label .. ": " .. tostring(failure))
end

print(("native_mirror_headers: PASS (%d cases)"):format(1 + #issue_cases + #rejection_cases))
