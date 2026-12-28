"""Run the pinned LimboAI version helper without rewriting identical headers."""
import argparse
import sys
sys.dont_write_bytecode = True
from paths import data_root
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["root", "source", "output"]:
        p.add_argument("--" + name, required=True)
    p.add_argument("--data-root")
    args = p.parse_args()
    root = Path(args.root).resolve()
    data = data_root(root, args.data_root)
    output = Path(args.output).resolve()
    if not output.is_relative_to(data):
        raise ValueError("Generated version header must stay under .egp-data")
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        subprocess.run([sys.executable, str(root / "egp-gde/gde-limboai/generate_version.py"),
                        args.source, temporary, "git"], check=True)
        data = (Path(temporary) / "util/limboai_version.gen.h").read_bytes()
        target = output / "util/limboai_version.gen.h"
        target.parent.mkdir(exist_ok=True)
        if not target.is_file() or target.read_bytes() != data:
            target.write_bytes(data)


if __name__ == "__main__":
    main()
