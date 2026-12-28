"""Strict managed build-tool admission; native xmake compilation stays independent."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess

CONTRACT = json.loads(Path(__file__).with_name("dotnet-contract.json").read_text())


def stable_version(value, minimum):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        return False
    version = tuple(map(int, value.split(".")))
    return version[0] == CONTRACT["required_major"] and version >= tuple(map(int, minimum.split(".")))


def admit_dotnet(host=None):
    requested = host or os.environ.get("EGP_DOTNET") or os.environ.get("DOTNET_HOST_PATH") or "dotnet"
    executable = shutil.which(requested)
    if executable is None:
        raise RuntimeError(f"Missing .NET host {requested!r}; SDK {CONTRACT['sdk_version']} is required")
    executable = str(Path(executable).resolve())
    env = dict(os.environ, DOTNET_ROLL_FORWARD=CONTRACT["runtime_roll_forward"], DOTNET_ROLL_FORWARD_TO_PRERELEASE="0")
    try:
        sdk = subprocess.run([executable, "--version"], check=True, capture_output=True, text=True, env=env).stdout.strip()
        if not stable_version(sdk, CONTRACT["sdk_version"]):
            raise RuntimeError(f"Selected .NET SDK {sdk!r}; require stable major 11 >= {CONTRACT['sdk_version']}; no fallback")
        runtimes = subprocess.run([executable, "--list-runtimes"], check=True, capture_output=True, text=True, env=env).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(f"Unable to qualify .NET host {executable}: {error}") from error
    required = (CONTRACT["runtime_framework"], CONTRACT["runtime_version"])
    if not any(len(parts := line.split()) >= 2 and parts[0] == required[0]
               and stable_version(parts[1], required[1]) for line in runtimes.splitlines()):
        raise RuntimeError(f"Missing stable major 11 runtime {required[0]} >= {required[1]}; no fallback")
    return executable, env
