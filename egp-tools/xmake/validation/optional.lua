-- Public producer contract checks, separate from fixture native compilation.
function normalize_arch(arch)
    return arch == "x64" and "x86_64" or arch
end

function validate(name, plat, arch, precision, execute)
    arch = normalize_arch(arch)
    assert(name == "fastnoise2", "unknown optional fixture")
    return arch
end
