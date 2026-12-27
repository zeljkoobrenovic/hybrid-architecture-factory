"""Load one unified architecture: two or more views, the links between them, and evidence.

It lives in _config/unified-architectures/<id>/:

  architecture.json  name, description and the views
  links.json         authored links between the views
  evidence/*.json    evidence fragments (Productscape fragment format plus `subjects`)

The views are read, never written. There can be several of each type:

- type "product": source JSON of one domain in a Productscape data project;
- type "portfolio": a built ea-factory site (docs/<group>/<id>/repository.js).

Every reference names its view, because IDs are only unique within one view:
  <view>:<element-id>                             an element of a portfolio view
  <view>:<product|brick|data|customer>/<id>       an item of a productscape
"""
import json
import os
from pathlib import Path
import re

CONFIDENCE = ('high', 'medium', 'low')
VIEW_TYPES = ('product', 'portfolio')
VIEW_TITLES = {'product': 'Productscape', 'portfolio': 'Portfolio view'}
PRODUCT_KINDS = {'product': 'products', 'brick': 'bricks', 'data': 'dataAssets', 'customer': 'customers', 'team': 'teams', 'stressor': 'stressors'}
DEFAULT_RULES = {
    'activeCommits90d': 25,        # commits in 90 days that count as active development
    'lowLicenceUtilisation': 0.7,  # active users / seats below this is flagged
    'highP1Incidents90d': 3,       # P1 incidents in 90 days that mark an unhealthy application
    'costRisingPercent': 10,       # three-month cost growth flagged on retiring applications
    'highRisk': 12,                # likelihood x impact (both 1-5) from which a risk should be stress-tested
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


# ---------------------------------------------------------------- productscape

def walk_bricks(groups, path=()):
    for group in groups or []:
        name = group.get('name') or group.get('id') or ''
        for brick in group.get('bricks', []) or []:
            yield brick, path + (name,)
        yield from walk_bricks(group.get('subGroups', []) or [], path + (name,))


def walk_assets(groups):
    for group in groups or []:
        for asset in (group.get('dataAssets') or group.get('assets') or []):
            yield asset, group.get('name', '')
        yield from walk_assets(group.get('subGroups', []) or [])


def walk_kpis(customer):
    """Every (kpi, pyramid, parent id) of a customer's KPI pyramids; the branches hang under the top."""
    def walk(node, pyramid, parent):
        if node.get('id'):
            yield node, pyramid, parent
        for child in node.get('children', []) or []:
            yield from walk(child, pyramid, node.get('id'))
    for key, pyramid in (('customerOutcomes', 'customer'), ('businessOutcomes', 'business')):
        tree = (customer.get('kpiPyramids') or {}).get(key) or {}
        if tree.get('top'):
            yield from walk({**tree['top'], 'children': (tree['top'].get('children') or []) + (tree.get('branches') or [])}, pyramid, None)


def period_end(value):
    """Last month of a YYYY, YYYY-Qn or YYYY-MM period; '' for none."""
    year, _, part = str(value or '').partition('-')
    return f'{year}-{int(part[1:]) * 3:02d}' if part.startswith('Q') else f'{year}-{part or "12"}' if year else ''


def walk_channels(channels):
    for channel in channels or []:
        yield channel
        yield from walk_channels(channel.get('channels', []) or [])


def load_product_view(project_dir, domain, view_id):
    domain_dir = project_dir / '_config/product-domains' / domain
    if not domain_dir.is_dir():
        raise FileNotFoundError(f'Productscape domain not found: {domain_dir}')

    def load(relative, default):
        path = domain_dir / relative
        return read_json(path) if path.is_file() else default

    def ref(kind, item_id):
        return f'{view_id}:{kind}/{item_id}'

    start = load('start/config.json', {})
    products = (load('product-deployments/products.json', {}).get('portfolio') or {}).get('products', []) or []
    product_bricks = {}
    for channel in walk_channels(load('product-deployments/deployment.json', {}).get('channels', [])):
        for deployed in channel.get('deployedBricks', []) or []:
            for use in deployed.get('usedInProducts', []) or []:
                product_bricks.setdefault(use.get('productId'), set()).add(deployed.get('brickId'))
    bricks = load('product-bricks/product-bricks.json', {})
    customers = load('customers/customers.json', [])
    assets = load('data/data-assets.json', {})
    teams = load('teams/teams.json', {}).get('teams', []) or []

    stressors = load('residuality/residuality.json', {}).get('stressors', []) or []

    def hit(stressor, kind):
        return [ref(kind, i['targetId']) for i in stressor.get('impacts', []) or [] if i.get('targetType') == kind and i.get('targetId')]

    def ownership(item):
        return {'team': item.get('ownerId') and ref('team', item['ownerId']),
                'availableFrom': item.get('availableFrom', ''), 'availableUntil': item.get('availableUntil', '')}

    return {
        'name': start.get('name') or domain_dir.name,
        'description': start.get('description', ''),
        'products': [{'ref': ref('product', p['id']), 'view': view_id, 'id': p['id'], 'name': p.get('name', p['id']), 'group': p.get('type', ''),
                      'description': p.get('description', ''), 'page': f'product-deployments/landing_pages/{p["id"]}.html',
                      'bricks': [ref('brick', b) for b in sorted(product_bricks.get(p['id'], ()))], **ownership(p)}
                     for p in products if p.get('id')],
        'bricks': [{'ref': ref('brick', b['id']), 'view': view_id, 'id': b['id'], 'name': b.get('name', b['id']), 'group': ' / '.join(path), 'status': b.get('status', ''),
                    'description': b.get('description', ''), 'page': f'product-bricks/landing_pages/{b["id"]}.html', **ownership(b)}
                   for b, path in walk_bricks((bricks or {}).get('rootGroups', [])) if b.get('id')],
        'teams': [{'ref': ref('team', t['id']), 'view': view_id, 'id': t['id'], 'name': t.get('name', t['id']), 'group': '',
                   'description': t.get('description', ''), 'page': 'product-deployments/index.html'} for t in teams if t.get('id')],
        'stressors': [{'ref': ref('stressor', s['id']), 'view': view_id, 'id': s['id'], 'name': s.get('name', s['id']), 'group': s.get('group', ''),
                       'status': s.get('status', ''), 'detection': s.get('detection', ''), 'response': s.get('businessReaction', ''),
                       'residue': s.get('residue', ''), 'hitBricks': hit(s, 'brick'), 'hitProducts': hit(s, 'product'),
                       'page': 'residuality/index.html'} for s in stressors if s.get('id')],
        'customers': [{'ref': ref('customer', c['id']), 'view': view_id, 'id': c['id'], 'name': c.get('name', c['id']), 'group': g.get('group', ''),
                       'products': [ref('product', p['id']) for p in products if p.get('id')
                                    and c['id'] in [x.get('id') for x in p.get('primaryCustomers', []) or []]],
                       'page': f'customers/landing_pages/{c["id"]}.html'}
                      for g in customers or [] for c in g.get('customers', []) or [] if c.get('id')],
        # KPI ids are unique within one customer only, so a KPI ref names its customer.
        'kpis': [{'ref': ref('kpi', f'{c["id"]}/{k["id"]}'), 'view': view_id, 'id': k['id'], 'name': k.get('name', k['id']), 'group': c.get('name', c['id']),
                  'customer': ref('customer', c['id']), 'pyramid': pyramid, 'parent': parent and ref('kpi', f'{c["id"]}/{parent}'),
                  'page': f'customers/landing_pages/{c["id"]}.html'}
                 for g in customers or [] for c in g.get('customers', []) or [] if c.get('id') for k, pyramid, parent in walk_kpis(c)],
        'dataAssets': [{'ref': ref('data', a['id']), 'view': view_id, 'id': a['id'], 'name': a.get('name', a['id']), 'group': group,
                        'page': f'product-bricks/data_pages/{a["id"]}.html'}
                       for a, group in walk_assets((assets or {}).get('rootGroups', [])) if a.get('id')],
    }


# ---------------------------------------------------------------- portfolio view (ea-factory)

PORTFOLIO_TYPES = ('capability', 'application', 'organization-unit', 'data-entity', 'stakeholder', 'technology', 'plateau',
                   'objective', 'work-package', 'risk')


# Properties that point at other elements of the same architecture.
REFERENCE_PROPS = ('ownerId', 'capabilityIds', 'technologyIds', 'retiredIn', 'introducedIn', 'objectiveIds', 'changesIds',
                   'elementIds', 'mitigatedByIds')


def load_portfolio_view(site_dir, view_id):
    path = site_dir / 'repository.js'
    if not path.is_file():
        raise FileNotFoundError(f'EA site not built: {path} is missing (run eascapes.py build in the EA project)')
    text = path.read_text(encoding='utf-8')
    payload = json.loads(text.split('window.EA_REPOSITORY = ', 1)[1].rstrip().rstrip(';'))
    types = {t['id']: t for t in payload['metamodel']['elementTypes']}
    def ref(value):
        return [ref(v) for v in value] if isinstance(value, list) else f'{view_id}:{value}' if value else value

    elements = {}
    for e in payload['elements']:
        if e['type'] not in PORTFOLIO_TYPES:
            continue
        props = {k: ref(v) if k in REFERENCE_PROPS else v for k, v in e['props'].items() if k in (
            'time', 'lifecycle', 'kind', 'vendor', 'criticality', 'businessFit', 'technicalFit', 'ownerId', 'capabilityIds',
            'technologyIds', 'retiredIn', 'introducedIn', 'costBand', 'hosting', 'standardStatus', 'importance',
            'maturity', 'targetMaturity', 'investment', 'category', 'date', 'kind',
            'measure', 'baseline', 'target', 'dueDate', 'start', 'end', 'status', 'objectiveIds', 'changesIds',
            'likelihood', 'impact', 'mitigation', 'elementIds', 'mitigatedByIds')}
        elements[ref(e['id'])] = {'ref': ref(e['id']), 'view': view_id, 'id': e['id'], 'type': e['type'], 'name': e['name'], 'group': e.get('group', ''),
                             'parent': ref(e.get('parent')), 'props': props, 'page': f'elements/{e["id"]}.html'}
    architecture = payload['architecture']
    return {'name': architecture.get('name', ''), 'description': architecture.get('description', ''),
            'disclaimer': architecture.get('disclaimer', ''), 'organization': architecture.get('organization', {}),
            'typeNames': {t: types[t]['name'] for t in PORTFOLIO_TYPES if t in types},
            'elements': elements}


# ---------------------------------------------------------------- the unified architecture

# links.json: list name -> (the productscape item it starts from, its kind, the reference fields into portfolio views)
LINK_SHAPES = {
    'brickLinks': ('brick', 'brick', {'capabilities': 'capability', 'applications': 'application'}),
    'productLinks': ('product', 'product', {'applications': 'application'}),
    'dataLinks': ('dataAsset', 'data', {'dataEntities': 'data-entity'}),
    'customerLinks': ('customer', 'customer', {'stakeholders': 'stakeholder'}),
    'teamLinks': ('team', 'team', {'units': 'organization-unit'}),
    'stressorLinks': ('stressor', 'stressor', {'risks': 'risk'}),
    'outcomeLinks': ('kpi', 'kpi', {'objectives': 'objective'}),
}


# links.json viewLinks: type -> [(allowed kinds of `from`, allowed kinds of `to`)]. Both ends are in different
# views of the same type; same-as and migrates-to also need the same kind on both ends.
ITEM_KINDS = (*PRODUCT_KINDS, 'capability', 'application', 'technology', 'data-entity', 'organization-unit', 'stakeholder')
VIEW_LINK_TYPES = {
    'same-as': [(ITEM_KINDS, ITEM_KINDS)],
    'uses': [(('product', 'brick'), ('product', 'brick', 'data')), (('application',), ('application', 'technology'))],
    'migrates-to': [(('application', 'technology'), ('application', 'technology'))],
}


class UnifiedArchitecture:
    def __init__(self, directory, docs_root):
        self.dir = Path(directory)
        self.id = self.dir.name
        self.docs = Path(docs_root) / self.id
        self.errors = []
        self.warnings = []
        self.config = {}
        self.views = []      # in the order of architecture.json
        self.items = {key: [] for key in PRODUCT_KINDS.values()}  # productscape items of all productscapes
        self.kpis = {}       # ref -> KPI of a customer in a productscape
        self.product_refs = {}   # ref -> kind
        self.elements = {}   # ref -> element, of all portfolio views
        self.links = {}
        self.same = {}       # ref -> sorted refs of the same real thing, itself included (only for same-as items)
        self.rules = dict(DEFAULT_RULES)
        self.evidence = {'sources': [], 'fragments': []}
        self.media = {}

    def error(self, where, message):
        self.errors.append(f'{where}: {message}')

    def warn(self, where, message):
        self.warnings.append(f'{where}: {message}')

    def load(self):
        try:
            self.config = read_json(self.dir / 'architecture.json')
        except (OSError, json.JSONDecodeError) as problem:
            self.error('architecture.json', str(problem))
            return self
        self.load_views()
        if self.errors:
            return self
        self.load_links()
        self.load_evidence()
        return self

    # ---------- views ----------

    def load_views(self):
        views = self.config.get('views')
        if not isinstance(views, list) or len(views) < 2 or not all(isinstance(v, dict) for v in views):
            self.error('architecture.json', 'views must be a list of at least two views, each with id, type and project')
            return
        project_root = self.dir.parents[2]
        ids, sources = set(), set()
        for index, view in enumerate(views):
            where = f'architecture.json views[{index}]'
            view_id, kind = view.get('id'), view.get('type')
            if not isinstance(view_id, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', view_id):
                self.error(where, f'id {view_id!r} must be a lowercase slug')
                continue
            if view_id in ids:
                self.error(where, f'duplicate view id {view_id!r}')
                continue
            ids.add(view_id)
            if kind not in VIEW_TYPES:
                self.error(where, f'type must be one of {VIEW_TYPES}')
                continue
            path = view.get('domain' if kind == 'product' else 'architecture')
            if not view.get('project') or not path:
                self.error(where, f'a {kind} view needs project and {"domain" if kind == "product" else "architecture"}')
                continue
            project = (project_root / view['project']).resolve()
            if (project, path) in sources:
                self.error(where, f'{path} is already used by another view')
                continue
            sources.add((project, path))
            site = project / 'docs' / path
            try:
                loaded = load_product_view(project, path, view_id) if kind == 'product' else load_portfolio_view(site, view_id)
            except (FileNotFoundError, ValueError, KeyError, IndexError) as problem:
                self.error(where, str(problem))
                continue
            if kind == 'product':
                for item_kind, key in PRODUCT_KINDS.items():
                    self.items[key] += loaded[key]
                    self.product_refs.update((item['ref'], item_kind) for item in loaded[key])
                self.kpis.update((kpi['ref'], kpi) for kpi in loaded['kpis'])
                self.product_refs.update((kpi['ref'], 'kpi') for kpi in loaded['kpis'])
                self.media[view_id] = site / 'start/media/domain-overview.jpg'
                if not site.is_dir():
                    self.warn(where, f'Productscape site not built at {site}; links into it will not resolve')
            else:
                self.elements.update(loaded['elements'])
                self.media[view_id] = site / 'media/overview.jpg'
            only = sum(v.get('type') == kind for v in views) == 1
            self.views.append({'id': view_id, 'type': kind, 'name': loaded['name'], 'description': loaded['description'],
                               'title': view.get('title') or (VIEW_TITLES[kind] if only else loaded['name']),
                               'scope': view.get('scope', ''), 'partialLinks': view.get('partialLinks') is True,
                               'site': os.path.relpath(site, self.docs).replace(os.sep, '/') + '/',
                               'typeNames': loaded.get('typeNames', {})})

    def kind(self, ref):
        return self.product_refs.get(ref) or (self.elements.get(ref) or {}).get('type') if isinstance(ref, str) else None

    # ---------- reference checks ----------

    def check_ref(self, ref, kind, where):
        """kind is a product kind, a portfolio element type, or None for anything."""
        actual = self.kind(ref)
        if actual is None:
            view = ref.split(':', 1)[0] if isinstance(ref, str) and ':' in ref else None
            known = [v['id'] for v in self.views]
            if view not in known:
                self.error(where, f'{ref!r} must start with a view id ({", ".join(known)}) and a colon')
            else:
                self.error(where, f'unknown reference {ref!r}')
        elif kind and actual != kind:
            self.error(where, f'{ref!r} is a {actual}; expected {kind}')

    # ---------- links ----------

    def load_links(self):
        try:
            links = read_json(self.dir / 'links.json')
        except (OSError, json.JSONDecodeError) as problem:
            self.error('links.json', str(problem))
            return
        for name, (source, source_kind, targets) in LINK_SHAPES.items():
            self.links[name] = links.get(name, []) or []
            seen = set()
            for i, item in enumerate(self.links[name]):
                where = f'links.json {name}[{i}]'
                self.check_ref(item.get(source), source_kind, f'{where}.{source}')
                # A brick may have several links, each with its own confidence; the others are one link per item.
                if name != 'brickLinks' and item.get(source) in seen:
                    self.error(where, f'{item.get(source)!r} already has a link; add the references there')
                seen.add(item.get(source))
                allowed = {source, 'confidence', 'note', *targets, *(('owner',) if name == 'productLinks' else ())}
                for field in sorted(set(item) - allowed):
                    self.error(where, f'unknown field {field!r}')
                for field, kind in targets.items():
                    values = item.get(field, []) or []
                    if not isinstance(values, list):
                        self.error(where, f'{field} must be a list of references')
                        continue
                    for j, value in enumerate(values):
                        self.check_ref(value, kind, f'{where}.{field}[{j}]')
                if item.get('confidence', 'high') not in CONFIDENCE:
                    self.error(where, f'confidence must be one of {CONFIDENCE}')
                if name == 'productLinks' and item.get('owner'):
                    self.check_ref(item['owner'], 'organization-unit', f'{where}.owner')
        if not self.errors:
            self.derive_capabilities()
        self.load_view_links(links.get('viewLinks', []) or [])
        if not self.errors:
            self.derive_owners()
            self.derive_product_applications()
            self.derive_outcome_work()
        self.rules.update(links.get('rules') or {})
        # One warning per productscape, so an architecture with many views stays readable.
        linked = {item.get('brick') for item in self.links['brickLinks']}
        linked |= {ref for brick in linked for ref in self.same.get(brick, ())}
        if any(v['type'] == 'portfolio' for v in self.views):
            for view in self.views:
                bricks = [b for b in self.items['bricks'] if b['view'] == view['id']]
                missing = [b['id'] for b in bricks if b['ref'] not in linked]
                if missing and not view['partialLinks']:
                    self.warn('links.json', f'{view["id"]}: {len(missing)} of {len(bricks)} bricks have no link to a portfolio view: '
                                            + ', '.join(missing))

    def supported(self, application):
        """The capabilities an application supports according to its own portfolio view."""
        return self.elements[application]['props'].get('capabilityIds') or []

    def supports(self, application, capability):
        """Whether an application supports a capability, or a part of it."""
        for ref in self.supported(application):
            while ref:
                if ref == capability:
                    return True
                ref = (self.elements.get(ref) or {}).get('parent')
        return False

    def derive_capabilities(self):
        """A brick delivers what its applications support. Capabilities named in the link replace the derived ones of
        their portfolio view: to narrow them, or to claim one that the portfolio view does not know about."""
        view = lambda ref: ref.split(':')[0]
        resolved = []
        for i, link in enumerate(self.links['brickLinks']):
            applications, named = link.get('applications') or [], link.get('capabilities') or []
            derived = list(dict.fromkeys(c for a in applications for c in self.supported(a)))
            for name in sorted({view(c) for c in named}):
                if {c for c in named if view(c) == name} == {c for c in derived if view(c) == name}:
                    self.warn(f'links.json brickLinks[{i}]', f'the {name} capabilities of {link["brick"]} already follow from '
                                                             'its applications; remove them')
            claimed = [c for c in named if any(view(a) == view(c) for a in applications)
                       and not any(self.supports(a, c) for a in applications)]
            resolved.append({**link, 'capabilities': [*named, *(c for c in derived if view(c) not in {view(n) for n in named})],
                             **({'claimed': claimed} if claimed else {})})
        self.links['brickLinks'] = resolved

    def derive_owners(self):
        """The organization units that own a product or brick: those of its team, or for a product without one, of its link."""
        units = {link['team']: link.get('units') or [] for link in self.links['teamLinks']}
        named = {link['product']: link['owner'] for link in self.links['productLinks'] if link.get('owner')}
        for item in self.items['products'] + self.items['bricks']:
            item['owners'] = units.get(item['team']) or ([named[item['ref']]] if item['ref'] in named else [])
            if units.get(item['team']) and item['ref'] in named:
                self.warn('links.json productLinks', f'the owner of {item["ref"]} already follows from its team; remove it')

    def derive_product_applications(self):
        """A product runs on the applications behind its bricks, plus those its link names because no brick covers them.
        Applications that few products share come first: they say most about the product."""
        same = lambda ref: self.same.get(ref, [ref])
        behind = {}  # brick -> applications
        for link in self.links['brickLinks']:
            behind.setdefault(link['brick'], []).extend(link.get('applications') or [])
        direct = {link['product']: link.get('applications') or [] for link in self.links['productLinks']}
        users = {}   # application -> the products that run on it; an item modelled in several views counts once
        for product in self.items['products']:
            ref = product['ref']
            through = {a for brick in product['bricks'] for b in same(brick) for a in behind.get(b, ())}
            known = [a for a in direct.get(ref, ()) if any(s in through for s in same(a))]
            if known:
                self.warn('links.json productLinks', f'{ref} already runs on {", ".join(known)} through its bricks; remove them')
            product['applications'] = [{'ref': a, 'direct': a not in through} for a in sorted(through | set(direct.get(ref, ())))]
            for application in product['applications']:
                for a in same(application['ref']):
                    users.setdefault(a, set()).add(same(ref)[0])
        for product in self.items['products']:
            for application in product['applications']:
                application['products'] = len(users[application['ref']])
            product['applications'].sort(key=lambda a: (not a['direct'], a['products'], a['ref']))

    def derive_outcome_work(self):
        """What is done for a customer's KPI: the work packages behind its objectives, the applications they change, and
        which of those the customer's products run on."""
        same = lambda ref: self.same.get(ref, [ref])
        products = {p['ref']: p for p in self.items['products']}
        used = {c['ref']: {a for p in c['products'] for x in products[p]['applications'] for a in same(x['ref'])}
                for c in self.items['customers']}
        packages = [e for e in self.elements.values() if e['type'] == 'work-package']
        resolved = []
        for link in self.links['outcomeLinks']:
            work = []
            for objective in link.get('objectives') or []:
                behind = sorted((w for w in packages if objective in (w['props'].get('objectiveIds') or [])),
                                key=lambda w: (w['props'].get('end') or '', w['ref']))
                changed = dict.fromkeys(a for w in behind for a in w['props'].get('changesIds') or [] if self.kind(a) == 'application')
                work.append({'objective': objective, 'workPackages': [w['ref'] for w in behind], 'changes': list(changed),
                             'reached': [a for a in changed if a in used[self.kpis[link['kpi']]['customer']]]})
            resolved.append({**link, 'work': work})
        self.links['outcomeLinks'] = resolved

    def load_view_links(self, view_links):
        """Links between two productscapes or two portfolio views."""
        self.links['viewLinks'] = view_links
        seen, groups = set(), {}
        for i, item in enumerate(view_links):
            where = f'links.json viewLinks[{i}]'
            for field in sorted(set(item) - {'type', 'from', 'to', 'confidence', 'note'}):
                self.error(where, f'unknown field {field!r}')
            if item.get('confidence', 'high') not in CONFIDENCE:
                self.error(where, f'confidence must be one of {CONFIDENCE}')
            kind, start, end = item.get('type'), item.get('from'), item.get('to')
            if kind not in VIEW_LINK_TYPES:
                self.error(where, f'type must be one of {tuple(VIEW_LINK_TYPES)}')
                continue
            self.check_ref(start, None, f'{where}.from')
            self.check_ref(end, None, f'{where}.to')
            kinds = self.kind(start), self.kind(end)
            if None in kinds:
                continue
            if start.split(':')[0] == end.split(':')[0]:
                self.error(where, 'from and to must be in different views; model links inside a view in that view')
                continue
            if (kinds[0] in PRODUCT_KINDS) != (kinds[1] in PRODUCT_KINDS):
                self.error(where, 'from and to must be in views of the same type; use brickLinks, productLinks, dataLinks '
                                  'or customerLinks between a productscape and a portfolio view')
                continue
            if not any(kinds[0] in a and kinds[1] in b for a, b in VIEW_LINK_TYPES[kind]) or (kind != 'uses' and kinds[0] != kinds[1]):
                self.error(where, f'{kind} cannot link {kinds[0]} to {kinds[1]}')
                continue
            key = (kind, *(sorted((start, end)) if kind == 'same-as' else (start, end)))
            if key in seen:
                self.error(where, f'duplicate {kind} link')
                continue
            if kind == 'migrates-to' and (kind, end, start) in seen:
                self.error(where, 'the two items migrate to each other')
            seen.add(key)
            if kind == 'same-as':
                merged = groups.get(start, {start}) | groups.get(end, {end})
                groups.update((ref, merged) for ref in merged)
        for group in {tuple(sorted(g)) for g in groups.values()}:
            views = [ref.split(':')[0] for ref in group]
            if len(set(views)) < len(views):
                self.error('links.json viewLinks', f'same-as links make two items of one view the same: {", ".join(group)}')
        self.same = {ref: sorted(group) for ref, group in sorted(groups.items())}
        for kind, start, end in sorted(seen):
            if kind != 'same-as' and end in self.same.get(start, ()):
                self.error('links.json viewLinks', f'{start} cannot be both same-as and {kind} {end}')

    # ---------- evidence ----------

    def load_evidence(self):
        seen = set()
        for path in sorted((self.dir / 'evidence').glob('*.json')):
            where_file = f'evidence/{path.name}'
            try:
                data = read_json(path)
            except json.JSONDecodeError as problem:
                self.error(where_file, f'invalid JSON: {problem}')
                continue
            self.evidence['sources'].append({'file': path.name, **(data.get('config') or {})})
            for i, fragment in enumerate(data.get('fragments', []) or []):
                where = f'{where_file} fragments[{i}]'
                if not isinstance(fragment, dict) or not fragment.get('id'):
                    self.error(where, 'a fragment needs an id')
                    continue
                if fragment['id'] in seen:
                    self.error(where, f'duplicate fragment id {fragment["id"]!r}')
                    continue
                seen.add(fragment['id'])
                for j, subject in enumerate(fragment.get('subjects', []) or []):
                    self.check_ref(subject, None, f'{where}.subjects[{j}]')
                team = fact_values(fragment).get('team')
                if team:
                    self.check_ref(team, 'organization-unit', f'{where} team')
                self.evidence['fragments'].append(dict(fragment, source=path.name))

    # ---------- stress test ----------

    def stress_test(self):
        """Follow what breaks through the links, both ways.

        scenarios: what a stressor of a productscape reaches: its bricks, the applications behind them, their owners,
        the open work packages that change them, and the risks of the portfolio views.
        failures: what stops when an application, a technology or a vendor fails. Nothing here is authored but stressorLinks."""
        same = lambda ref: self.same.get(ref, [ref])
        unique = lambda refs: list(dict.fromkeys(refs))
        props = lambda ref: self.elements[ref]['props']
        of_type = lambda kind: [e for e in self.elements.values() if e['type'] == kind]
        behind = {}  # brick -> applications
        for link in self.links['brickLinks']:
            for brick in same(link['brick']):
                behind.setdefault(brick, []).extend(link.get('applications') or [])
        live = lambda refs: unique(a for a in refs if props(a).get('lifecycle') not in ('planned', 'retired'))
        products, customers = self.items['products'], self.items['customers']
        served = lambda refs: [c['ref'] for c in customers if set(c['products']) & set(refs)]
        linked = {link['stressor']: link.get('risks') or [] for link in self.links['stressorLinks']}
        risks = [r for r in of_type('risk') if r['props'].get('status') != 'closed']

        scenarios = []
        for stressor in self.items['stressors']:
            bricks = [b for b in stressor['hitBricks'] if b in self.product_refs]
            applications = unique(a for b in bricks for a in behind.get(b, ()))
            reached = {x for a in applications for x in same(a)}
            hit = unique([*(p for p in stressor['hitProducts'] if p in self.product_refs),
                          *(p['ref'] for p in products if set(p['bricks']) & {x for b in bricks for x in same(b)})])
            named = unique(r for s in same(stressor['ref']) for r in linked.get(s, ()))
            work = [w['ref'] for w in of_type('work-package') if w['props'].get('status') != 'done' and reached & set(w['props'].get('changesIds') or [])]
            scenarios.append({
                'stressor': stressor['ref'], 'bricks': bricks, 'products': hit, 'customers': served(hit), 'applications': applications,
                'owners': unique(props(a)['ownerId'] for a in applications if props(a).get('ownerId')), 'workPackages': work, 'risks': named,
                # Risks of the same systems: perhaps the same event, which only a person can say.
                'nearRisks': [r['ref'] for r in risks if r['ref'] not in named and reached & set(r['props'].get('elementIds') or [])]})

        uses = {}    # application or technology -> applications of other views that need it
        for link in self.links['viewLinks']:
            if link['type'] == 'uses' and self.kind(link['from']) == 'application':
                uses.setdefault(link['to'], []).append(link['from'])
        for application in of_type('application'):
            for technology in application['props'].get('technologyIds') or []:
                uses.setdefault(technology, []).append(application['ref'])

        def failure(kind, name, start, ref=None):
            down, queue = [], list(start)
            while queue:
                item = queue.pop(0)
                for x in same(item):
                    if x not in down:
                        down.append(x)
                        queue += uses.get(x, ())
            applications = live(x for x in down if self.kind(x) == 'application')
            lost, hurt = [], []
            for brick in self.items['bricks']:
                needs = live(behind.get(brick['ref'], ()))
                broken = set(needs) & set(applications)
                if broken:
                    (lost if broken == set(needs) else hurt).append(brick['ref'])
            stopped = set(lost) | set(hurt)
            hit = [p['ref'] for p in products if stopped & set(p['bricks'])
                   or any(a['direct'] and a['ref'] in applications for a in p['applications'])]
            if not stopped and not hit:
                return None
            return {'kind': kind, 'name': name, 'ref': ref, 'applications': applications, 'lost': lost, 'hurt': hurt, 'products': hit, 'customers': served(hit),
                    'scenarios': [s['stressor'] for s in scenarios if {x for a in s['applications'] for x in same(a)} & set(applications)],
                    'risks': [r['ref'] for r in risks if set(r['props'].get('elementIds') or []) & {*down, *applications}]}

        failures = [failure(kind, e['name'], [e['ref']], e['ref']) for kind in ('application', 'technology') for e in of_type(kind)
                    if live([e['ref']])]
        names = {v['id']: v['name'].casefold() for v in self.views}
        vendors = {}
        for e in of_type('application'):
            vendor = str(e['props'].get('vendor') or '').strip()
            own = vendor.casefold() in names[e['view']] or names[e['view']] in vendor.casefold()  # built in-house
            if vendor and not own:
                vendors.setdefault(vendor, []).append(e['ref'])
        failures += [failure('vendor', vendor, live(refs)) for vendor, refs in vendors.items()]
        failures = [f for f in failures if f]
        failures.sort(key=lambda f: (-len(f['lost']), -len(f['products']), -len(f['hurt']), f['name']))
        return {'scenarios': scenarios, 'failures': failures}

    # ---------- output ----------

    def used_kpis(self):
        """The linked KPIs and those above them; a pyramid has many more, and the productscape shows them."""
        used = {}
        for ref in [link['kpi'] for link in self.links['outcomeLinks']] + [s for f in self.evidence['fragments'] for s in f.get('subjects') or []]:
            while ref in self.kpis and ref not in used:
                used[ref] = self.kpis[ref]
                ref = used[ref]['parent']
        return list(used.values())

    def payload(self):
        stress = self.stress_test()
        return {'architecture': {'id': self.id, **{k: v for k, v in self.config.items() if k != 'views'}},
                'views': self.views, **self.items, 'kpis': self.used_kpis(), 'elements': self.elements, 'links': self.links, 'same': self.same,
                'rules': self.rules, 'evidence': self.evidence, 'stress': stress, 'reconciliation': reconcile(self, stress)}


def load_architecture(directory, docs_root):
    return UnifiedArchitecture(directory, docs_root).load()


# ---------------------------------------------------------------- reconciliation

def fact_values(fragment):
    return {f.get('key'): f.get('value') for f in fragment.get('facts', []) or [] if f.get('key')}


def monthly_cost(facts):
    if isinstance(facts.get('monthlyCost'), (int, float)):
        return facts['monthlyCost']
    if isinstance(facts.get('annualCost'), (int, float)):
        return facts['annualCost'] / 12
    return 0


# Ratings that say an item is going away, per kind: (property, leaving values, growing values).
STANCE = {
    'application': ('time', ('migrate', 'eliminate'), ('invest',)),
    'technology': ('standardStatus', ('containment', 'retired'), ('standard', 'emerging')),
    'brick': ('status', ('sunset', 'divest'), ('invest', 'explore')),
}


def reconcile_dates(architecture, items, finding):
    """A brick needs an application to run on from the first day it is available to the last."""
    ALWAYS, NEVER, OPEN = '0000-00', '9999-99', '9999-12'

    def life(application):
        props = items[application]['props']
        date = lambda field: ((items.get(props.get(field)) or {}).get('props', {}).get('date') or '')[:7]
        if props.get('lifecycle') == 'retired':
            return NEVER, ALWAYS
        return date('introducedIn') or ALWAYS, date('retiredIn') or NEVER

    behind = {}
    for link in architecture.links['brickLinks']:
        for ref in architecture.same.get(link['brick'], [link['brick']]):
            behind.setdefault(ref, {}).update(dict.fromkeys(link.get('applications') or []))
    listed = lambda applications, side: ', '.join(f'{items[a]["name"]} ({life(a)[side]})' for a in applications)
    late = set()

    def early(item, bricks):
        """The bricks with nothing to run on yet when the item becomes available."""
        begins = period_end(item['availableFrom'])
        return [b for b in bricks if begins and behind.get(b) and min(life(a)[0] for a in behind[b]) > begins
                and min(life(a)[0] for a in behind[b]) != NEVER]

    for brick in architecture.items['bricks']:
        ref, applications = brick['ref'], list(behind.get(brick['ref'], ()))
        if not applications:
            continue
        if early(brick, [ref]):
            late.add(ref)
            finding('timing', 'high', ref, 'Available before anything is there to run it',
                    f'{brick["name"]} should be available from {brick["availableFrom"]}, but every application behind it arrives later: '
                    f'{listed(applications, 0)}.', related=applications)
        last = max(life(a)[1] for a in applications)
        ends = period_end(brick['availableUntil']) or OPEN
        if ALWAYS < last < ends:
            finding('timing', 'high' if brick.get('status') == 'invest' else 'medium', ref, 'Nothing left to run on',
                    f'Every application behind {brick["name"]} retires: {listed(applications, 1)}. The brick '
                    f'{"stays until " + brick["availableUntil"] if brick["availableUntil"] else "has no end date"}, '
                    'so either a link to the replacement is missing or the plan is.', related=applications)
    for product in architecture.items['products']:
        waiting = [b for b in early(product, product['bricks']) if b not in late]
        if waiting:
            finding('timing', 'high', product['ref'], 'Available before anything is there to run it',
                    f'{product["name"]} should be available from {product["availableFrom"]}, but these bricks have no application yet: '
                    + '; '.join(f'{items[b]["name"]} waits for {listed(behind[b], 0)}' for b in waiting) + '.', related=waiting)


def reconcile_view_links(architecture, items, finding):
    """Claims of two views about the same thing, or about something one takes from the other. No evidence needed."""
    views = {v['id']: v['title'] for v in architecture.views}

    def rating(ref):
        item, kind = items[ref], architecture.kind(ref)
        if kind not in STANCE:
            return None, ''
        field, leaving, growing = STANCE[kind]
        value = item.get('props', item).get(field) or ''
        if item.get('props', {}).get('lifecycle') == 'retired':
            return 'leaving', 'retired'
        return ('leaving' if value in leaving else 'growing' if value in growing else 'keeping' if value else None), value

    def month(ref, field):
        """The month an item arrives (introducedIn) or leaves (retiredIn), or ''. In a portfolio view that is the month of a plateau."""
        if 'props' not in items[ref]:
            return period_end(items[ref].get('availableFrom' if field == 'introducedIn' else 'availableUntil'))
        plateau = items.get(items[ref].get('props', {}).get(field))
        return ((plateau or {}).get('props', {}).get('date') or '')[:7]

    label = lambda ref: f'{items[ref]["name"]} ({views[ref.split(":")[0]]})'
    for group in sorted({tuple(g) for g in architecture.same.values()}):
        ratings = {ref: rating(ref) for ref in group}
        leaving = [ref for ref in group if ratings[ref][0] == 'leaving']
        staying = [ref for ref in group if ratings[ref][0] in ('growing', 'keeping')]
        if leaving and staying:
            severity = 'high' if any(ratings[ref][0] == 'growing' for ref in staying) else 'medium'
            claims = '; '.join(f'{views[ref.split(":")[0]]} rates it {ratings[ref][1]}' for ref in group if ratings[ref][0])
            finding('rating', severity, leaving[0], 'Views disagree about the same item',
                    f'{claims}. One plan retires what the other relies on.', related=[r for r in group if r != leaving[0]])
    for link in architecture.links['viewLinks']:
        start, end, kind = link['from'], link['to'], link['type']
        (start_stance, start_value), (end_stance, end_value) = rating(start), rating(end)
        arrives, leaves = month(end, 'introducedIn'), month(end, 'retiredIn')
        if kind == 'migrates-to':
            if month(start, 'retiredIn') and month(start, 'retiredIn') < arrives:
                finding('timing', 'high', start, 'Retires before its replacement arrives',
                        f'{label(start)} retires by {month(start, "retiredIn")}; {label(end)} arrives by {arrives}.', related=[end])
            if end_stance == 'leaving':
                finding('migration', 'high', start, 'Migration target is itself leaving',
                        f'{label(start)} migrates to {label(end)}, which is rated {end_value}.', related=[end])
            if start_stance in ('growing', 'keeping'):
                finding('migration', 'medium', start, 'Migration not reflected in the rating',
                        f'{label(start)} migrates to {label(end)}, but is still rated {start_value}.', related=[end])
        retiring = kind == 'uses' and end_stance == 'leaving' and start_stance != 'leaving'
        if retiring:
            finding('dependency', 'high' if start_stance == 'growing' else 'medium', start, 'Depends on something another view retires',
                    f'{label(start)} uses {label(end)}, which is rated {end_value}'
                    f'{f" and retires by {leaves}" if leaves else ""}.', related=[end])
        if kind == 'uses':
            begins, ends = month(start, 'introducedIn'), month(start, 'retiredIn')
            if leaves and (ends > leaves if ends else not retiring):  # without an end date, the finding above says it all
                # Leaving without a date may still be in time, so that is a weaker question.
                finding('timing', 'medium' if not ends and start_stance == 'leaving' else 'high', start, 'Outlives something it depends on',
                        f'{label(end)} retires by {leaves}; {label(start)} '
                        f'{f"stays until {ends}" if ends else "has no retirement date"}.', related=[end])
            planned = items[start].get('props', {}).get('lifecycle') == 'planned'
            if arrives and (begins < arrives if begins else not planned):
                finding('timing', 'medium', start, 'Depends on something that is not there yet',
                        f'{label(start)} {f"arrives by {begins}" if begins else "is already in use"}; '
                        f'{label(end)} arrives by {arrives}.', related=[end])
        if link.get('confidence') == 'low':
            finding('mapping', 'low', start, 'Low-confidence link',
                    link.get('note') or f'The {kind} link to {label(end)} needs review.', related=[end])


def reconcile_stress(architecture, stress, items, finding):
    """Scenarios of the productscapes against the plans and risks of the portfolio views."""
    elements, stated = architecture.elements, lambda ref: items[ref]['name']
    tested = set()
    for scenario in stress['scenarios']:
        stressor = items[scenario['stressor']]
        tested |= {*scenario['risks'], *scenario['nearRisks']}
        open_risks = [r for r in scenario['risks'] if elements[r]['props'].get('status') == 'open']
        mitigated = any(elements[r]['props'].get('mitigatedByIds') for r in scenario['risks'])
        if stressor['status'] in ('integrated', 'already-survived') and open_risks:
            finding('stress', 'medium', stressor['ref'], 'Called solved in one view, an open risk in the other',
                    f'The productscape marks this scenario {stressor["status"]}; the portfolio view still has '
                    f'{", ".join(stated(r) for r in open_risks)} as open.', related=open_risks)
        if stressor['status'] == 'candidate' and scenario['applications'] and not scenario['workPackages'] and not mitigated:
            finding('stress', 'medium', stressor['ref'], 'A scenario nobody is working on',
                    f'"{stressor["residue"] or stressor["response"]}" is still a candidate, and no open work package changes the applications it '
                    f'would need: {", ".join(stated(a) for a in scenario["applications"])}. Plan it, or accept the scenario.',
                    related=scenario['applications'])
    if not stress['scenarios']:
        return  # no stress test yet, so nothing is missing from it
    behind = {x for link in architecture.links['brickLinks'] for a in link.get('applications') or [] for x in architecture.same.get(a, [a])}
    for ref, risk in elements.items():
        props = risk['props']
        if risk['type'] != 'risk' or ref in tested or props.get('status') == 'closed':
            continue
        score, systems = (props.get('likelihood') or 0) * (props.get('impact') or 0), [e for e in props.get('elementIds') or [] if e in behind]
        if score >= architecture.rules['highRisk'] and systems:
            finding('stress', 'medium', ref, 'High risk without a stress test',
                    f'{risk["name"]} scores {score} of 25 on {", ".join(stated(a) for a in systems)}, which products run on, '
                    'but no scenario of a productscape reaches these systems.', related=systems)


def reconcile(architecture, stress):
    """Observed facts per application, coverage, orphans, and findings where a view's claim
    and the evidence (or the two views) disagree. Each finding is a question for an owner."""
    rules, elements = architecture.rules, architecture.elements
    name = lambda element_id: elements[element_id]['name'] if element_id in elements else element_id
    apps = [e for e in elements if elements[e]['type'] == 'application']
    observed = {app: {'monthlyCost': 0, 'commits90d': 0, 'repos': 0, 'p1Incidents90d': 0, 'seats': 0,
                      'activeUsers90d': 0, 'fragments': [], 'teams': []} for app in apps}
    same = lambda ref: architecture.same.get(ref, [ref])
    # What is observed about one real thing, whichever view's item a record points at; shared by its same-as items.
    pooled = {app: observed[app] for app in apps}
    for group in {tuple(same(app)) for app in apps if len(same(app)) > 1}:
        pooled.update(dict.fromkeys(group, {**observed[group[0]], 'fragments': [], 'teams': []}))
    cost_records = {}  # app -> records with a cost that point at it
    coverage = {'cost': {'mapped': 0, 'total': 0}, 'commits': {'mapped': 0, 'total': 0}, 'fragments': {'mapped': 0, 'total': 0}}
    orphans, findings = [], []

    def finding(kind, severity, subject, title, detail, evidence=(), related=()):
        findings.append({'kind': kind, 'severity': severity, 'subject': subject, 'title': title, 'detail': detail,
                         'evidence': list(evidence), **({'related': list(related)} if related else {})})

    for fragment in architecture.evidence['fragments']:
        facts = fact_values(fragment)
        subjects = [s for s in fragment.get('subjects', []) or [] if s in elements]
        app_subjects = [s for s in subjects if s in observed]
        cost = monthly_cost(facts)
        commits = facts.get('commits90d') if isinstance(facts.get('commits90d'), int) else 0
        coverage['cost']['total'] += cost
        coverage['commits']['total'] += commits
        coverage['fragments']['total'] += 1
        if fragment.get('subjects'):
            coverage['fragments']['mapped'] += 1
        else:
            orphans.append({'id': fragment['id'], 'type': fragment.get('type', ''), 'title': fragment.get('title', ''),
                            'source': fragment['source'], 'monthlyCost': round(cost), 'commits90d': commits})
        if app_subjects:
            coverage['cost']['mapped'] += cost
            coverage['commits']['mapped'] += commits
        # Cost is shared between the things a record points at; two same-as items are one thing.
        things = {same(app)[0] for app in app_subjects}
        targets = [observed[app] for app in app_subjects]
        targets += [pooled[thing] for thing in sorted(things) if pooled[thing] is not observed[thing]]
        for o in targets:
            o['fragments'].append(fragment['id'])
            o['monthlyCost'] += cost / len(things)
            o['commits90d'] += commits
            for key in ('p1Incidents90d', 'seats', 'activeUsers90d'):
                o[key] += facts.get(key, 0) or 0
            if fragment.get('type') == 'source-code-repository':
                o['repos'] += 1
                if facts.get('team') and facts['team'] not in o['teams']:
                    o['teams'].append(facts['team'])
        for app in app_subjects:
            props = elements[app]['props']
            if cost:
                cost_records.setdefault(app, []).append(fragment['id'])
            if fragment.get('type') == 'source-code-repository':
                team = facts.get('team')
                if team and props.get('ownerId') and team not in same(props['ownerId']) \
                        and not any(peer != app and peer.split(':')[0] == team.split(':')[0] for peer in same(app)):
                    finding('ownership', 'medium', app, f'{fragment.get("title")} is built by another unit',
                            f'The portfolio view says {name(props["ownerId"])} owns {name(app)}; '
                            f'the commits come from {name(team)}.', [fragment['id']])
                for tech_id in subjects:
                    tech = elements.get(tech_id)
                    status = tech and tech['props'].get('standardStatus')
                    if tech and tech['type'] == 'technology' and status in ('containment', 'retired') \
                            and commits >= rules['activeCommits90d']:
                        finding('standards', 'medium', app, f'Active development on {status} technology',
                                f'{fragment.get("title")} had {commits} commits in 90 days on {tech["name"]}, '
                                f'a {status} standard.', [fragment['id']])
            if fragment.get('type') == 'aws-account-cost':
                hosting = {elements[t]['props'].get('hosting') for t in props.get('technologyIds', []) or [] if t in elements}
                if 'public-cloud' not in hosting:
                    finding('hosting', 'medium', app, 'Public-cloud spend on an application modelled off the cloud',
                            f'{fragment.get("title")} costs about EUR {cost:,.0f} a month, but no public-cloud technology '
                            f'is modelled for {name(app)}.', [fragment['id']])
            trend = facts.get('costTrend3m')
            if isinstance(trend, (int, float)) and trend > rules['costRisingPercent'] and props.get('time') in ('eliminate', 'migrate'):
                finding('cost', 'high', app, f'Cost rising on an application marked {props["time"]}',
                        f'{fragment.get("title")} grew {trend}% in three months.', [fragment['id']])

    # A portfolio view nobody collected evidence for has nothing missing, application by application.
    evidenced = {elements[app]['view'] for app in apps if observed[app]['fragments']}
    for app in apps:
        props, o = elements[app]['props'], observed[app]
        if elements[app]['view'] in evidenced and props.get('lifecycle') not in ('planned', 'retired') and not pooled[app]['fragments']:
            finding('footprint', 'low', app, 'No observed footprint',
                    'No cost, code, licence or incident evidence points at this application; '
                    'it may be missing from the evidence, or no longer exist.')
        retiring = props.get('time') == 'eliminate' or (props.get('retiredIn') and props.get('lifecycle') == 'phasing-out')
        if retiring and o['commits90d'] >= rules['activeCommits90d']:
            finding('lifecycle', 'high', app, 'Active development on a retiring application',
                    f'{o["commits90d"]} commits in 90 days, while the portfolio view marks it {props.get("time")} '
                    f'(retires in {name(props.get("retiredIn", "?"))}).', o['fragments'])
        if o['p1Incidents90d'] >= rules['highP1Incidents90d']:
            finding('health', 'high' if props.get('time') == 'invest' else 'medium', app, 'Unhealthy application',
                    f'{o["p1Incidents90d"]} P1 incidents in 90 days; rated {props.get("time")} '
                    f'with technical fit {props.get("technicalFit", "?")}/5.', o['fragments'])
        if o['seats'] and o['activeUsers90d'] / o['seats'] < rules['lowLicenceUtilisation']:
            finding('licence', 'low', app, 'Low licence utilisation',
                    f'{o["activeUsers90d"]:,} of {o["seats"]:,} seats active in 90 days '
                    f'({o["activeUsers90d"] / o["seats"]:.0%}).', o['fragments'])

    for group in sorted({tuple(g) for g in architecture.same.values()}):
        # Different records on both sides may be one cost seen twice, such as a platform and its recharge.
        priced = [app for app in group if cost_records.get(app)]
        if len(priced) > 1 and not set.intersection(*(set(cost_records[app]) for app in priced)):
            records = sorted({record for app in priced for record in cost_records[app]})
            finding('double-cost', 'medium', priced[0], 'Cost may be counted twice',
                    f'Separate cost records point at {name(priced[0])} in {len(priced)} views. If one is a recharge of the other, '
                    'the total counts it twice; keep one, or point a single record at both.', records, related=priced[1:])

    # What a product costs to run: a shared application is split evenly, so the products add up to the total.
    for product in architecture.items['products']:
        costs = {tuple(same(a['ref'])): (pooled[a['ref']]['monthlyCost'], a['products']) for a in product.get('applications', ())}
        product['runCost'] = {'dedicated': round(sum(cost for cost, products in costs.values() if products == 1)),
                              'share': round(sum(cost / products for cost, products in costs.values()))}

    items = {**elements, **{item['ref']: item for key in PRODUCT_KINDS.values() for item in architecture.items[key]}}
    reconcile_view_links(architecture, items, finding)
    reconcile_dates(architecture, items, finding)
    reconcile_stress(architecture, stress, items, finding)

    # Productscapes against portfolio views; no evidence needed.
    for brick in architecture.items['bricks']:
        links = [link for link in architecture.links['brickLinks'] if link.get('brick') == brick['ref']]
        behind = dict.fromkeys(a for link in links for a in link.get('applications', []) or [])
        live = [a for a in behind if a in elements and elements[a]['props'].get('lifecycle') != 'retired']
        if brick.get('status') == 'invest' and live and all(elements[a]['props'].get('time') in ('tolerate', 'eliminate') for a in live):
            finding('alignment', 'high', brick['ref'], 'Product invests, portfolio does not',
                    f'The productscape marks {brick["name"]} invest; every application behind it is rated tolerate or eliminate.')
        retiring = [a for a in live if elements[a]['props'].get('time') == 'eliminate']
        if retiring:
            finding('alignment', 'medium', brick['ref'], 'Brick runs partly on systems being eliminated',
                    f'{brick["name"]} depends on {", ".join(name(a) for a in retiring)}; '
                    'the product roadmap has to absorb the migration.')
        for link in links:
            if link.get('claimed'):
                finding('capability', 'low', brick['ref'], 'Capability not supported by the applications behind the brick',
                        f'The link says {brick["name"]} delivers {", ".join(name(c) for c in link["claimed"])}, '
                        f'but the portfolio view does not say so for {", ".join(name(a) for a in link["applications"])}. '
                        'Correct the portfolio view, or link the application that does support it.', related=link['claimed'])
            if link.get('confidence') == 'low':
                finding('mapping', 'low', brick['ref'], 'Low-confidence link',
                        link.get('note') or 'The link between this brick and the portfolio needs review.')

    # Customer outcomes against the plans of the portfolio views.
    late = {}
    for link in architecture.links['outcomeLinks']:
        kpi = architecture.kpis[link['kpi']]
        customer = next(c for c in architecture.items['customers'] if c['ref'] == kpi['customer'])
        for work in link['work']:
            objective, behind = elements[work['objective']], work['workPackages']
            due = (objective['props'].get('dueDate') or '')[:7]
            ends = [(elements[w]['props'].get('end') or '')[:7] for w in behind]
            if due and ends and all(end > due for end in ends):
                late.setdefault(work['objective'], []).append(kpi)
            if work['changes'] and not work['reached']:
                finding('outcome', 'medium', kpi['ref'], 'The work does not reach this customer',
                        f'{objective["name"]} should improve "{kpi["name"]}" for {customer["name"]}, but no product of this customer runs on '
                        f'what its work packages change ({", ".join(name(a) for a in work["changes"])}). Either the plan misses the customer, '
                        'or a link from a brick is missing.', related=[work['objective'], *behind])
    for ref, kpis in late.items():
        behind = next(w['workPackages'] for link in architecture.links['outcomeLinks'] for w in link['work'] if w['objective'] == ref)
        finding('outcome', 'medium', kpis[0]['ref'], 'Promised before the work is done',
                f'{name(ref)} is due in {elements[ref]["props"]["dueDate"]}, but every work package behind it ends later: '
                + ', '.join(f'{name(w)} ({elements[w]["props"]["end"]})' for w in behind) + '. Customer outcomes that wait for it: '
                + ', '.join(f'"{k["name"]}"' for k in kpis) + '.', related=[ref, *behind])

    rank = {'high': 0, 'medium': 1, 'low': 2}
    findings.sort(key=lambda f: (rank[f['severity']], f['kind'], f['subject']))
    for item in coverage.values():
        item['mapped'], item['total'] = round(item['mapped']), round(item['total'])
    orphans.sort(key=lambda o: -(o['monthlyCost'] or 0))
    for o in {id(o): o for o in pooled.values()}.values():
        o['monthlyCost'] = round(o['monthlyCost'])
    return {'observed': {k: v for k, v in pooled.items() if v['fragments']}, 'coverage': coverage,
            'orphans': orphans, 'findings': findings}
