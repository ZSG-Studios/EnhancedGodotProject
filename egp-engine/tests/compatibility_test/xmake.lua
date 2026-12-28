-- Existing native fixture compiled directly; no SConstruct or source mutation.
local fixture_root = os.scriptdir()
local workspace = path.absolute(path.join(fixture_root, "../../.."))
local helper = path.join(workspace, "egp-tools/xmake/validation/compatibility.py")
local output = path.join(workspace, ".egp-data/build/xmake/$(plat)/$(arch)/$(mode)/compatibility")

for _, name in ipairs({"egp_compatibility_editor", "egp_compatibility_references"}) do
    option(name)
        set_showmenu(true)
        set_description("Explicit offline compatibility fixture input")
    option_end()
end

target("egp-compatibility-native")
    set_kind("shared")
    set_default(false)
    set_basename("compatibility_test")
    set_languages("c11")
    set_optimize("none")
    set_symbols("debug")
    set_targetdir(path.join(output, "lib"))
    set_objectdir(path.join(output, "objects"))
    set_dependir(path.join(output, "deps"))
    add_files(path.join(fixture_root, "src/compat_checker.c"))
    add_includedirs(path.join(fixture_root, "src"), path.join(output, "interface"))
    before_build(function (target)
        assert(target:is_plat("linux") and target:arch() == "x86_64", "Compatibility fixture is currently qualified for Linux x86_64; Windows source ABI remains separate")
        local editor = get_config("egp_compatibility_editor") or get_config("egp_editor")
        assert(editor, "explicit matching --egp_compatibility_editor required")
        local base = path.directory(target:targetdir())
        os.execv(get_config("egp_python") or "python3", {helper, "prepare", "--root", workspace,
            "--output", base, "--editor", path.absolute(editor, workspace)})
    end)
target_end()

target("egp-compatibility-test")
    set_kind("phony")
    set_default(false)
    add_deps("egp-compatibility-native")
    on_build(function (target)
        local native = target:dep("egp-compatibility-native")
        local argv = {helper, "stage", "--root", workspace, "--output", path.directory(native:targetdir()), "--library", native:targetfile()}
        local references = get_config("egp_compatibility_references")
        if references then table.insert(argv, "--references"); table.insert(argv, path.absolute(references, workspace)) end
        os.execv(get_config("egp_python") or "python3", argv)
    end)
    on_run(function (target)
        local native = target:dep("egp-compatibility-native")
        local editor = get_config("egp_compatibility_editor") or get_config("egp_editor")
        local references = get_config("egp_compatibility_references")
        assert(editor and references, "run requires explicit matching editor and hashed local reference manifest")
        os.execv(get_config("egp_python") or "python3", {helper, "run", "--root", workspace,
            "--output", path.directory(native:targetdir()), "--library", native:targetfile(),
            "--editor", path.absolute(editor, workspace), "--references", path.absolute(references, workspace)})
    end)
target_end()
