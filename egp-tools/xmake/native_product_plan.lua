-- Include only beside the isolated native profile target. Read an existing
-- generation leaf without scheduling its producer or materializing a mirror.
local workspace = path.absolute(path.join(os.scriptdir(), "../.."))

option("egp_product_configuration")
    set_showmenu(true)
    set_description("Expected core configuration ID of the existing native profile")
option_end()

target("egp-native-product-plan")
    set_kind("phony")
    set_default(false)
    set_group("native/profiles")
    on_build(function (target)
        local plat, arch = target:plat(), target:arch()
        local name, mode = get_config("egp_native_profile"), get_config("mode")
        local comparison, action = get_config("egp_engine_target"), get_config("egp_core_action")
        local id = get_config("egp_product_configuration")
        assert(os.host() == plat and ((plat == "windows" and arch == "x64")
            or (plat == "linux" and arch == "x86_64")), "Expected a native desktop profile")
        assert((mode == "debug" or mode == "release") and (name == "native_editor"
            or name == "native_template_" .. mode) and comparison and name == "native_" .. comparison,
            "Expected one matching native profile and comparison")
        assert(action == "generate" or action == "full", "A generated core profile is required")
        assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$"), "Expected core configuration ID")

        local layout = import("layout", {rootdir = path.join(workspace, "egp-tools/xmake")})
        local root = layout.generated_root(workspace)
        local profile = get_config("egp_profile_output")
        assert(profile and path.is_absolute(profile), "Expected an absolute profile directory")
        local mirror = layout.contained_path(profile, root)
        local output = layout.contained_path(mirror .. ".product-plan.json", root)
        assert(mirror ~= root and os.isdir(mirror), "Expected existing native profile directory")
        assert(not os.isfile(output) and not os.isdir(output), "Product inventory already exists")
        local json = import("core.base.json")
        local function read(file)
            local data = json.loadfile(path.join(mirror, file))
            assert(data and data.name == name and data.mode == mode and data.platform == plat
                and data.product_enabled == false, "Mismatched profile input: " .. file)
            return data
        end
        local status = read("status.json")
        local selection = read("selection.json")
        local core = read("core-generation.json")
        local sources = read("sources.json")
        assert(status.stage == "complete" and status.enabled == false and status.startup_verified == false
            and status.arch == arch and status.comparison == comparison and status.core_action == action
            and sources.enabled == false and sources.startup_verified == false and sources.parity
            and sources.comparison == comparison, "Expected disabled, finished profile receipts")
        assert(core.configuration_id == id and status.core_configuration_id == id
            and sources.core_configuration_id == id, "Profile configuration mismatch")
        assert((core.generation_status == "partial" or core.generation_status == "complete")
            and core.generation_status == status.core_status and sources.core_generation_status == status.core_status
            and (#core.missing_outputs == 0) == (core.generation_status == "complete")
            and status.core_produced_count == #core.produced_outputs and status.core_missing_count == #core.missing_outputs
            and sources.core_produced_count == status.core_produced_count
            and sources.core_missing_count == status.core_missing_count, "Inconsistent core generation receipts")
        local complete = core.generation_status == "complete" and sources.status == "listed_inputs_present"
        assert((sources.status == "listed_inputs_present" or sources.status == "missing_generated")
            and status.source_manifest_status == sources.status and status.status == (complete and "generated" or "partial"),
            "Inconsistent source inventory status")

        local engine = path.join(workspace, "egp-engine")
        local api = import("native_product_plan", {rootdir = path.join(engine, "xmake")})
        local paths = {workspace = workspace, original = engine, source = mirror, generated = mirror,
            bin = path.join(mirror, "bin")}
        local plan = api.describe(paths, selection, {arch = arch, core_configuration_id = id, source_manifest = sources}, core)
        assert(plan.status == "described", plan.reason or "Unsupported native product inputs")
        assert(plan.source_manifest_matched == true, "Unmatched native source manifest")
        assert(plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false
            and plan.core_configuration_id == id and plan.core_status == core.generation_status, "Unexpected native product plan")
        local projection = import("native_graph_projection", {rootdir = path.join(engine, "xmake")})
            .describe(selection, core, plan, paths)
        local platform, vendors = plan.platform_plan, plan.vendors
        local groups = table.keys(vendors.groups)
        table.sort(groups)
        json.savefile(output, {
            schema = 1, name = name, platform = plat, arch = arch, mode = mode, status = plan.status,
            core_action = action, core_status = plan.core_status, core_configuration_id = id,
            engine_commit = core.commit, profile_status = status.status,
            enabled = false, product_enabled = false, startup_verified = false,
            compile_eligible = false, link_eligible = false, compile_output = false, link_output = false,
            required_generated = plan.required_generated, missing_generated = plan.missing_generated,
            required_vendor_groups = groups, unavailable = plan.unavailable,
            full_vendor_closure_known = plan.full_vendor_closure_known,
            units = platform.units, entry = platform.entry, console = platform.console,
            compile = platform.compile, link = platform.link,
            vendor_objects = vendors.objects, vendor_groups = vendors.groups
        })
        print("egp-native-product-plan %s %s required=%d missing=%d product_enabled=false",
            name, id, #plan.required_generated, #plan.missing_generated)
        return projection
    end)
target_end()
