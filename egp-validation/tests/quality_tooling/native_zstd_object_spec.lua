-- Replace only the modeled Zstandard recipe with the actual ordered recipe.
cache["core.base.json"] = {}
cache.engine_extra = {append = function() end}
env.json = {loadfile = function(file)
    assert(file == "/helpers/engine-lists.json")
    return recipe_data
end}
function table.join2(out, values)
    append(out, values)
end

local zstd
for _, group in ipairs(import("zstd_engine_recipe").source_groups(mirror, plat, arch, mode)) do
    if group.name == "zstd" then
        assert(not zstd)
        zstd = group
    end
end
assert(zstd)
local zstd_prefix = join(mirror, "thirdparty/zstd")
local assembly = join(zstd_prefix, "decompress/huf_decompress_amd64.S")
local cfiles = recipe_data.groups.zstd.files
assert(#cfiles == 26 and #zstd.files == #cfiles + (windows and 0 or 1))
for index, file in ipairs(cfiles) do
    assert(file:match("%.c$") and zstd.files[index] == join(zstd_prefix, file))
end
if not windows then
    assert(zstd.files[#zstd.files] == assembly)
end
recipes.zstd = zstd
for _, file in ipairs(zstd.files) do
    present[file] = true
end

-- Typed observation controls
local control = fixture.control
local zstd_record, product_record = records[#records - 1], records[#records]
assert(zstd_record.name == "egp-native-vendor-zstd")
assert(product_record.name == "egp-native-product-objects")
assert(#zstd_record.batches == 1)
local c_batch = zstd_record.batches[1]
assert(c_batch.sourcekind == "cc" and #c_batch.sourcefiles == #zstd.files)
for index, source in ipairs(c_batch.sourcefiles) do
    assert(source == zstd.files[index])
    assert(c_batch.objectfiles[index] == zstd_record.name .. "/" .. index .. ".o")
end

local expected
if not windows then
    local source = table.remove(c_batch.sourcefiles)
    local output = table.remove(c_batch.objectfiles)
    table.remove(c_batch.flags)
    local flags = {"-c", "-m64"}
    local assembly_batch = {
        sourcekind = "as", driver = "gcc", arch = "x86_64", language = "assembler-with-cpp",
        sourcefiles = {source}, objectfiles = {output}, flags = {flags},
    }
    assert(source == assembly and #c_batch.sourcefiles == #cfiles)
    table.insert(zstd_record.batches, assembly_batch)

    if control == "omission" then
        table.remove(zstd_record.batches)
        expected = "Missing native object sources"
    elseif control == "wrong_owner" then
        table.insert(product_record.batches, assembly_batch)
        expected = "Extra, repeated or misclassified native source"
    elseif control == "duplicate_object" then
        assembly_batch.objectfiles[1] = c_batch.objectfiles[1]
        expected = "Repeated native object output"
    elseif control == "wrong_family" then
        zstd_record.family = "msvc"
        expected = "Wrong native object owner, configuration or driver"
    elseif control == "wrong_driver" then
        assembly_batch.driver = "as"
        expected = "Unknown Zstandard assembly driver, ABI or preprocessing mode"
    elseif control == "wrong_settings" then
        table.insert(flags, "-m32")
        expected = "Conflicting Zstandard assembly driver switch"
    elseif control == "former" then
        expected = "Extra, repeated or misclassified native source"
    else
        assert(control == "complete")
    end
else
    assert(control == "complete")
end

local ok, result = pcall(import("native_object_commands").check, plan, records)
if expected then
    assert(not ok and tostring(result):find(expected, 1, true), tostring(result))
else
    assert(ok, result)
    assert(result.targets == #records)
    assert(result.resources == (windows and 1 or 0))
    assert(result.compiled + result.resources == #sources + #names - 2 + #zstd.files)
    assert(result.product_enabled == false and result.startup_verified == false and result.link_verified == false)
end
