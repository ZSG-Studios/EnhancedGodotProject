-- Explicit action for the isolated Linux profile owner. Pass the spec returned
-- by platforms/spec.lua for the same caller-owned generated directory.
function generate(python, generated, spec)
    assert(os.host() == "linux" and spec.arch == "x86_64",
        "Wayland generation requires native Linux x86_64")
    assert(path.is_absolute(python) and os.isfile(python), "Require an explicit local Python")
    assert(path.is_absolute(generated) and path.is_absolute(spec.input_root),
        "Wayland input and output roots must be absolute")

    local generator, manifest = spec.wayland_generator, spec.wayland_manifest
    assert(generator and manifest and os.isfile(generator) and os.isfile(manifest)
        and path.filename(generator) == "wayland.py"
        and manifest == path.join(path.directory(generator), "wayland-protocols.json"),
        "Require the declared Wayland generator and its protocol manifest")

    local json = import("core.base.json")
    local protocols = json.loadfile(manifest)
    assert(type(protocols) == "table" and #protocols > 0 and #protocols == #spec.generated_sources,
        "Incomplete Wayland protocol declaration")
    assert(#spec.generator_inputs == #protocols + 2
        and spec.generator_inputs[1] == generator and spec.generator_inputs[2] == manifest,
        "Incomplete Wayland generator input list")

    local directory = path.join(generated, "platform/linuxbsd/wayland/protocol")
    local expected, headers, sources, seen = {}, {}, {}, {}
    for index, pair in ipairs(protocols) do
        local name, xml = pair[1], pair[2]
        assert(type(name) == "string" and name:match("^[%w_%-]+$") and not seen[name],
            "Invalid or duplicate Wayland protocol name")
        seen[name] = true
        local input = xml:sub(1, 1) == "#" and path.join(spec.input_root, xml:sub(2))
            or path.join(spec.input_root, "platform/linuxbsd/wayland", xml)
        assert(input == spec.generator_inputs[index + 2] and os.isfile(input),
            "Missing or mismatched Wayland protocol XML: " .. name)

        local header = path.join(directory, name .. ".gen.h")
        local source = path.join(directory, name .. ".gen.c")
        assert(source == spec.generated_sources[index], "Mismatched Wayland generated unit: " .. name)
        headers[index], sources[index] = header, source
        expected[#expected + 1] = {input = input, output = header}
        expected[#expected + 1] = {input = input, output = source}
    end

    -- The existing builder resolves the scanner and runs one scan per declared
    -- input/mode. Keep header rewrites and receipt creation with that builder.
    os.vrunv(python, {"-B", generator, "--engine", spec.input_root, "--generated", generated})

    local receipt = path.join(directory, "receipt.json")
    local outputs = json.loadfile(receipt)
    assert(type(outputs) == "table" and #outputs == #expected, "Incomplete Wayland generation receipt")
    for index, pair in ipairs(expected) do
        local entry = outputs[index]
        assert(type(entry) == "table" and entry.input == pair.input and entry.output == pair.output
            and os.isfile(pair.output), "Mismatched Wayland output: " .. pair.output)
        assert(hash.sha256(pair.input):lower() == entry.input_sha256
            and hash.sha256(pair.output):lower() == entry.output_sha256,
            "Wayland receipt digest mismatch: " .. pair.output)
    end

    return {
        headers = headers,
        sources = sources,
        receipt = receipt,
        enabled = false,
        product_enabled = false,
        startup_verified = false
    }
end
