#!/usr/bin/env python3
"""Unified architecture: link product-centric and portfolio-centric views, and check them
against evidence.

  python3 unified.py new ID --product [VIEW=]PROJECT:GROUP/ID ... --portfolio [VIEW=]PROJECT:GROUP/ID ...
  python3 unified.py list | info | pin
  python3 unified.py validate [ID ...|--all] [--strict]
  python3 unified.py build [ID ...|--all]

Product views (Productscape domains) and portfolio views (ea-factory sites) are read, never
written. Build them first; the generated pages link into their published sites.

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
from unified_model import load_architecture  # noqa: E402

TEMPLATES = TOOLKIT / '_templates'
# The data project; set by configure() before any command runs.
PROJECT = ARCHITECTURES = DOCS = None
ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#111827" stroke-width="1.3" '
              'stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5c2.6 2.6 3.9 5.8 '
              '3.9 9.5s-1.3 6.9-3.9 9.5M12 2.5C9.4 5.1 8.1 8.3 8.1 12s1.3 6.9 3.9 9.5"/></svg>')
PAGES = {'index.html': 'hub.html', 'links/index.html': 'links.html', 'evidence/index.html': 'evidence.html',
         'stress/index.html': 'stress.html'}


def configure(project):
    global PROJECT, ARCHITECTURES, DOCS
    PROJECT = Path(project or os.environ.get('UNIFIED_PROJECT') or Path.cwd()).expanduser().resolve()
    ARCHITECTURES = PROJECT / '_config/unified-architectures'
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


def parse_view(kind, text):
    """[VIEW=]PROJECT:GROUP/ID, where PROJECT is relative to the data project."""
    match = re.fullmatch(r'(?:([a-z0-9]+(?:-[a-z0-9]+)*)=)?(.+):([^:/]+/[^:/]+)', text)
    if not match:
        raise ValueError(f'--{kind} {text!r} must look like [view-id=]../project:group/id')
    view_id, project, path = match.groups()
    return {'id': view_id or f'{path.split("/")[1]}-{kind}', 'type': kind, 'project': project,
            'domain' if kind == 'product' else 'architecture': path}


def new_architecture(args):
    """Create a unified architecture with empty links and evidence. It never invents links."""
    if PROJECT == TOOLKIT:
        raise ValueError('Run new from a data project, or pass --project PATH; the toolkit holds no architectures.')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', args.id):
        raise ValueError('The ID must be a lowercase slug.')
    views = [parse_view('product', v) for v in args.product] + [parse_view('portfolio', v) for v in args.portfolio]
    if len(views) < 2:
        raise ValueError('A unified architecture needs at least two views; pass --product and --portfolio as often as needed.')
    if len({v['id'] for v in views}) < len(views):
        raise ValueError('View IDs must be unique; name them with view-id=../project:group/id.')
    destination = ARCHITECTURES / args.id
    if destination.exists():
        raise ValueError(f'Refusing to overwrite {destination}.')
    name = args.name or args.id.replace('-', ' ').title()
    init_project()
    write_json(destination / 'architecture.json', {
        'name': name, 'title': f'{name} unified architecture',
        'description': args.description or f'{name}: {len(views)} views, linked.', 'disclaimer': '', 'views': views})
    write_json(destination / 'links.json', {'description': '', 'brickLinks': [], 'productLinks': [], 'dataLinks': [],
                                            'customerLinks': [], 'teamLinks': [], 'stressorLinks': [], 'outcomeLinks': [], 'viewLinks': [], 'rules': {}})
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


def architecture_ids(names, everything):
    available = sorted(p.parent.name for p in ARCHITECTURES.glob('*/architecture.json'))
    if everything or not names:
        return available
    unknown = [n for n in names if n not in available]
    if unknown:
        sys.exit(f'Unknown unified architecture: {", ".join(unknown)} (available: {", ".join(available) or "none"})')
    return names


def fill(template, values):
    for key, value in values.items():
        template = template.replace('${' + key + '}', value)
    return template


def report(architecture, strict=False):
    errors = architecture.errors + ([f'(strict) {w}' for w in architecture.warnings] if strict else [])
    for problem in errors:
        print(f'ERROR {architecture.id}: {problem}', file=sys.stderr)
    for problem in ([] if strict else architecture.warnings):
        print(f'warning {architecture.id}: {problem}')
    print(f'{architecture.id}: {"ok" if not errors else "failed"} ({len(errors)} errors, {0 if strict else len(architecture.warnings)} warnings)')
    return not errors


def build(architecture):
    out = DOCS / architecture.id
    if out.exists():
        shutil.rmtree(out)
    (out / 'media').mkdir(parents=True)
    payload = architecture.payload()
    for view in payload['views']:
        source = architecture.media[view['id']]
        if source.is_file():
            view['media'] = f'media/{view["id"]}{source.suffix}'
            shutil.copyfile(source, out / view['media'])
    (out / 'architecture.js').write_text('/* Generated by unified.py; edit _config/unified-architectures instead. */\n'
                                  'window.UNIFIED_ARCHITECTURE = ' + json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + ';\n',
                                  encoding='utf-8')
    shared = {'style': (TEMPLATES / '_style.html').read_text(encoding='utf-8'),
              'script': (TEMPLATES / '_script.html').read_text(encoding='utf-8'),
              'name': html.escape(architecture.config.get('name', architecture.id))}
    pages = {**PAGES, **{f'views/{view["id"]}/index.html': 'frame.html' for view in payload['views']}}
    for target, template in pages.items():
        page = out / target
        page.parent.mkdir(parents=True, exist_ok=True)
        root = '../' * target.count('/')
        text = fill((TEMPLATES / template).read_text(encoding='utf-8'), shared)
        page.write_text(fill(text, {'root': root, 'frame_view': target.split('/')[1] if template == 'frame.html' else ''}), encoding='utf-8')
    return payload


def build_catalog(entries):
    cards = ''.join(
        f'<a class="app" href="{html.escape(e["id"])}/index.html"><div class="app-icon">${{icon}}</div>'
        f'<div class="name">{html.escape(e["title"])}</div><div class="description">{html.escape(e["description"])}</div></a>'
        for e in entries)
    template = (TEMPLATES / 'catalog.html').read_text(encoding='utf-8')
    text = fill(template, {'style': (TEMPLATES / '_style.html').read_text(encoding='utf-8'), 'cards': cards})
    text = text.replace('${icon}', ICON)
    (DOCS / 'index.html').write_text(text, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--project', type=Path, help='Data project root (default: current directory).')
    for name in ('list', 'info', 'pin'):
        sub.add_parser(name, parents=[common])
    new = sub.add_parser('new', parents=[common], help='Create a unified architecture with empty links and evidence.')
    new.add_argument('id')
    for kind in ('product', 'portfolio'):
        new.add_argument(f'--{kind}', action='append', default=[], metavar='[VIEW=]PROJECT:GROUP/ID',
                         help=f'A {kind} view; repeat for several. PROJECT is relative to the data project.')
    new.add_argument('--name')
    new.add_argument('--description')
    for name in ('validate', 'build'):
        command = sub.add_parser(name, parents=[common])
        command.add_argument('ids', nargs='*')
        command.add_argument('--all', action='store_true')
        if name == 'validate':
            command.add_argument('--strict', action='store_true', help='Treat warnings as errors.')
    args = parser.parse_args()
    configure(args.project)

    if args.command == 'new':
        return new_architecture(args)
    if args.command == 'pin':
        return pin()
    if args.command == 'info':
        print(json.dumps({'toolkit': str(TOOLKIT), 'project': str(PROJECT), 'revision': revision()}, indent=2))
        return

    if args.command == 'list':
        for architecture_id in architecture_ids([], True):
            config = json.loads((ARCHITECTURES / architecture_id / 'architecture.json').read_text(encoding='utf-8'))
            print(f'{architecture_id}\t{config.get("title", config.get("name", ""))}')
        return
    ok = True
    built = []
    for architecture_id in architecture_ids(args.ids, args.all):
        architecture = load_architecture(ARCHITECTURES / architecture_id, DOCS)
        if args.command == 'validate':
            ok = report(architecture, args.strict) and ok
            continue
        if architecture.errors:
            ok = report(architecture) and ok
            continue
        payload = build(architecture)
        rec = payload['reconciliation']
        print(f'Built {architecture_id}: {len(payload["evidence"]["fragments"])} evidence fragments, '
              f'{sum(len(v) for v in payload["links"].values())} links, {len(rec["findings"])} findings')
        built.append({'id': architecture_id, 'title': architecture.config.get('title', architecture_id), 'description': architecture.config.get('description', '')})
    if args.command == 'build' and built:
        existing = [{'id': p.name, **{k: json.loads((ARCHITECTURES / p.name / 'architecture.json').read_text()).get(k, '')
                                       for k in ('title', 'description')}}
                    for p in sorted(DOCS.iterdir()) if (p / 'architecture.js').is_file() and (ARCHITECTURES / p.name / 'architecture.json').is_file()]
        build_catalog(existing)
        print(f'Site: {DOCS / "index.html"}')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(f'Error: {error}')
