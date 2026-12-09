-- Shared generated-data layout; no configure-time filesystem mutation.
-- Explicit roots are for an authorized isolated builder, never an input checkout.
-- Keep source/workspace identities separate from all mutable generated state.
function generated_root(workspace, explicit)
    workspace = path.normalize(path.absolute(workspace))
    if not explicit then return path.join(workspace, ".egp-data") end
    assert(path.is_absolute(explicit), "Explicit generated root must be absolute")
    local root = path.normalize(explicit)
    assert(path.filename(root) == ".egp-data", "Explicit generated root must name .egp-data")
    local parent = path.directory(root)
    local portable_parent = parent:gsub("\\", "/")
    assert(portable_parent ~= "/" and portable_parent ~= "." and
        not portable_parent:match("^[A-Za-z]:/?$"), "Generated root requires an isolated project directory")
    return root
end

-- Python producer plans return filesystem-canonical path casing. xmake's
-- relative path comparison is case-sensitive even on Windows; compare using
-- host path semantics without weakening parent/sibling/drive escape checks.
function contained_path(candidate, root, message)
    assert(path.is_absolute(candidate) and path.is_absolute(root), "Containment paths must be absolute")
    candidate = path.normalize(path.absolute(candidate))
    root = path.normalize(path.absolute(root))
    local compared_candidate, compared_root = candidate, root
    if os.host() == "windows" then
        compared_candidate, compared_root = candidate:lower(), root:lower()
    end
    local relative = path.relative(compared_candidate, compared_root):gsub("\\", "/")
    assert(relative ~= ".." and relative:sub(1, 3) ~= "../" and not path.is_absolute(relative),
        message or "Generated output must remain under selected data root")
    return candidate
end

function install_prefix(workspace, plat, arch, mode, explicit, generated_override)
    workspace = path.normalize(path.absolute(workspace))
    local generated = generated_root(workspace, generated_override)
    local prefix = explicit and path.absolute(explicit, workspace) or
        path.join(generated, "build", "xmake", plat, arch, mode or "debug", "install", "project")
    prefix = path.normalize(prefix)
    local relative = path.relative(prefix, generated):gsub("\\", "/")
    assert(relative ~= ".." and relative:sub(1, 3) ~= "../" and not path.is_absolute(relative),
        "Addon staging prefix must remain under this workspace .egp-data")
    return prefix
end
