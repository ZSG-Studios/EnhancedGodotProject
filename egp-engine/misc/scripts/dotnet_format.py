#!/usr/bin/env python3

import glob
import importlib.util
import os
from pathlib import Path
import subprocess
import sys


def main(arguments):
    if not arguments:
        print("Invalid usage of dotnet_format.py, it should be called with a path to one or multiple files.")
        return 1
    helper = Path(__file__).resolve().parents[2] / "xmake" / "dotnet.py"
    spec = importlib.util.spec_from_file_location("egp_dotnet_build_contract", helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        executable, environment = module.admit_dotnet()
        # Generated Mono inputs belong to the managed producer, never this helper.
        if not Path("modules/mono/SdkPackageVersions.props").is_file():
            raise RuntimeError("Missing generated SdkPackageVersions.props; run the matching managed preparation lane first")
        environment["GodotSkipGenerated"] = "true"
        projects = {
            path: [f for f in arguments if os.path.commonpath([f, path]) == path]
            for path in [os.path.dirname(f) for f in glob.glob("**/*.csproj", recursive=True)]
        }
        for path, files in projects.items():
            if files:
                subprocess.run([executable, "format", path, "--include", *files], check=True, env=environment)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
