-- Compose declaration receipts from the live, already matched product inputs.
local helpers = os.scriptdir()

function describe(selection, core, plan, paths)
    assert(plan.status == "described" and plan.stage == "inventory" and plan.source_manifest_matched == true
        and plan.enabled == false and plan.product_enabled == false and plan.startup_verified == false,
        "Expected a matched inactive product declaration")
    local platform, service = plan.platform_plan, selection.service_profile
    assert(selection.name == platform.name and selection.platform == platform.platform and selection.mode == platform.mode
        and service and service.tools == platform.tools and service.debug_features == platform.debug_features,
        "Mismatched native graph selection")
    local id, status = core.configuration_id, core.generation_status
    assert(type(id) == "string" and #id == 64 and id:match("^[0-9a-f]+$")
        and id == plan.core_configuration_id and (status == "complete" or status == "partial")
        and status == plan.core_status, "Mismatched native graph generation")
    assert(platform.source == paths.source and platform.generated == paths.generated
        and platform.spec.input_root == paths.original, "Mismatched native graph layout")

    local registration = import("native_registration_plan", {rootdir = helpers}).describe(selection, core)
    assert(registration.status == "described", registration.reason or "Unsupported native graph registration")
    local comparison = import("native_graph_comparison", {rootdir = helpers}).describe(plan, registration, {
        original = paths.original, mirror = paths.source, generated = paths.generated,
        bin = paths.bin, workspace = paths.workspace
    })
    return {registration = registration, comparison = comparison, core_configuration_id = id, core_status = status}
end
