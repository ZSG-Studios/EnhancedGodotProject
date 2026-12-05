-- Public producer contract checks, separate from fixture native compilation.
function normalize_arch(arch)
    return arch == "x64" and "x86_64" or arch
end

function validate(name, plat, arch, precision, execute)
    arch = normalize_arch(arch)
    assert(name == "gpui" or name == "duckdb" or name == "fastnoise2", "unknown optional fixture")
    if name == "duckdb" then
        assert(plat == "windows" and arch == "x86_64", "DuckDB fixture requires the pinned Windows x64 MSVC SDK; Linux unsupported")
        assert(precision ~= "double", "DuckDB fixture requires single precision")
    end
    if name == "gpui" and execute then
        assert(plat == "linux", "Windows GPUI fixture opens native windows; separately scheduled runtime acceptance required")
    end
    return arch
end
