#!/usr/bin/env python3
"""Unified architecture: link product-centric and portfolio-centric views, and check both
against evidence.

  python3 unified.py new ID --domain GROUP/ID --architecture GROUP/ID
  python3 unified.py list | info | pin
  python3 unified.py validate [ID ...|--all] [--strict]
  python3 unified.py build [ID ...|--all]

The product view (a Productscape domain) and the portfolio view (an ea-factory site) are
read, never written. Build them first; the atlas links into their published pages.

Run from a data project, whose thin launcher forwards here, or pass --project PATH.
"""
import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

TOOLKIT = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLKIT / '_wiring'))
from atlas_model import load_atlas  # noqa: E402

TEMPLATES = TOOLKIT / '_templates'
# The data project; set by configure() before any command runs.
PROJECT = ATLASES = DOCS = None
ATLAS_ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#111827" stroke-width="1.3" '
              'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5c2.6 2.6 3.9 5.8 '
              '3.9 9.5s-1.3 6.9-3.9 9.5M12 2.5C9.4 5.1 8.1 8.3 8.1 12s1.3 6.9 3.9 9.5"/></svg>')
PAGES = {'index.html': 'hub.html', 'product/index.html': 'frame.html', 'portfolio/index.html': 'frame.html',
         'links/index.html': 'links.html', 'evidence/index.html': 'evidence.html'}


def configure(project):
    global PROJECT, ATLASES, DOCS
    PROJECT = Path(project or os.environ.get('UNIFIED_PROJECT') or Path.cwd()).expanduser().resolve()
    ATLASES = PROJECT / '_config/atlases'
    DOCS = PROJECT / 'docs'


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def revision():
    """The toolkit's commit, or None when it is not a git checkout or has no commit yet."""
    top = subprocess.run(['git', '-C', str(TOOLKIT), 'rev-parse', '--show-toplevel'], capture_output=True, text=True)
    if top.returncode or Path(top.stdout.strip()).resolve() != TOOLKIT:
        return None
    head = subprocess.run(['git', '-C', str(TOOLKIT), 'rev-parse', '--verify', 'HEAD'], capture_output=True, text=True)
    return head.stdout.strip() if head.returncode == 0 else None


def init_project():
    PROJECT.mkdir(parents=True, exist_ok=True)
    if not (PROJECT / 'unified.json').exists():
        write_json(PROJECT / 'unified.json', {'toolkit': os.path.relpath(TOOLKIT, PROJECT), 'revision': revision()})
    for name in ('unified.py', 'AGENTS.md', '.gitignore'):
        if not (PROJECT / name).exists():
            shutil.copy2(TOOLKIT / 'project-template' / name, PROJECT / name)


def new_atlas(args):
    """Create an atlas with empty links and evidence. It never invents links."""
    if PROJECT == TOOLKIT:
        raise ValueError('Run new from a data project, or pass --project PATH; the toolkit holds no atlases.')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', args.atlas):
        raise ValueError('The atlas ID must be a lowercase slug.')
    destination = ATLASES / args.atlas
    if destination.exists():
        raise ValueError(f'Refusing to overwrite {destination}.')
    name = args.name or args.atlas.replace('-', ' ').title()
    init_project()
    write_json(destination / 'atlas.json', {
        'name': name, 'title': f'{name} organisation atlas',
        'description': args.description or f'{name}: product view and portfolio view, linked.', 'disclaimer': '',
        'views': {'product': {'project': args.product_project, 'domain': args.domain},
                  'portfolio': {'project': args.portfolio_project, 'architecture': args.architecture}}})
    write_json(destination / 'links.json', {'description': '', 'brickLinks': [], 'productLinks': [], 'dataLinks': [],
                                            'customerLinks': [], 'rules': {}})
    (destination / 'evidence').mkdir()
    print(f'Created {destination}\nAuthor links.json next; validate lists the product bricks that have no link yet.')


def pin():
    """Record the checked-out toolkit commit in the data project's unified.json."""
    path = PROJECT / 'unified.json'
    if not path.is_file():
        raise ValueError(f'No unified.json in {PROJECT}; run pin from a data project root.')
    current = revision()
    if not current:
        raise ValueError(f'The toolkit at {TOOLKIT} has no git commit to pin.')
    config = json.loads(path.read_text(encoding='utf-8'))
    previous, config['revision'] = config.get('revision'), current
    write_json(path, config)
    print(f'Already pinned to {current}' if previous == current else f'Pinned toolkit {previous or "(none)"} -> {current}')
    if subprocess.run(['git', '-C', str(TOOLKIT), 'status', '--porcelain'], capture_output=True, text=True).stdout.strip():
        print('Warning: the toolkit has uncommitted changes; the pin records only its last commit.', file=sys.stderr)


def atlas_ids(names, everything):
    available = sorted(p.name for p in ATLASES.iterdir() if (p / 'atlas.json').is_file()) if ATLASES.is_dir() else []
    if everything or not names:
        return available
    unknown = [n for n in names if n not in available]
    if unknown:
        sys.exit(f'Unknown atlas: {", ".join(unknown)} (available: {", ".join(available) or "none"})')
    return names


def fill(template, values):
    for key, value in values.items():
        template = template.replace('${' + key + '}', value)
    return template


