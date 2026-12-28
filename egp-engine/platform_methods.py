import os
import platform
import subprocess
import sys

import methods

# NOTE: The multiprocessing module is not compatible with SCons due to conflict on cPickle


compatibility_platform_aliases = {
    "x11": "linuxbsd",
}

# CPU architecture options.
architectures = ["x86_32", "x86_64", "arm32", "arm64", "rv64", "ppc64", "loongarch64"]
architecture_aliases = {
    "x86": "x86_32",
    "x64": "x86_64",
    "amd64": "x86_64",
    "armv7": "arm32",
    "armv8": "arm64",
    "arm64v8": "arm64",
    "aarch64": "arm64",
    "rv": "rv64",
    "riscv": "rv64",
    "riscv64": "rv64",
    "ppc64le": "ppc64",
    "loong64": "loongarch64",
}


def detect_arch():
    host_machine = platform.machine().lower()
    if host_machine in architectures:
        return host_machine
    elif host_machine in architecture_aliases.keys():
        return architecture_aliases[host_machine]
    elif "86" in host_machine:
        # Catches x86, i386, i486, i586, i686, etc.
        return "x86_32"
    else:
        methods.print_warning(f'Unsupported CPU architecture: "{host_machine}". Falling back to x86_64.')
        return "x86_64"


def validate_arch(arch, platform_name, supported_arches):
    if arch not in supported_arches:
        methods.print_error(
            f'Unsupported CPU architecture "{arch}" for {platform_name}. Supported architectures are: {", ".join(supported_arches)}.'
        )
        sys.exit(255)


def get_build_version(short):
    import version

    name = "custom_build"
    if os.getenv("BUILD_NAME") is not None:
        name = os.getenv("BUILD_NAME")
    v = f"{version.major}.{version.minor}"
    if version.patch > 0:
        v += f".{version.patch}"
    status = version.status
    if not short:
        if os.getenv("GODOT_VERSION_STATUS") is not None:
            status = str(os.getenv("GODOT_VERSION_STATUS"))
        v += f".{status}.{name}"
    return v


def lipo(prefix, suffix):
    from pathlib import Path

    target_bin = ""
    lipo_command = ["lipo", "-create"]
    arch_found = 0

    for arch in architectures:
        bin_name = prefix + "." + arch + suffix
        if Path(bin_name).is_file():
            target_bin = bin_name
            lipo_command += [bin_name]
            arch_found += 1

    if arch_found > 1:
        target_bin = prefix + ".fat" + suffix
        lipo_command += ["-output", target_bin]
        subprocess.run(lipo_command)

    return target_bin


def check_accesskit_version(path, req_ver="0.23.1"):
    def int_or_zero(i):
        try:
            return int(i)
        except (TypeError, ValueError):
            return 0

    def ver_parse(a):
        return [int_or_zero(i) for i in a.split(".")]

    def file_hash(fname):
        import hashlib

        sha1 = hashlib.sha1()
        with open(fname, "rb") as f:
            while True:
                data = f.read(4096)
                if not data:
                    break
                sha1.update(data)
        return sha1.hexdigest()

    deps_folder = os.getenv("LOCALAPPDATA")
    if deps_folder:
        deps_folder = os.path.join(deps_folder, "Godot", "build_deps")
    else:
        # Cross-compiling, the deps install script puts things in `bin`.
        # Getting an absolute path to it is a bit hacky in Python.
        try:
            import inspect

            caller_frame = inspect.stack()[1]
            caller_script_dir = os.path.dirname(os.path.abspath(caller_frame[1]))
            deps_folder = os.path.abspath(os.path.join(caller_script_dir, "..", "..", "bin", "build_deps"))
        except Exception:  # Give up.
            deps_folder = ""

    if os.path.abspath(path) == os.path.join(deps_folder, "accesskit"):  # Check auto-downloaded dependency only.
        verfile = os.path.join(path, "version")
        if os.path.exists(verfile):
            with open(verfile) as f:
                dep_version = f.read()
        else:
            # Compatibility, use known hashes to detect version.
            hash = file_hash(os.path.join(path, "include", "accesskit.h"))
            if hash == "300e20f908da029fc1e3ffa37bc0d2e06adc4334":
                dep_version = "0.23.1"
            elif hash == "02f692f8282c37156092913a3da136825c14d029":
                dep_version = "0.22.3"
            else:
                dep_version = "0.21.3"

        if ver_parse(dep_version) != ver_parse(req_ver):
            methods.print_warning(
                f"Incompatible AccessKit version detected. Version required {req_ver}, version found {dep_version}.\n"
                f"You can install required version by running `python3 {os.path.join('misc', 'scripts', 'install_accesskit.py')}`.\n"
                "See the documentation for more information:\n\t"
                "https://docs.godotengine.org/en/latest/engine_details/development/compiling/compiling_for_linuxbsd.html"
                "\nAlternatively, disable this driver by compiling with `accesskit=no` explicitly."
            )
            return False

    return True

