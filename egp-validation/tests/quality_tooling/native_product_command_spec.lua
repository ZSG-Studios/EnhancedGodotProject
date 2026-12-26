-- Load the real command. Model xmake registration, receipts and its engine API.
local workspace = "/fixture"
local root = workspace .. "/.egp-data"
local mirror = root .. "/profile"
local output = mirror .. ".product-plan.json"
local engine = workspace .. "/egp-engine"
local id = string.rep("a", 64)
local case = fixture.case
local platform, mode, comparison, action = fixture.platform, fixture.mode, fixture.comparison, fixture.action
local arch = platform == "windows" and "x64" or "x86_64"
local name = "native_" .. comparison
local partial = case == "partial"
local core_state = partial and "partial" or "complete"
local inventory = partial and "missing_generated" or "listed_inputs_present"
local finished = partial and "partial" or "generated"
local unit = "modules/register_module_types.gen.cpp"
local required = {"modules/modules_enabled.gen.h", unit}
local missing = partial and {unit} or {}
local options = {egp_native_profile = name, mode = mode, egp_engine_target = comparison,
    egp_core_action = action, egp_product_configuration = id, egp_profile_output = mirror}

local function identity(fields)
    fields.name, fields.mode, fields.platform, fields.product_enabled = name, mode, platform, false
    return fields
end

