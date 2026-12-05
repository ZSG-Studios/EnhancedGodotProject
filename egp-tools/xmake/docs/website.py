"""Static Jekyll adapter with isolated plugin cwd and checked external minification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import time


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('source', 'output', 'cache', 'bundle'):
        parser.add_argument('--' + key, required=True)
    parser.add_argument('--minify')
    parser.add_argument('--development', action='store_true')
    args = parser.parse_args()
    source, output, cache = (Path(getattr(args, key)).resolve() for key in ('source', 'output', 'cache'))
    if not args.development and not args.minify:
        parser.error('production requires the documented minify/gominify executable')
    run = cache / 'runs' / str(time.time_ns())
    run.mkdir(parents=True)
    site = run / '_site'
    receipt_path = run / 'build-receipt.json'
    receipt = {'schema': 1, 'source': str(source), 'output': str(output), 'cwd': str(run),
               'development': args.development, 'lock_sha256': digest(source / 'Gemfile.lock'),
               'commands': [], 'state': 'WORKING', 'published': False}

    def save():
        receipt_path.write_text(json.dumps(receipt, indent=2) + '\n')

    def execute(command, cwd, env, label):
        log = run / (label + '.log')
        started = time.monotonic()
        with log.open('w') as stream:
            child = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
        receipt['commands'].append({'command': command, 'cwd': str(cwd), 'exit': child.returncode,
                                    'seconds': time.monotonic() - started, 'log': str(log)})
        save()
        print(log.read_text(), end='')
        if child.returncode:
            raise subprocess.CalledProcessError(child.returncode, command)

    try:
        config = run / 'isolated.yml'
        config.write_text('incremental: false\ndisable_disk_cache: true\ncache_dir: ' + json.dumps(str(cache / 'jekyll')) +
                          '\nsass:\n  cache_location: ' + json.dumps(str(cache / 'sass')) + '\n')
        configs = [source / '_config.yml']
        if args.development:
            configs.append(source / '_config.development.yml')
        configs.append(config)
        env = dict(os.environ, BUNDLE_GEMFILE=str(source / 'Gemfile'), BUNDLE_FROZEN='true',
                   BUNDLE_APP_CONFIG=str(cache / 'bundle-config'), BUNDLE_USER_HOME=str(cache / 'bundle-user'),
                   XDG_CACHE_HOME=str(cache), JEKYLL_ENV='production')
        # Upstream post_write plugin resolves cwd/_site and writes relative to cwd.
        # Keep its exact source/checks; a generated cwd prevents source writes.
        execute([args.bundle, 'exec', 'jekyll', 'build', '--source', str(source),
                 '--destination', str(site), '--config', ','.join(str(p) for p in configs)], run, env, 'jekyll')
        if not (site / 'index.html').is_file():
            raise ValueError('Jekyll exited zero without index.html')
        if any(p.is_symlink() for p in site.rglob('*')):
            raise ValueError('Generated website must have physical output files')
        # Copy all binary/license/hidden outputs, then minify accepted file types.
        # The upstream hook ignores shell failure; this checked call cannot do so.
        final_site = run / 'final-site'
        shutil.copytree(site, final_site)
        if not args.development:
            execute([args.minify, '--html-keep-document-tags', '--html-keep-end-tags',
                     '--html-keep-quotes', '-r', '-o', str(final_site), '.'], site, env, 'minify')
        # Publish only a successful complete static build. Preserve previous output.
        previous = run / 'previous-output'
        if output.exists():
            output.rename(previous)
            receipt['previous_output_preserved'] = str(previous)
        try:
            output.parent.mkdir(parents=True, exist_ok=True)
            final_site.rename(output)
        except OSError:
            if previous.exists() and not output.exists():
                previous.rename(output)
            raise
        files = [{'path': str(p.relative_to(output)).replace(os.sep, '/'), 'bytes': p.stat().st_size,
                  'mode': oct(stat.S_IMODE(p.stat().st_mode)), 'sha256': digest(p)}
                 for p in sorted(output.rglob('*')) if p.is_file()]
        manifest = run / 'output-manifest.json'
        manifest.write_text(json.dumps({'schema': 1, 'output': str(output), 'files': files,
                                        'count': len(files), 'bytes': sum(p['bytes'] for p in files)}, indent=2) + '\n')
        receipt.update(state='DONE', output_manifest=str(manifest), output_count=len(files),
                       output_bytes=sum(p['bytes'] for p in files))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        receipt.update(state='FAILED', error=str(error))
        save()
        print('Website build receipt: ' + str(receipt_path))
        print('Website build failed: ' + str(error), file=sys.stderr)
        return 1
    finally:
        save()
    print('Website build receipt: ' + str(receipt_path))
    return 0


if __name__ == '__main__':
    sys.exit(main())
