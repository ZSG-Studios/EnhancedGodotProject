"""Narrow reviewed receipt bridge, never a source-path ignore list or build runner."""
import hashlib
import json
from pathlib import Path
import re
import shlex
"""Pure Lua/GCC dependency parsers from reviewed template-proof02; no execution."""
from pathlib import Path
import os
import re
Q = '"(?:\\\\.|[^"\\\\])*"'

def lua_string(token):
 assert token[0]==token[-1]=='"';s=token[1:-1];out=[];i=0
 escapes={'a':'\a','b':'\b','f':'\f','n':'\n','r':'\r','t':'\t','v':'\v','\\':'\\','"':'"',"'":"'"}
 while i<len(s):
  if s[i]!='\\':out.append(s[i]);i+=1;continue
  i+=1;assert i<len(s),'unterminated Lua escape';c=s[i];i+=1
  if c in escapes:out.append(escapes[c])
  elif c=='z':
   while i<len(s) and s[i].isspace():i+=1
  elif c=='x':out.append(chr(int(s[i:i+2],16)));i+=2
  elif c.isdigit():
   digits=c
   while i<len(s) and len(digits)<3 and s[i].isdigit():digits+=s[i];i+=1
   assert int(digits)<=255;out.append(chr(int(digits)))
  elif c=='\n':out.append('\n')
  elif c=='\r':
   if i<len(s) and s[i]=='\n':i+=1
   out.append('\n')
  else:raise ValueError('unsupported Lua escape '+repr(c))
 return ''.join(out)

def field(text,name):
 m=re.search(r'\b'+name+r'\s*=\s*('+Q+')',text,re.S);assert m,('missing field',name);return lua_string(m.group(1))

def strings_table(text,name):
 m=re.search(r'\b'+name+r'\s*=\s*\{(.*?)\}',text,re.S);assert m,name
 return [lua_string(t) for t in re.findall(Q,m.group(1),re.S)]

def make_tokens(text):
 out=[];word=[];i=0
 while i<len(text):
  c=text[i];i+=1
  if c=='#':break
  if c=='\\':
   assert i<len(text),'dangling Make escape';n=text[i]
   if n.isspace() or n in '\\:#':word.append(n);i+=1
   else:word.append('\\')
  elif c.isspace():
   if word:out.append(''.join(word));word=[]
  elif c=='$':
   assert i<len(text) and text[i]=='$','unexpanded Make variable';word.append('$');i+=1
  else:word.append(c)
 if word:out.append(''.join(word))
 return out

def make_rules(text):
 text=re.sub(r'\\\r?\n',' ',text);rules=[]
 for line in text.splitlines():
  if not line.strip():continue
  escaped=False;colon=None
  for i,c in enumerate(line):
   if escaped:escaped=False;continue
   if c=='\\':escaped=True;continue
   if c==':':colon=i;break
  assert colon is not None,'Make target separator absent'
  rules.append((make_tokens(line[:colon]),make_tokens(line[colon+1:])))
 assert rules;return rules

def canon(p,cwd):return Path(os.path.normpath(str(p if Path(p).is_absolute() else cwd/p)))


# Review trust anchors authorize these immutable complete witnesses, not arbitrary
# caller assertions of applicability. New witness pairs require explicit review.
REVIEWED_PAIRS = frozenset({(
    'd4b68145ff312ae78558352e0f7d26c0815f3da8fe1d059f447b9c0d74b8c87a',
    'a80789805d0f651177f87c1bfa0adb0ce304918e6cd07a25b951c4ad37d470b0',
)})


def require(ok, message):
    if not ok:
        raise ValueError('Template applicability: ' + message)


