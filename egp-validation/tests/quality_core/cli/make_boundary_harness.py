#!/usr/bin/env python3
"""Generate a source-bound CORE-MAIN-001 C++ harness; compile/run on dev-server."""
import argparse
import hashlib
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--expect', choices=('predecessor', 'repaired'), required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
raw = args.source.read_bytes()
source = raw.decode('utf-8')
start_anchor = '\t\t} else if (E->get() == "--recovery-mode") {'
assert source.count(start_anchor) == 1
start = source.index(start_anchor)
end = source.index('#endif', start)
branch = source[start:end]
# Preserve actual branch body. Opening/closing braces are harness scaffolding.
assert '--scene' not in branch
legacy_help = [line for line in source.splitlines() if 'print_help_option("--install-android-build-template"' in line]
release_help = [line for line in source.splitlines() if 'print_help_option("--export-release <preset> <path>"' in line]
forward = [line for line in source.splitlines() if 'editor_node->export_preset(_export_preset,' in line]
assert len(legacy_help) <= 1 and len(release_help) == 1 and len(forward) == 1
legacy_expected = args.expect == 'predecessor'
assert bool(legacy_help) == legacy_expected
assert ('install_android_build_template = true;' in branch) == legacy_expected
harness = r'''#include <cassert>
#include <iostream>
#include <string>
#include <vector>
static std::vector<std::string> options;
constexpr int CLI_OPTION_AVAILABILITY_EDITOR = 1;
void print_help_option(const char *name, const char *, int) { options.emplace_back(name); }
struct Element { std::string value; const std::string &get() const { return value; } };
struct EditorStub {
 bool forwarded = false;
 bool debug = false;
 bool pack = false;
 void export_preset(int, int, bool p_debug, bool p_pack, bool android, bool, const std::vector<int> &) {
  forwarded = android; debug = p_debug; pack = p_pack;
 }
};
static bool exercise(const std::string &argument, bool expected_install) {
 Element element{argument}; Element *E = &element;
 bool recovery_mode = false;
 bool install_android_build_template = false;
 if (false) {
''' + branch + r'''
 }
 assert(install_android_build_template == expected_install);
 assert(recovery_mode == (argument == "--recovery-mode"));
 EditorStub editor; EditorStub *editor_node = &editor;
 int _export_preset = 1, positional_arg = 2;
 bool export_debug = true, export_pack_only = false, export_patch = false;
 std::vector<int> patches;
''' + forward[0] + r'''
 assert(editor.forwarded == expected_install);
 assert(editor.debug && !editor.pack);
 return !install_android_build_template && !editor.forwarded;
}
int main(int argc, char **argv) {
''' + '\n'.join(legacy_help + release_help) + r'''
 bool legacy_found = false, release_found = false;
 for (const auto &option : options) {
  legacy_found |= option == "--install-android-build-template";
  release_found |= option == "--export-release <preset> <path>";
 }
 assert(legacy_found == ''' + ('true' if legacy_expected else 'false') + r''');
 assert(release_found);
 bool repaired_boundary = exercise("--install-android-build-template", ''' + ('true' if legacy_expected else 'false') + r''');
 exercise("--recovery-mode", false);
 exercise("--unrecognized-clean-control", false);
 std::cout << "CORE-MAIN-001 source-bound checks passed: help, parser state, export forwarding, recovery/control\n";
 bool require_repaired = argc == 2 && std::string(argv[1]) == "--require-repaired";
 if (require_repaired && (legacy_found || !repaired_boundary)) {
  std::cerr << "CORE-MAIN-001 repaired contract failed: unsupported help or parser/forwarding state remains\n";
  return 1;
 }
 if (require_repaired) std::cout << "CORE-MAIN-001 repaired contract passed\n";
 return 0;
}
'''
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(harness, encoding='utf-8')
args.output.with_suffix('.identity.json').write_text(json.dumps({'finding': 'CORE-MAIN-001', 'source': str(args.source), 'source_sha256': hashlib.sha256(raw).hexdigest(), 'expect': args.expect, 'limits': 'Source-bound extracted branch/help/forwarding with stubs; no native CLI or EditorNode qualification.', 'extracted_parser_lines': [source[:start].count('\n') + 1, source[:end].count('\n') + 1]}, indent=2) + '\n')
print(args.output)
