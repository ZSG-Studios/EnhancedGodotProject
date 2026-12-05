"""Verify the matching read-only tutorial archive/header receipt before compilation."""
import argparse
import hashlib
import json
from pathlib import Path


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


parser = argparse.ArgumentParser(description=__doc__)
for key in ('library', 'generated', 'platform', 'mode'):
    parser.add_argument('--' + key, required=True)
args = parser.parse_args()
library = Path(args.library).resolve()
generated = Path(args.generated).resolve()
receipt = json.loads((library.parent.parent / 'profile-receipt.json').read_text())
assert receipt['name'] == 'tutorial' and receipt['single_precision'] and receipt['threads']
assert receipt['cpp_standard'] == 17
assert Path(receipt['archive']).resolve() == library and sha(library) == receipt['archive_sha256'], 'Tutorial archive hash/identity mismatch'
assert Path(receipt['generated']).resolve() == generated, 'Tutorial generated profile does not match archive'
assert receipt['identity']['plat'] == args.platform and receipt['identity']['mode'] == args.mode, 'Tutorial ABI/mode mismatch'
generation = Path(receipt['generation_receipt'])
assert sha(generation) == receipt['generation_receipt_sha256'], 'Tutorial generation receipt changed'
for path, expected in json.loads(generation.read_text())['outputs'].items():
    assert sha(path) == expected, 'Tutorial generated input changed: ' + path
print('Qualified tutorial archive and generated inputs verified (compile/link only).')