def verify_applicability(resolver, descriptor, left, right, editor, template):
    """Only replace whole-source equality; artifact/API/runtime gates stay outside."""
    proof = resolver.document(descriptor)
    require(proof.get('schema') == 1 and proof.get('kind') == 'egp-template-source-applicability', 'unsupported proof')
    pair = (proof['compiled']['sha256'], proof['selector']['sha256'])
    require(pair in REVIEWED_PAIRS, 'unreviewed witness pair')
    require(template.get('platform') == 'linux' and editor.get('platform') == 'linux'
            and template.get('tools') is False, 'unsupported platform/tools profile')
    mode = template.get('variant', '').removeprefix('template_')
    require(mode in ('debug', 'release') and proof.get('mode') == mode, 'mode differs')
    compiled = resolver.document(proof['compiled'])
    selector = resolver.document(proof['selector'])
    require(compiled.get('schema') == 2 and selector.get('state') == 'PASS_EXACT_TEMPLATE_SELECTOR_CONFIG_EQUIVALENCE', 'incomplete witnesses')
    native = resolver.document(compiled['native'])
    require(native['editor']['sha256'] == editor['sha256'], 'unrelated final editor')
    selected = [resolver.document(row) for row in compiled['profiles']]
    require(len(selected) == 2 and {x['mode'] for x in selected} == {'debug', 'release'}, 'incomplete mode closure')
    summary = next(x for x in selected if x['mode'] == mode)
    require(summary['artifact']['sha256'] == template['sha256'], 'unrelated template')
    resolver.artifact(template)
    resolver.artifact(editor)
    old = resolver.document(summary['old_source_manifest'])['sha256']
    final = resolver.document(compiled['final_source_manifest'])['sha256']
    require(old == right and final == left, 'source manifests differ from exact proof')
    require(summary['final_source_manifest'] == compiled['final_source_manifest'], 'different final source closure')
    changed = {k: {'old': old.get(k), 'new': final.get(k)} for k in old.keys() | final.keys() if old.get(k) != final.get(k)}
    require(changed == summary['exact_source_delta'], 'source delta differs')
    require(summary['terminal_step']['exit'] == 0, 'nonterminal producer')
    producer = resolver.document(summary['producer'])
    producer_modes = [x for x in producer['profiles'] if x['mode'] == mode]
    require(len(producer_modes) == 1 and producer_modes[0]['artifact'] == summary['artifact']
            and summary['terminal_step'] in producer_modes[0]['steps'], 'producer does not bind template')
    cwd = Path(summary['compile_cwd'])
    log = resolver.artifact(summary['native_log']).read_text().splitlines()
    commands = {}; links = []
    for number, line in enumerate(log, 1):
        if ' -o ' not in line:
            continue
        try:
            argv = shlex.split(line)
        except ValueError:
            continue
        if '-o' not in argv:
            continue
        obj = str(canon(argv[argv.index('-o') + 1], cwd))
        if '-c' in argv:
            require(obj not in commands, 'duplicate compiler output')
            commands[obj] = (number, argv, hashlib.sha256(line.encode()).hexdigest())
        elif obj == summary['artifact']['path']:
            links.append({'line': number, 'argv': argv})
    require(links == [summary['actual_link_command']], 'actual link closure differs')
    deptext = resolver.artifact(summary['link_dependency_cache']).read_text()
    linked = {str(canon(x, cwd)) for x in strings_table(deptext, 'files')}
    rows = resolver.document(summary['compiler_rows'])
    artifacts = resolver.document(summary['artifacts'])
    require(commands and len(commands) == len(rows) == len(linked)
            == summary['compile_commands'] == summary['object_rows'] == summary['link_objects']
            and set(commands) == linked, 'incomplete compiler/object/link closure')
    for path, row in artifacts.items():
        require(path == row['path'], 'artifact path alias differs')
        resolver.artifact(row)
    seen = set(); input_paths = set()
    for row in rows:
        obj = row['object']['path']; require(obj in commands and obj not in seen, 'missing/duplicate object')
        seen.add(obj); resolver.artifact(row['object'])
        require(row['recorded_cwd'] == str(cwd), 'compiler cwd differs')
        number, argv, digest = commands[obj]
        require((number, argv, digest) == (row['command_log_line'], row['compiler_argv'], row['command_sha256']), 'compiler command differs')
        require(not any(x.startswith(('-DTOOLS_ENABLED', '-DTESTS_ENABLED')) for x in argv), 'tools/tests compile detected')
        source = str(canon(argv[-1], cwd)); require(source == row['source'], 'compile source differs')
        text = resolver.artifact(row['raw_dependency_cache']).read_text()
        require(field(text, 'depfiles_format') == 'gcc', 'unsupported dependency format')
        rules = make_rules(field(text, 'depfiles'))
        targets = {str(canon(x, cwd)) for target, _ in rules for x in target}
        deps = {str(canon(x, cwd)) for _, paths in rules for x in paths}
        require(targets == {obj} and source in deps and deps == set(row['parsed_dependencies']), 'parsed compiler closure differs')
        require({str(canon(x, cwd)) for x in strings_table(text, 'files')} == {source}, 'source cache differs')
        require(deps <= artifacts.keys(), 'missing physical dependency evidence')
        input_paths.update(artifacts[x]['source_relative'] for x in deps if 'source_relative' in artifacts[x])
    all_source_paths = {row['source_relative'] for row in artifacts.values() if 'source_relative' in row}
    require(seen == linked and input_paths and input_paths <= all_source_paths
            and len(all_source_paths) == summary['source_dependency_paths'], 'empty/incomplete source dependency coverage')
    require(not (changed.keys() & input_paths), 'changed compiler input')
    for row in artifacts.values():
        rel = row.get('source_relative')
        if rel in old:
            require(row['sha256'] == old[rel], 'recorded source bytes do not match old manifest')
    jobs = resolver.document(summary['generator_description'])['jobs']
    state = resolver.document(summary['generator_state'])
    genrows = resolver.document(summary['generator_rows'])
    require(len(jobs) == len(genrows) == len(state) and {j['name'] for j in jobs} == set(state), 'incomplete active generator closure')
    generator_inputs = set()
    for job, row in zip(jobs, genrows):
        require(row['job'] == job and row['recorded'] == state[job['name']], 'generator row/state differs')
        require(row['input_artifacts'] and set(row['input_artifacts']) <= artifacts.keys(), 'missing generator input')
        for path in row['input_artifacts']:
            rel = artifacts[path].get('source_relative')
            if rel: generator_inputs.add(rel)
        for path, digest in row['recorded']['outputs'].items():
            require(path in artifacts and artifacts[path]['sha256'] == digest, 'generated output changed/missing')
    require(not (changed.keys() & generator_inputs), 'changed active generator input')
    config_files = [resolver.artifact(x) for x in summary['configuration_inputs']]
    require(config_files and len(config_files) == 6, 'missing config closure')
    config = config_files[0].read_text()
    for key, value in {'egp_engine_tests':'false','egp_engine_target':'"template_'+mode+'"','egp_mono':'true','egp_graphics':'"vulkan"','egp_precision':'"single"','mode':'"'+mode+'"'}.items():
        require(re.search(r'^\s*'+key+r'\s*=\s*'+re.escape(value)+r'\s*,?$', config, re.M), 'config profile differs: '+key)
    # Selector exception is bound to exact reviewed bytes, never an xmake/path rule.
    for key, mapping in [('old_selector', old), ('final_selector', final)]:
        resolver.artifact(selector[key]); require(selector[key]['sha256'] == mapping['xmake.lua'], 'selector source identity differs')
    selection = selector['profiles'][mode]
    require(selection['profile'] == 'template_'+mode and selection['tools'] is False and selection['tests'] is False
            and selection['config_unchanged'] is True and selection['evaluation_equal_after_root_relocation_only'] is True
            and not selection['added_sources'] and not selection['removed_sources'] and not selection['changed_options'], 'selector evaluation differs')
    steps = [s for s in selector['steps'] if s['mode'] == mode]
    require(len(steps) == 2 and {s['label'] for s in steps} == {'old','final'}, 'missing selector observations')
    for step in steps:
        require(step['exit'] == 0 and step['config']['sha256'] == summary['configuration_inputs'][0]['sha256'], 'selector config/exit differs')
        for key in ['config','log','output']: resolver.artifact(step[key])
    for support in selector['support_files'] + selector['platform_vendor_support_files']:
        # Use frozen witnesses where supplied; never depend on mutable live sources.
        for name in ['old','final']:
            resolver.artifact(support.get(name+'_frozen', support[name]))
    require(set(summary['selector_relevant_changes']) == {'xmake.lua'}, 'unreviewed selector delta')
    return {'kind':proof['kind'], 'mode':mode, 'compiler_objects':len(rows), 'source_dependencies':len(input_paths),
            'generator_jobs':len(jobs), 'changed_paths':len(changed), 'whole_authored_maps_equal':False}
