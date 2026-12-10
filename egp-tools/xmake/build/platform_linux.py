"""Linux x86_64 adapter for the EGP build driver: only what the platform forces. Standard library only."""
import os
import re
import subprocess

NAME = "linux"
ARCH = "x86_64"
# Folder names under an output root.
XMAKE_GLOBAL_DIR = "xmake-global"
DOTNET_HOME_DIR = "dotnet-home"
MAX_OUTPUT_ROOT_LENGTH = None
NATIVE_LIBRARY_SUFFIXES = (".so",)


def compiler_env(env, settings):
    return env


def process_env(env):
    # xmake refuses to run as root unless told to, and the editor warns. Builds should run unprivileged;
    # these two keep a root build working where that is not set up yet.
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        env["XMAKE_ROOT"] = "y"
        env["GODOT_SILENCE_ROOT_WARNING"] = "1"
    return env


# Compiler for the present test layer (egp-validation/vulkan-present-test-layer/build.py --compiler).
TEST_LAYER_COMPILER = "g++"


def configure_flags(settings):
    return ["--cc=gcc", "--cxx=g++", "--ld=g++", "--sh=g++", "--ar=ar"]


def editor_files(bin_dir):
    """The native editor files of one build; the first is the one that is run."""
    return [bin_dir / "godot"]


def bundle_arguments(bin_dir):
    return []


def test_binaries(build_dir):
    return sorted(p for p in build_dir.rglob("godot-tests") if p.is_file())


def link_test_data(tree):
    """The tests read <binary dir>/../tests/data, modules/<module>/tests/data, version.py and misc: link them from the generated source."""
    for name in ("tests", "modules", "version.py", "misc"):
        if not (tree / name).exists() and (tree / "source" / name).exists():
            (tree / name).symlink_to(os.path.join("source", name))


def first_line(command, env):
    try:
        out = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL).stdout
    except OSError as error:
        return f"{command[0]}: {error}"
    out = re.sub(r"\x1b\[[0-9;]*m", "", out)  # some tools colour their version line
    return (out.strip().splitlines() or ["?"])[0].strip()


def tool_versions(env, tool):
    return [first_line([tool("gcc"), "--version"], env),
            first_line([tool("xmake"), "--version"], env),
            "dotnet " + first_line([tool("dotnet"), "--version"], env),
            first_line([tool("cmake"), "--version"], env),
            "ninja " + first_line([tool("ninja"), "--version"], env)]


def memory_bytes():
    """Memory this build may use: the control group limit when there is one, else the machine's memory."""
    try:
        limit = open("/sys/fs/cgroup/memory.max").read().strip()
        if limit.isdigit():
            return int(limit)
    except OSError:
        pass
    for line in open("/proc/meminfo"):
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) * 1024
    return 0


def extra_stages():
    """Platform-only stages, run after the common ones: name -> function(build). None on Linux."""
    return {}


def xmake_compiler(env, tool, saved):
    """Identity of the compiler xmake used for the engine and addons, read from the compiler itself."""
    return first_line([tool(saved.get("cxx", "g++")), "--version"], env)
