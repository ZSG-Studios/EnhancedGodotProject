local json = import("core.base.json")
local config = import("core.project.config")

function validate(root, prefix, plat, arch)
    local manifest = config.get("egp_bindings_prebuilt_inputs")
    local sha = config.get("egp_bindings_prebuilt_inputs_sha256")
    assert(manifest and sha, "Prebuilt bindings require manifest plus pinned SHA256")
    local argv = {path.join(root, "egp-gde/xmake/bindings_prebuilt.py"),
        "--manifest", path.absolute(manifest, root), "--sha256", sha,
        "--mode", config.get("mode") or "debug", "--platform", plat, "--arch", arch,
        "--precision", config.get("egp_precision") or "single", "--prefix", prefix}
    if config.get("egp_editor") then table.insert(argv, "--editor"); table.insert(argv, path.absolute(config.get("egp_editor"), root)) end
    if config.get("egp_api") then table.insert(argv, "--api"); table.insert(argv, path.absolute(config.get("egp_api"), root)) end
    return json.decode(os.iorunv(config.get("egp_python") or (os.host() == "windows" and "python" or "python3"), argv))
end
