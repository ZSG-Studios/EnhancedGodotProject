"""Run xmake-built socket-free native fixtures and retain every failure."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
sys.path.insert(0, str(Path(__file__).resolve().parent))
import job_storage


def no_core():
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--binary', nargs=2, action='append', required=True, metavar=('TARGET', 'PATH'))
    args = parser.parse_args()
    root = args.root.resolve()
    evidence = root / '.egp-data/tests/xmake-migration/worker-3/native'
    evidence.mkdir(parents=True, exist_ok=True)
    with job_storage.workflow(evidence) as storage_owner:
        records = []
        for name, raw in args.binary:
            binary = Path(raw).resolve()
            if not binary.is_relative_to((root / '.egp-data').resolve()):
                raise ValueError(f'fixture executable must be generated under .egp-data: {binary}')
            row = {'target': name, 'command': [str(binary)], 'cwd': str(evidence), 'expected': 'exit 0 and no crash'}
            try:
                row['sha256'] = hashlib.sha256(binary.read_bytes()).hexdigest()
                result = subprocess.run([str(binary)], cwd=evidence, text=True, capture_output=True,
                                        timeout=120, preexec_fn=no_core if os.name == 'posix' else None)
                row.update(exit=result.returncode, stdout=result.stdout, stderr=result.stderr)
                print(result.stdout, end='')
                print(result.stderr, end='', file=sys.stderr)
            except (OSError, subprocess.TimeoutExpired) as error:
                row.update(exit=None, error=str(error))
            row['passed'] = row['exit'] == 0
            records.append(row)
        receipt = {'checks': records, 'passed': sum(x['passed'] for x in records), 'total': len(records)}
        encoded = json.dumps(receipt, indent=2) + '\n'
        (evidence / ('receipt-' + uuid.uuid4().hex + '.json')).write_text(encoded)
        (evidence / 'receipt.json').write_text(encoded)
        print(f"[egp-native-tests] {receipt['passed']}/{receipt['total']} passed")
        code = 0 if receipt['passed'] == receipt['total'] else 1
        storage_owner.complete(code)
        return code


if __name__ == '__main__':
    sys.exit(main())