def report(atlas, strict=False):
    errors = atlas.errors + ([f'(strict) {w}' for w in atlas.warnings] if strict else [])
    for problem in errors:
        print(f'ERROR {atlas.id}: {problem}', file=sys.stderr)
    for problem in ([] if strict else atlas.warnings):
        print(f'warning {atlas.id}: {problem}')
    print(f'{atlas.id}: {"ok" if not errors else "failed"} ({len(errors)} errors, {0 if strict else len(atlas.warnings)} warnings)')
    return not errors


def build(atlas):
    out = DOCS / atlas.id
    if out.exists():
        shutil.rmtree(out)
    (out / 'media').mkdir(parents=True)
    payload = atlas.payload()
    payload['media'] = {}
    for view, source in atlas.media.items():
        if source.is_file():
            shutil.copyfile(source, out / 'media' / f'{view}{source.suffix}')
            payload['media'][view] = f'media/{view}{source.suffix}'
    (out / 'atlas.js').write_text('/* Generated by unified.py; edit _config/atlases instead. */\n'
                                  'window.ORG_ATLAS = ' + json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + ';\n',
                                  encoding='utf-8')
    shared = {'style': (TEMPLATES / '_style.html').read_text(encoding='utf-8'),
              'script': (TEMPLATES / '_script.html').read_text(encoding='utf-8'),
              'atlas_name': html.escape(atlas.config.get('name', atlas.id))}
    for target, template in PAGES.items():
        page = out / target
        page.parent.mkdir(parents=True, exist_ok=True)
        root = '../' * target.count('/')
        text = fill((TEMPLATES / template).read_text(encoding='utf-8'), shared)
        page.write_text(fill(text, {'root': root, 'frame_view': target.split('/')[0]}), encoding='utf-8')
    return payload


def build_catalog(entries):
    cards = ''.join(
        f'<a class="app" href="{html.escape(e["id"])}/index.html"><div class="app-icon">${{atlas_icon}}</div>'
        f'<div class="name">{html.escape(e["title"])}</div><div class="description">{html.escape(e["description"])}</div></a>'
        for e in entries)
    template = (TEMPLATES / 'catalog.html').read_text(encoding='utf-8')
    text = fill(template, {'style': (TEMPLATES / '_style.html').read_text(encoding='utf-8'), 'cards': cards})
    text = text.replace('${atlas_icon}', ATLAS_ICON)
    (DOCS / 'index.html').write_text(text, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--project', type=Path, help='Data project root (default: current directory).')
    for name in ('list', 'info', 'pin'):
        sub.add_parser(name, parents=[common])
    new = sub.add_parser('new', parents=[common], help='Create an atlas with empty links and evidence.')
    new.add_argument('atlas')
    new.add_argument('--domain', required=True, help='Productscape domain, <group>/<id>.')
    new.add_argument('--architecture', required=True, help='EA architecture, <group>/<id>.')
    new.add_argument('--product-project', default='../productscape-examples', help='Relative to the data project.')
    new.add_argument('--portfolio-project', default='../ea-examples', help='Relative to the data project.')
    new.add_argument('--name')
    new.add_argument('--description')
    for name in ('validate', 'build'):
        command = sub.add_parser(name, parents=[common])
        command.add_argument('atlases', nargs='*')
        command.add_argument('--all', action='store_true')
        if name == 'validate':
            command.add_argument('--strict', action='store_true', help='Treat warnings as errors.')
    args = parser.parse_args()
    configure(args.project)

    if args.command == 'new':
        return new_atlas(args)
    if args.command == 'pin':
        return pin()
    if args.command == 'info':
        print(json.dumps({'toolkit': str(TOOLKIT), 'project': str(PROJECT), 'revision': revision()}, indent=2))
        return

    if args.command == 'list':
        for atlas_id in atlas_ids([], True):
            config = json.loads((ATLASES / atlas_id / 'atlas.json').read_text(encoding='utf-8'))
            print(f'{atlas_id}\t{config.get("title", config.get("name", ""))}')
        return
    ok = True
    built = []
    for atlas_id in atlas_ids(args.atlases, args.all):
        atlas = load_atlas(ATLASES / atlas_id, DOCS)
        if args.command == 'validate':
            ok = report(atlas, args.strict) and ok
            continue
        if atlas.errors:
            ok = report(atlas) and ok
            continue
        payload = build(atlas)
        rec = payload['reconciliation']
        print(f'Built {atlas_id}: {len(payload["evidence"]["fragments"])} evidence fragments, '
              f'{sum(len(v) for v in payload["links"].values())} links, {len(rec["findings"])} findings')
        built.append({'id': atlas_id, 'title': atlas.config.get('title', atlas_id), 'description': atlas.config.get('description', '')})
    if args.command == 'build' and built:
        existing = [{'id': p.name, **{k: json.loads((ATLASES / p.name / 'atlas.json').read_text()).get(k, '')
                                       for k in ('title', 'description')}}
                    for p in sorted(DOCS.iterdir()) if (p / 'atlas.js').is_file() and (ATLASES / p.name / 'atlas.json').is_file()]
        build_catalog(existing)
        print(f'Site: {DOCS / "index.html"}')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f'Error: {error}')
