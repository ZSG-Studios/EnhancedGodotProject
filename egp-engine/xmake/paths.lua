-- Cross-drive path.relative may return an absolute path on Windows.
-- Such results are external inputs, never children to append under a mirror.
function contained_relative(relative)
    local value=relative:gsub("\\","/")
    if path.is_absolute(relative) or value:match("^%a:") or value:sub(1,1)=="/" then return false end
    for part in value:gmatch("[^/]+") do if part==".." then return false end end
    return true
end

function relative_inside(file, root)
    local relative=path.relative(file,root)
    if contained_relative(relative) then return relative end
end

function remap(file, original, mirror)
    local relative=relative_inside(file,original)
    if relative then return path.join(mirror,relative) end
    return file
end

-- xmake normalizes sourcefiles to project-relative keys. For a nonexistent
-- always_added source its implicit fileconfig map retains the absolute key.
-- Register the normalized key explicitly so fresh and existing trees agree.
function add_source(target, file, options)
    options=options or {}
    options.always_added=true
    target:add("files",file,options)
    target:fileconfig_set(path.relative(file,os.projectdir()),options)
end
