"""Windows x64 adapter for the EGP build driver: only what the platform forces. Standard library only."""
import ctypes
import re
import shutil
import subprocess
import sys

NAME = "windows"
ARCH = "x64"
# Short folder names under an output root: vendor builds overflow MAX_PATH with longer ones.
XMAKE_GLOBAL_DIR = "xg"
DOTNET_HOME_DIR = "dh"
MAX_OUTPUT_ROOT_LENGTH = 8
NATIVE_LIBRARY_SUFFIXES = (".dll",)


def compiler_env(env, settings):
    """Adds the variables the MSVC environment script sets. `settings.vcvars` is the path of vcvars64.bat."""
    if not settings.vcvars:
        raise SystemExit("windows builds need --vcvars <path of vcvars64.bat>")
    out = subprocess.run(["cmd", "/d", "/c", "call", settings.vcvars, ">nul", "&&", "set"], capture_output=True,
                         encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL)
    if out.returncode != 0:
        raise SystemExit(f"{settings.vcvars} failed: {out.stderr.strip()[:300]}")
    for line in out.stdout.splitlines():
        name, sep, value = line.partition("=")
        if sep and name and not name.startswith("="):
            # Windows variable names have no case; one spelling keeps "Path" from sitting beside "PATH".
            env[name.upper()] = value
    return env


def process_env(env):
    # Python reads text with the ANSI code page on Windows; build helpers read UTF-8 sources.
    env["PYTHONUTF8"] = "1"
    return env


# Compiler for the present test layer (egp-validation/vulkan-present-test-layer/build.py --compiler); the
# MSVC environment comes from compiler_env.
TEST_LAYER_COMPILER = "cl"


def configure_flags(settings):
    return ["--egp_python=" + sys.executable]


def editor_files(bin_dir):
    """The native editor files of one build; the first is the one that is run."""
    return [bin_dir / "godot.exe", bin_dir / "godot.console.exe"]


def bundle_arguments(bin_dir):
    return ["--console", str(bin_dir / "godot.console.exe")]


def test_binaries(build_dir):
    return sorted(p for p in build_dir.rglob("godot-tests*.exe") if p.is_file())


def link_test_data(tree):
    """The tests read <binary dir>\\..\\tests\\data, modules\\<module>\\tests\\data, version.py and misc: junction or copy them from the generated source."""
    for name in ("tests", "modules", "misc"):
        if not (tree / name).exists() and (tree / "source" / name).exists():
            subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(tree / name), str(tree / "source" / name)],
                           capture_output=True, stdin=subprocess.DEVNULL, check=True)
    if not (tree / "version.py").exists() and (tree / "source" / "version.py").exists():
        shutil.copyfile(tree / "source" / "version.py", tree / "version.py")


def first_line(command, env):
    try:
        out = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL).stdout
    except OSError as error:
        return f"{command[0]}: {error}"
    out = re.sub(r"\x1b\[[0-9;]*m", "", out)  # some tools colour their version line
    return (out.strip().splitlines() or ["?"])[0].strip()


def tool_versions(env, tool):
    return ["MSVC " + env.get("VCTOOLSVERSION", "?"),
            "Windows SDK " + env.get("WINDOWSSDKVERSION", "?").rstrip("\\"),
            first_line([tool("xmake"), "--version"], env),
            "dotnet " + first_line([tool("dotnet"), "--version"], env),
            first_line([tool("cmake"), "--version"], env),
            "ninja " + first_line([tool("ninja"), "--version"], env)]


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                ("ullAvailExtendedVirtual", ctypes.c_uint64)]


def memory_bytes():
    """Physical memory as this process sees it (GlobalMemoryStatusEx)."""
    status = _MemoryStatus()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return 0
    return int(status.ullTotalPhys)


def extra_stages():
    """Platform-only stages: name -> function(build). egp-tools/fbx2gltf is a Windows x64 tool."""
    return {"release-fbx2gltf": lambda build: build.stage_fbx2gltf("release"),
            "debug-fbx2gltf": lambda build: build.stage_fbx2gltf("debug")}


def xmake_compiler(env, tool, saved):
    """Identity of the compiler xmake used for the engine and addons, read from the compiler itself."""
    try:
        banner = subprocess.run([tool("cl")], capture_output=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL).stderr
    except OSError as error:
        banner = f"cl: {error}"
    return (banner.strip().splitlines() or ["cl: no banner"])[0].strip()
