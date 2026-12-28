-- Prepared inert controls only; caller may run in an independently admitted Lua.
function main()
    local api = import("native_object_physical", {rootdir = path.join(os.scriptdir(), "..")})
    local id, value = string.rep("1", 64), string.rep("2", 64)
    local rows = {['/inert/source.cpp'] = value}
    local pass = api.compare_samples(rows, {['/inert/source.cpp'] = value}, id, id)
    assert(pass.matched and pass.files == 1 and pass.compile_eligible == nil)
    assert(not api.compare_samples(rows, {}, id, id).matched)
    assert(not api.compare_samples(rows, {['/inert/source.cpp'] = string.rep("3", 64)}, id, id).matched)
    assert(not api.compare_samples(rows, {['/inert/source.cpp'] = value, ['/inert/extra'] = value}, id, id).matched)
    assert(not api.compare_samples(rows, {['/inert/source.cpp'] = value}, id, string.rep("4", 64)).matched)
    assert(not api.compare_samples({}, {}, id, id).matched)
    assert(not api.compare_samples({['/inert/source.cpp'] = "not-a-digest"}, {}, id, id).matched)
    print("native_object_physical: seven inert consistency controls passed")
end