local status = identity({arch = arch, core_action = action, comparison = comparison,
    stage = "complete", enabled = false, startup_verified = false, status = finished,
    core_configuration_id = id, core_status = core_state, source_manifest_status = inventory,
    core_produced_count = #required - #missing, core_missing_count = #missing})
local selection = identity({enabled = false, modules = {"alpha", "beta"},
    service_profile = {enabled = false, product_enabled = false}})
local core = identity({configuration_id = id, generation_status = core_state, commit = fixture.commit,
    produced_outputs = partial and {required[1]} or required, missing_outputs = missing})
local ordered_sources = {unit, "main.cpp"}
local sources = identity({schema = 1, enabled = false, startup_verified = false, parity = true,
    sources = {ordered_sources[1], ordered_sources[2]}, firstparty = {unit}, generated_sources = {unit},
    comparison = comparison, core_configuration_id = id, core_generation_status = core_state,
    core_produced_count = status.core_produced_count, core_missing_count = status.core_missing_count,
    status = inventory})
local receipts = {
    ["status.json"] = status, ["selection.json"] = selection,
    ["core-generation.json"] = core, ["sources.json"] = sources
}
local groups = {zlib = {}, alpha = {}}
local plan = {status = "described", stage = "inventory", source_manifest_matched = true,
    enabled = false, product_enabled = false, startup_verified = false,
    core_configuration_id = id, core_status = core_state, required_generated = required,
    missing_generated = missing, unavailable = {"fixture vendor"}, full_vendor_closure_known = false,
    platform_plan = {units = {{relative = unit, origin = "module"}, {relative = "main.cpp", origin = "engine"}},
        entry = {file = "main.cpp"}, console = {eligible = false}, compile = {kind = "declaration"},
        link = {kind = "declaration"}},
    vendors = {groups = groups, objects = {"zlib", "alpha"}}}

local projection_error = "fixture projection rejected live declaration"
local mutate = {
    projection_failure = function() return projection_error end,
    wrong_mode = function() options.mode = "invalid"; return "matching native profile" end,
    wrong_comparison = function() options.egp_engine_target = "template_release"; return "matching native profile" end,
    module_only = function() options.egp_engine_target = "modules_only"; return "matching native profile" end,
    plan_only = function() options.egp_core_action = "plan"; return "generated core profile is required" end,
    wrong_host = function() os.host = function() return "other" end; return "native desktop profile" end,
    malformed_id = function() options.egp_product_configuration = string.rep("A", 64); return "core configuration ID" end,
    coherent_stale_id = function()
        local stale = string.rep("b", 64)
        core.configuration_id, status.core_configuration_id, sources.core_configuration_id = stale, stale, stale
        return "Profile configuration mismatch"
    end,
    missing_core = function() receipts["core-generation.json"] = nil; return "Mismatched profile input" end,
    wrong_identity = function() selection.mode = "invalid"; return "Mismatched profile input: selection.json" end,
    wrong_receipt_action = function() status.core_action = "plan"; return "finished profile receipts" end,
    bad_counts = function() sources.core_produced_count = 99; return "Inconsistent core generation receipts" end,
    bad_inventory_status = function() status.status = "failed"; return "Inconsistent source inventory status" end,
    active_selection = function() selection.product_enabled = true; return "Mismatched profile input" end,
    existing_report = function() return "Product inventory already exists" end,
    unsupported_plan = function() plan.status = "unsupported"; plan.reason = "fixture unsupported"; return plan.reason end,
    wrong_plan_id = function() plan.core_configuration_id = string.rep("b", 64); return "Unexpected native product plan" end,
    active_plan = function() plan.startup_verified = true; return "Unexpected native product plan" end,
    stale_same_count_manifest = function()
        sources.sources[2] = "stale.cpp"
        return "fixture same-count manifest mismatch"
    end,
    unmatched_plan = function() plan.source_manifest_matched = false; return "Unmatched native source manifest" end,
    missing_match_flag = function() plan.source_manifest_matched = nil; return "Unmatched native source manifest" end
}

local callback, calls, writes, reads, printed, contained = nil, 0, 0, {}, 0, {}
local planned_paths, projected
local projection_imports, projection_calls = 0, 0
local declared_option, target_seen, kind_seen, default_seen = false, false, false, false
path = {
    join = function(...) return table.concat({...}, "/") end,
    absolute = function(value) assert(value == "/fixture/egp-tools/xmake/../.."); return workspace end,
    is_absolute = function(value) return value:sub(1, 1) == "/" end
}
os.scriptdir = function() return workspace .. "/egp-tools/xmake" end
os.host = function() return platform end
os.isdir = function(file) return file == mirror end
os.isfile = function(file) return case == "existing_report" and file == output end
os.vrunv = function() error("unexpected process") end
os.iorunv = os.vrunv
function option(value) assert(value == "egp_product_configuration"); declared_option = true end
function set_showmenu(value) assert(value == true) end
function set_description(value) assert(#value > 0) end
function option_end() end
function target(value) assert(declared_option and value == "egp-native-product-plan"); target_seen = true end
function set_kind(value) assert(target_seen and value == "phony"); kind_seen = true end
function set_default(value) assert(value == false); default_seen = true end
function set_group(value) assert(value == "native/profiles") end
function on_build(fn) callback = fn end
function target_end() assert(callback) end
function get_config(key)
    assert(not key:find("accesskit", 1, true), "unexpected ambient AccessKit configuration read")
    return options[key]
end
function print() printed = printed + 1 end
table.copy = function(t)
    local result = {}
    for key, value in pairs(t) do result[key] = value end
    return result
end
table.keys = function(t)
    local keys = {}
    for key in pairs(t) do keys[#keys + 1] = key end
    return keys
end

local disabled = {"enabled", "product_enabled", "startup_verified", "compile_eligible",
    "link_eligible", "compile_output", "link_output"}
function import(module, opts)
    if module == "layout" then
        assert(opts.rootdir == workspace .. "/egp-tools/xmake")
        return {
            generated_root = function(base) assert(base == workspace); return root end,
            contained_path = function(candidate, base)
                assert(base == root and candidate:sub(1, #root + 1) == root .. "/")
                contained[#contained + 1] = candidate
                return candidate
            end
        }
    elseif module == "core.base.json" then
        return {
            loadfile = function(file)
                assert(file:sub(1, #mirror + 1) == mirror .. "/")
                local basename = file:sub(#mirror + 2)
                local order = {"status.json", "selection.json", "core-generation.json", "sources.json"}
                assert(basename == order[#reads + 1], "unexpected or repeated receipt read: " .. basename)
                reads[#reads + 1] = basename
                return receipts[basename]
            end,
            savefile = function(file, report)
                writes = writes + 1
                assert(calls == 1 and writes == 1 and file == output)
                assert(projection_calls == 1 and report.graph_projection == nil
                    and report.registration == nil and report.comparison == nil)
                assert(plan.source_manifest_matched == true, "published an unmatched product inventory")
                assert(report.schema == 1 and report.name == name and report.platform == platform
                    and report.arch == arch and report.mode == mode and report.status == "described")
                assert(report.core_action == action and report.core_status == core_state
                    and report.core_configuration_id == id and report.profile_status == finished)
                assert(report.engine_commit == fixture.commit and report.engine_commit.git_hash == core.commit.git_hash)
                for _, key in ipairs(disabled) do assert(report[key] == false, key) end
                assert(report.required_generated == required and report.missing_generated == missing)
                assert(report.required_vendor_groups[1] == "alpha" and report.required_vendor_groups[2] == "zlib")
                assert(report.unavailable == plan.unavailable and report.full_vendor_closure_known == false)
                assert(report.units == plan.platform_plan.units and report.entry == plan.platform_plan.entry
                    and report.console == plan.platform_plan.console and report.compile == plan.platform_plan.compile
                    and report.link == plan.platform_plan.link)
                assert(report.vendor_objects == plan.vendors.objects and report.vendor_groups == groups)
            end
        }
    elseif module == "native_product_plan" then
        assert(opts.rootdir == engine .. "/xmake")
        return {describe = function(layout, selected, arguments, generated_core)
            calls = calls + 1
            assert(calls == 1 and selected == selection and generated_core == core)
            assert(layout.workspace == workspace and layout.original == engine and layout.source == mirror
                and layout.generated == mirror and layout.bin == mirror .. "/bin")
            planned_paths = layout
            assert(arguments.arch == arch and arguments.core_configuration_id == id)
            assert(#reads == 4 and reads[4] == "sources.json")
            assert(rawequal(arguments.source_manifest, sources), "expected the already-read source manifest")
            assert(arguments.accesskit == nil or arguments.accesskit == false, "default declares AccessKit")
            assert(arguments.accesskit_sdk == nil, "default requested an AccessKit SDK")
            assert(core.commit == fixture.commit and selected.enabled == false and selected.product_enabled == false)
            assert(selected.service_profile.enabled == false and selected.service_profile.product_enabled == false)
            assert(#selected.modules == 2 and selected.modules[1] == "alpha" and selected.modules[2] == "beta")
            assert(#arguments.source_manifest.sources == #ordered_sources, "expected unchanged source count")
            for i, expected in ipairs(ordered_sources) do
                if arguments.source_manifest.sources[i] ~= expected then
                    return {status = "unsupported", source_manifest_matched = false,
                        reason = "fixture same-count manifest mismatch"}
                end
            end
            return plan
        end}
    elseif module == "native_graph_projection" then
        projection_imports = projection_imports + 1
        assert(opts.rootdir == engine .. "/xmake" and calls == 1 and #reads == 4
            and projection_imports == 1 and writes == 0 and printed == 0)
        return {describe = function(selected, supplied_core, matched, layout)
            projection_calls = projection_calls + 1
            assert(projection_calls == 1 and selected == selection and supplied_core == core)
            -- Wrapped planners own their live result. The direct stub can also
            -- check reference identity for the plan and its original layout.
            assert(not planned_paths or (layout == planned_paths and matched == plan))
            assert(layout.workspace == workspace and layout.original == engine and layout.source == mirror
                and layout.generated == mirror and layout.bin == mirror .. "/bin")
            assert(matched.status == "described" and matched.stage == "inventory"
                and matched.source_manifest_matched == true and matched.enabled == false
                and matched.product_enabled == false and matched.startup_verified == false
                and matched.core_configuration_id == id and matched.core_status == core.generation_status)
            if case == "projection_failure" then error(projection_error) end
            projected = {
                registration = {status = "described", enabled = false, product_enabled = false,
                    compile_eligible = false, link_eligible = false, startup_verified = false},
                comparison = {schema = 1, canonical = '{"fixture":true}', enabled = false,
                    product_enabled = false, compile_eligible = false, link_eligible = false,
                    link_verified = false, startup_verified = false},
                core_configuration_id = id, core_status = core.generation_status,
            }
            return projected
        end}
    end
    error("unexpected import: " .. module)
end

assert(loadfile(fixture.command))()
assert(target_seen and kind_seen and default_seen and calls == 0 and writes == 0 and #reads == 0)
assert(projection_imports == 0 and projection_calls == 0)
local reason = mutate[case] and mutate[case]()
local ok, err = pcall(callback, {plat = function() return platform end, arch = function() return arch end})
if reason then
    assert(not ok and tostring(err):find(reason, 1, true), tostring(err))
    assert(writes == 0 and printed == 0)
    local reached_planner = case == "unsupported_plan" or case == "wrong_plan_id" or case == "active_plan"
        or case == "stale_same_count_manifest" or case == "unmatched_plan" or case == "missing_match_flag"
        or case == "projection_failure"
    assert(calls == (reached_planner and 1 or 0), "unexpected planner dispatch")
    local expected_projection = case == "projection_failure" and 1 or 0
    assert(projection_imports == expected_projection and projection_calls == expected_projection)
    if reached_planner then
        assert(#reads == 4, "planner rejection reread profile receipts")
    end
else
    assert(ok, tostring(err))
    assert(calls == 1 and writes == 1 and printed == 1)
    assert(projection_imports == 1 and projection_calls == 1 and rawequal(err, projected))
    assert(#contained == 2 and contained[1] == mirror and contained[2] == output)
    assert(table.concat(reads, ",") == "status.json,selection.json,core-generation.json,sources.json")
end
