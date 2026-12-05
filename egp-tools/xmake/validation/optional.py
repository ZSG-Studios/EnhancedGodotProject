"""Consume qualified optional vendor payloads without rebuilding their SDKs."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stage_duckdb(root, sdk, output, arch, data_root=None):
    arch = 'x86_64' if arch == 'x64' else arch
    if arch != 'x86_64':
        raise ValueError('pinned DuckDB SDK requires Windows x64/x86_64')
    root, sdk, output = root.resolve(), sdk.resolve(), output.resolve()
    generated = data_root.resolve() if data_root else root / '.egp-data'
    if data_root and (not data_root.is_absolute() or generated.name != '.egp-data' or generated.parent == generated.parent.parent):
        raise ValueError('explicit generated root must be an absolute isolated .egp-data directory')
    for path in (sdk, output):
        if not path.is_relative_to(generated):
            raise ValueError('SDK and staged payload must stay under workspace .egp-data')
    receipt_path = sdk.parent / 'receipt.json'
    receipt = json.loads(receipt_path.read_text())
    if (receipt.get('state'), receipt.get('backend'), receipt.get('plat'), receipt.get('arch')) != ('DONE', 'pinned-sdk', 'windows', 'x86_64'):
        raise ValueError('completed pinned Windows x64 SDK receipt required')
    artifacts = {x['path']: x['sha256'] for x in receipt['artifacts']}
    copied = []
    # Verify every payload first, so a failed integrity check cannot partly replace a fixture.
    payloads = [('bin/duckdb.dll', 'duckdb.dll'), ('licenses/DuckDB.txt', 'licenses/DuckDB.txt')]
    for relative in ['duckdb.dll', 'licenses/DuckDB.txt', 'duckdb-runtime-receipt.json']:
        if not (output / relative).resolve().is_relative_to(output):
            raise ValueError('staged artifact escapes selected output directory')
    for source, _ in payloads:
        if not (sdk / source).resolve().is_relative_to(sdk):
            raise ValueError('qualified SDK artifact escapes its prefix')
        if source not in artifacts or digest(sdk / source) != artifacts[source]:
            raise ValueError(f'qualified SDK artifact hash mismatch: {source}')
    for source, destination in payloads:
        target = output / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or digest(target) != artifacts[source]:
            target.write_bytes((sdk / source).read_bytes())
        copied.append(dict(path=str(target), sha256=digest(target)))
    result = dict(producer_receipt=str(receipt_path), normalized_arch=arch, artifacts=copied,
                  acceptance='qualified SDK DLL/license byte staging only; Windows compilation/runtime are separate')
    (output / 'duckdb-runtime-receipt.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['stage-duckdb'])
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--arch', required=True)
    parser.add_argument('--data-root', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(stage_duckdb(args.root, args.sdk, args.output, args.arch, args.data_root), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f'optional validation: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
