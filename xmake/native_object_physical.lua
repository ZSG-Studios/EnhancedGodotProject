-- Opt-in prerequisite only. Does not issue native_object_plan verification.
-- Trusted caller owns an exact authorized path/digest allowlist; no discovery.
local helpers = os.scriptdir()

local function digest(v)
    return type(v) == "string" and #v == 64 and v:match("^[0-9a-f]+$")
end

-- Deterministic seam: observations are hashes, never a verification token.
function compare_samples(rows, observed, expected_id, actual_id)
    assert(type(rows) == "table" and type(observed) == "table", "Missing physical samples")
    local missing, count = {}, 0
    if not digest(expected_id) or actual_id ~= expected_id then
        missing[#missing + 1] = "configuration_identity"
    end
    for file, expected in pairs(rows) do
        count = count + 1
        if not digest(expected) or observed[file] ~= expected then
            missing[#missing + 1] = "file_identity:" .. file
        end
    end
    for file in pairs(observed) do
        if rows[file] == nil then missing[#missing + 1] = "unexpected_sample:" .. file end
    end
    if count == 0 then missing[#missing + 1] = "empty_physical_inventory" end
    table.sort(missing)
    return {matched = #missing == 0, missing = missing, files = count}
end

-- Exact trusted authorized files only, before source batches. Existing plan
-- and applicator validation remains mandatory and is not replaced here.
function inspect(plan, inputs, admission)
    assert(type(plan) == "table" and inputs.plan == plan, "Live plan identity required")
    assert(type(admission) == "table" and admission.plan == plan
        and admission.configuration_id == plan.core_configuration_id,
        "Independent exact physical-read scope required")
    local id = admission.configuration_id
    assert(digest(id) and type(admission.files) == "table", "Missing authorized fingerprints")
    local rows, observed = {}, {}
    local function require_file(file, expected)
        assert(type(file) == "string" and path.is_absolute(file)
            and path.normalize(file) == file and admission.files[file] == expected
            and digest(expected), "File outside exact authorized input scope")
        assert(not rows[file] or rows[file] == expected, "Conflicting physical fingerprint")
        rows[file] = expected
    end
    local function relative(root, rel)
        assert(type(rel) == "string" and rel ~= "" and not path.is_absolute(rel)
            and not rel:find("\\") and not rel:find("//", 1, true), "Invalid input relative path")
        for component in rel:gmatch("[^/]+") do
            assert(component ~= "." and component ~= "..", "Noncanonical input path")
        end
        return path.join(root, rel)
    end
    local platform, mirror, core = plan.platform_plan, inputs.mirror, inputs.core
    assert(platform and mirror and core and core.configuration_id == id
        and core.generation_status == "complete", "Incomplete physical generation context")
    for _, rel in ipairs(mirror.authored_files) do
        require_file(relative(platform.source, rel), mirror.sha256[rel])
    end
    for _, rel in ipairs(plan.required_generated) do
        require_file(relative(platform.generated, rel), core.output_sha256[rel])
    end
    -- Includes direct units, header-only providers and every vendor source.
    -- No hashes may be borrowed from existence-only producer flags.
    local function covered(file)
        assert(admission.files[file], "Missing independently pinned required input")
        require_file(file, admission.files[file])
    end
    for _, unit in ipairs(platform.units) do covered(unit.file) end
    for _, rel in ipairs(inputs.source_manifest.headers) do covered(relative(platform.source, rel)) end
    for _, group in pairs(plan.vendors.groups) do
        for _, file in ipairs(group.files) do covered(file) end
        for _, file in ipairs(group.headers or {}) do covered(file) end
    end
    for _, rel in ipairs(plan.vendors.generated_inputs) do covered(relative(platform.generated, rel)) end
    -- Additional host/tool/receipt fingerprints must be explicit authorized
    -- files. Reading a host JSON does not authenticate its current host.
    for _, role in ipairs({"host", "tools", "objects"}) do
        assert(type(admission[role]) == "table" and #admission[role] > 0,
            "Missing independent physical context: " .. role)
        for _, file in ipairs(admission[role]) do covered(file) end
    end
    for file in pairs(rows) do
        observed[file] = os.isfile(file) and hash.sha256(file):lower() or "missing"
    end
    local result = compare_samples(rows, observed, id, core.configuration_id)
    result.plan = plan
    result.core_configuration_id = id
    result.consistency = import("native_object_inputs", {rootdir = helpers}).describe(plan, inputs)
    result.status = "blocked"
    result.compile_eligible = false
    result.product_enabled = false
    result.startup_verified = false
    -- Hash samples are not path/host/tool provenance or an independent issuer.
    result.activation_missing = {"canonical_regular_path_admission", "current_native_host_admission",
        "installed_tool_object_provenance", "independent_verifier_issuance", "supported_load_lifetime"}
    return result
end
