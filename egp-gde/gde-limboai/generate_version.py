"""Run LimboAI's version generator with its output in the CMake build tree."""

import os
from pathlib import Path
import runpy
import subprocess
import sys


def main():
    source = Path(sys.argv[1]).resolve()
    output = Path(sys.argv[2]).resolve()
    git = sys.argv[3]
    generator = runpy.run_path(str(source / "limboai_version.py"))["generate_module_version_header"]

    def revision(short=False):
        ref = ["--short", "HEAD"] if short else ["HEAD"]
        result = subprocess.run(
            [git, "-c", f"safe.directory={source.as_posix()}", "-C", source, "rev-parse", *ref],
            capture_output=True, text=True, check=False,
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"

    generator.__globals__["_git_hash"] = revision
    (output / "util").mkdir(parents=True, exist_ok=True)
    os.chdir(output)
    generator()


if __name__ == "__main__":
    main()
