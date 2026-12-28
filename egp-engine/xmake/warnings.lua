-- Compiler warnings for every first-party and bundled C/C++ target: the engine,
-- its bundled libraries (egp-engine-vendor-*), godot-cpp and the native addons.
--
-- This is upstream Godot's "extra" level (warnings=extra, the level its CI uses),
-- read from SConstruct at the synced upstream commit b05456ca, for the compilers
-- EGP builds with: GCC on Linux (the pinned GCC is 16) and MSVC on Windows.
-- Upstream's exceptions (its /wd... and -Wno-... flags) are not taken over: each
-- waits for the owner's decision, so every warning they would hide is shown.
--
-- Not taken over, with upstream's reason:
--   MSVC: /wd4100 unreferenced formal parameter ("doesn't play nice with polymorphism"),
--         /wd4127 conditional expression is constant, /wd4201 nameless struct/union
--         ("only relevant for C89"), /wd4244 /wd4245 /wd4267 narrowing conversions
--         ("unavoidable at this scale"), /wd4305 truncation ("double to float or real_t,
--         too hard to avoid"), /wd4324 padding for an alignment specifier,
--         /wd4514 unreferenced inline function removed, /wd4714 __forceinline not
--         inlined, /wd4820 padding added after a member.
--   GCC:  -Wno-unused-parameter (no reason given), -Wno-misleading-indentation (no
--         reason given), -Wno-sfinae-incomplete for GCC 16 ("flags type-incompleteness
--         assertions on their intended behavior", GH-119269; EGP fixed the cause instead).
--   Bundled libraries: upstream compiles every thirdparty/ source with warnings off
--         (env.disable_warnings() in 45 SCsub files; no reason given), and Embree with
--         /wd4324 (modules/raycast/SCsub). Here they get the engine's set like any code.
--   Upstream's GCC 10 and GCC 12 exceptions do not apply to GCC 16.

local gcc_c_and_cxx = {
    "-Wall", "-Wextra", "-Wwrite-strings", "-Wshadow",
    "-Walloc-zero", "-Wduplicated-branches", "-Wduplicated-cond", "-Wstringop-overflow=4",
    "-Wattribute-alias=2", "-Wlogical-op",
}
-- Upstream passes -Wenum-conversion to C and C++ alike. GCC implements it for C only
-- and reports the option itself as a warning in C++ units, so it goes to C here.
local gcc_c = {"-Wenum-conversion"}
local gcc_cxx = {"-Wctor-dtor-privacy", "-Wnon-virtual-dtor", "-Wplacement-new=1", "-Wvirtual-inheritance"}
local msvc = {"/W4"}

-- The warning flags for one platform as plain lists, for builds that are not xmake targets
-- (EGP-Tools' CMake adapter): {c_and_cxx = {...}, c = {...}, cxx = {...}}.
-- platform is "windows" (MSVC) or "linux" (GCC). Each call returns fresh tables.
function lists(platform)
    if platform == "windows" then
        return {c_and_cxx = table.join(msvc), c = {}, cxx = {}}
    end
    assert(platform == "linux", "EGP warnings exist for linux and windows only, not " .. tostring(platform))
    return {c_and_cxx = table.join(gcc_c_and_cxx), c = table.join(gcc_c), cxx = table.join(gcc_cxx)}
end

function apply(target)
    if target:data("egp.warnings.applied") then return end
    target:data_set("egp.warnings.applied", true)
    local flags = lists(target:is_plat("windows") and "windows" or "linux")
    target:add("cxflags", flags.c_and_cxx, {force = true})
    if #flags.c > 0 then target:add("cflags", flags.c, {force = true}) end
    if #flags.cxx > 0 then target:add("cxxflags", flags.cxx, {force = true}) end
end
