-- Isolated live extraction; caller supplies trusted decoded receipts and paths.
-- No report serialization, target registration, generation or build activation.
local helpers = os.scriptdir()

function prepare(paths, selection, options, core, inputs, admission)
    assert(type(options) == "table" and options.source_manifest == inputs.source_manifest
        and options.core_configuration_id == admission.configuration_id
        and core == inputs.core and core.configuration_id == admission.configuration_id,
        "Mismatched live preparation records")
    -- Reuse actual production describe, including all physical input checks.
    local plan = import("native_product_plan", {rootdir = helpers}).describe(paths, selection, options, core)
    assert(plan.status == "described" and plan.stage == "inventory"
        and plan.source_manifest_matched == true and plan.core_status == "complete"
        and plan.core_configuration_id == admission.configuration_id,
        "Native live plan preparation failed")
    -- Caller must independently authorize THIS live plan, not a serialized ID.
    -- Do not mutate or manufacture admission.plan/inputs.plan inside extraction.
    return {plan = plan, status = "awaiting_independent_physical_admission",
        product_enabled = false, compile_eligible = false, startup_verified = false}
end

function inspect(prepared, inputs, admission)
    assert(prepared.status == "awaiting_independent_physical_admission"
        and inputs.plan == prepared.plan and admission.plan == prepared.plan,
        "Independent original live plan binding required")
    return import("native_object_physical", {rootdir = helpers}).inspect(prepared.plan, inputs, admission)
end
