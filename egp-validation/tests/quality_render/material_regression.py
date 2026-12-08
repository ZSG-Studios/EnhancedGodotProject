#!/usr/bin/env python3
"""Compile the actual texture-hint enum and material range predicate; server only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source-root', type=Path, required=True)
    p.add_argument('--material-source', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    source = a.material_source or a.source_root / 'egp-engine/servers/rendering/renderer_rd/storage_rd/material_storage.cpp'
    header = a.source_root / 'egp-engine/servers/rendering/shader_language.h'
    text = source.read_text()
    predicate, = re.findall(r'p_texture_uniforms\[i\]\.hint >= ShaderLanguage::ShaderNode::Uniform::HINT_ROUGHNESS_R (?:\|\||&&) p_texture_uniforms\[i\]\.hint <= ShaderLanguage::ShaderNode::Uniform::HINT_ROUGHNESS_GRAY', text)
    predicate = predicate.replace('p_texture_uniforms[i].hint', 'hint').replace('ShaderLanguage::ShaderNode::Uniform::', '')
    enum, = re.findall(r'\benum Hint \{(.*?)\};', header.read_text(), re.S)
    code = '#include <iostream>\nenum Hint {' + enum + '};\nint main() { int bad=0; for(int hint=HINT_NONE;hint<HINT_MAX;++hint) { bool got=(' + predicate + '); bool expected=false; switch(hint) { case HINT_ROUGHNESS_R: case HINT_ROUGHNESS_G: case HINT_ROUGHNESS_B: case HINT_ROUGHNESS_A: case HINT_ROUGHNESS_GRAY: expected=true; } if(got!=expected) { ++bad; std::cout << "wrong_hint=" << hint << " detected=" << got << "\\n"; } } std::cout << "hints=" << HINT_MAX << " mismatches=" << bad << "\\n"; return bad?1:0; }\n'
    a.output.mkdir(parents=True, exist_ok=False)
    cpp = a.output / 'material.cpp'
    cpp.write_text(code)
    binary = a.output / 'material'
    compile_result = subprocess.run(['/usr/bin/g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', str(cpp), '-o', str(binary)], capture_output=True, text=True)
    (a.output / 'compile.stdout').write_text(compile_result.stdout)
    (a.output / 'compile.stderr').write_text(compile_result.stderr)
    if compile_result.returncode:
        raise SystemExit(compile_result.returncode)
    run = subprocess.run([str(binary)], capture_output=True, text=True)
    result = {'source': str(source), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'header_sha256': hashlib.sha256(header.read_bytes()).hexdigest(), 'compile_exit': compile_result.returncode, 'exit': run.returncode, 'stdout': run.stdout, 'stderr': run.stderr, 'scope': 'actual enum/predicate extracted boundary; engine importer/GPU integration remains open'}
    (a.output / 'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))
    raise SystemExit(run.returncode)


if __name__ == '__main__':
    main()
