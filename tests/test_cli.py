import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLKIT = Path(__file__).resolve().parents[1]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text), encoding='utf-8')


class CliTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / 'unified'
        for shop in ('web', 'store'):
            domain = self.root / 'products/_config/product-domains/g' / shop
            write(domain / 'start/config.json', {'name': shop.title()})
            write(domain / 'product-bricks/product-bricks.json', {'rootGroups': [
                {'name': 'Core', 'bricks': [{'id': 'ordr', 'name': 'Orders', 'status': 'invest'}]}]})
            (self.root / 'products/docs/g' / shop).mkdir(parents=True)
        for ea, time in (('local', 'eliminate'), ('group', 'invest')):
            repository = {'metamodel': {'elementTypes': [{'id': 'application', 'name': 'Application'},
                                                         {'id': 'organization-unit', 'name': 'Unit'}]},
                          'architecture': {'name': ea.title()},
                          'elements': [{'id': 'org-it', 'type': 'organization-unit', 'name': 'IT', 'props': {}},
                                       {'id': 'app-oms', 'type': 'application', 'name': 'OMS',
                                        'props': {'time': time, 'ownerId': 'org-it'}}]}
            write(self.root / f'ea/docs/g/{ea}/repository.js', 'window.EA_REPOSITORY = ' + json.dumps(repository) + ';\n')
        self.source = self.project / '_config/unified-architectures/shop'

    def run_cli(self, script, *arguments, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith('UNIFIED_')}
        return subprocess.run([sys.executable, str(script), *arguments], capture_output=True, text=True,
                              env=dict(clean, PYTHONDONTWRITEBYTECODE='1', **env))

    def new(self, *views):
        views = views or ('--product', '../products:g/web', '--product', 'store=../products:g/store',
                          '--portfolio', 'local=../ea:g/local', '--portfolio', 'group=../ea:g/group')
        return self.run_cli(TOOLKIT / 'unified.py', 'new', 'shop', '--project', str(self.project), *views)

    def launch(self, *arguments, **env):
        return self.run_cli(self.project / 'unified.py', *arguments, **env)

    def set_config(self, **values):
        path = self.project / 'unified.json'
        write(path, dict(json.loads(path.read_text()), **values))

    def link(self, *bricks):
        write(self.source / 'links.json', {'brickLinks': list(bricks)})

    def built(self):
        result = self.launch('build', 'shop')
        self.assertEqual(result.returncode, 0, result.stderr)
        text = (self.project / 'docs/shop/architecture.js').read_text()
        return json.loads(text.split(' = ', 1)[1].rstrip().rstrip(';'))

    def test_several_views_of_each_type(self):
        created = self.new()
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertNotEqual(self.new().returncode, 0, 'new must refuse an existing ID')
        empty = self.launch('validate', 'shop')
        self.assertEqual(empty.returncode, 0, empty.stderr)
        self.assertIn('web-product: 1 of 1 bricks have no link', empty.stdout)
        self.assertEqual(self.launch('validate', 'shop', '--strict').returncode, 1)
        self.link({'brick': 'web-product:brick/ordr', 'applications': ['local:app-oms']},
                  {'brick': 'store:brick/ordr', 'applications': ['local:app-oms']},
                  {'brick': 'store:brick/ordr', 'applications': ['group:app-oms'], 'confidence': 'low'})
        strict = self.launch('validate', 'shop', '--strict')
        self.assertEqual(strict.returncode, 0, strict.stderr)
        data = self.built()
        self.assertEqual([b['ref'] for b in data['bricks']], ['web-product:brick/ordr', 'store:brick/ordr'])
        self.assertEqual(data['elements']['group:app-oms']['props']['ownerId'], 'group:org-it')
        invests = [f['subject'] for f in data['reconciliation']['findings'] if f['title'] == 'Product invests, portfolio does not']
        self.assertEqual(invests, ['web-product:brick/ordr'], 'store also runs on an invest application in the other portfolio')
        for page in ('links', 'evidence', 'stress', 'views/web-product', 'views/store', 'views/local', 'views/group'):
            self.assertTrue((self.project / 'docs/shop' / page / 'index.html').is_file(), page)

    def test_product_views_only(self):
        self.assertEqual(self.new('--product', '../products:g/web', '--product', '../products:g/store').returncode, 0)
        strict = self.launch('validate', 'shop', '--strict')
        self.assertEqual(strict.returncode, 0, strict.stderr)
        self.assertEqual(self.built()['elements'], {})

    def test_footprint_needs_evidence_in_that_view(self):
        self.new()
        footprint = lambda: [f['subject'] for f in self.built()['reconciliation']['findings'] if f['kind'] == 'footprint']
        self.assertEqual(footprint(), [])
        path = self.root / 'ea/docs/g/local/repository.js'
        repository = json.loads(path.read_text().split(' = ', 1)[1].rstrip().rstrip(';'))
        repository['elements'].append({'id': 'app-crm', 'type': 'application', 'name': 'CRM', 'props': {}})
        write(path, 'window.EA_REPOSITORY = ' + json.dumps(repository) + ';\n')
        write(self.source / 'evidence/cost.json', {'fragments': [{'id': 'c1', 'subjects': ['local:app-oms']}]})
        self.assertEqual(footprint(), ['local:app-crm'])

    def test_errors(self):
        self.assertIn('at least two views', self.new('--product', '../products:g/web').stderr)
        self.new()
        for link, message in (({'brick': 'brick/ordr'}, 'must start with a view id'),
                              ({'brick': 'store:brick/none'}, 'unknown reference'),
                              ({'brick': 'store:brick/ordr', 'applications': ['local:org-it']}, 'expected application'),
                              ({'brick': 'store:brick/ordr', 'applicationIds': []}, "unknown field 'applicationIds'"),
                              ({'brick': 'store:brick/ordr', 'claimed': []}, "unknown field 'claimed'")):
            with self.subTest(message):
                self.link(link)
                self.assertIn(message, self.launch('validate', 'shop').stderr)
        config = json.loads((self.source / 'architecture.json').read_text())
        config['views'][1] = dict(config['views'][0], id='again')
        write(self.source / 'architecture.json', config)
        self.assertIn('already used by another view', self.launch('validate', 'shop').stderr)

    def test_capabilities_follow_from_applications(self):
        self.new()
        path = self.root / 'ea/docs/g/local/repository.js'
        repository = json.loads(path.read_text().split(' = ', 1)[1].rstrip(';\n'))
        repository['metamodel']['elementTypes'].append({'id': 'capability', 'name': 'Capability'})
        repository['elements'][1]['props']['capabilityIds'] = ['cap-order', 'cap-pay']
        repository['elements'] += [{'id': i, 'type': 'capability', 'name': i, 'parent': parent, 'props': {}} for i, parent in (
            ('cap-sales', None), ('cap-order', 'cap-sales'), ('cap-pay', None), ('cap-ship', None))]
        write(path, 'window.EA_REPOSITORY = ' + json.dumps(repository) + ';\n')
        both = ['local:cap-order', 'local:cap-pay']
        for named, expected, reported in ((None, both, False), (['local:cap-pay'], ['local:cap-pay'], False),
                                          (['local:cap-sales'], ['local:cap-sales'], False),
                                          (['local:cap-ship'], ['local:cap-ship'], True)):
            with self.subTest(named=named):
                self.link({'brick': 'web-product:brick/ordr', 'applications': ['local:app-oms', 'group:app-oms'],
                           **({'capabilities': named} if named else {})})
                data = self.built()
                self.assertEqual(data['links']['brickLinks'][0]['capabilities'], expected)
                self.assertEqual(bool(self.findings(data, 'capability')), reported)
        self.link({'brick': 'web-product:brick/ordr', 'applications': ['local:app-oms'], 'capabilities': both[::-1]})
        self.assertIn('already follow from its applications', self.launch('validate', 'shop').stdout)

    def test_products_run_on_the_applications_behind_their_bricks(self):
        for shop in ('web', 'store'):
            domain = self.root / 'products/_config/product-domains/g' / shop
            write(domain / 'product-deployments/products.json', {'portfolio': {'products': [{'id': 'shop'}, {'id': 'gift'}]}})
            write(domain / 'product-deployments/deployment.json', {'channels': [{'channels': [{'deployedBricks': [
                {'brickId': 'ordr', 'usedInProducts': [{'productId': 'shop'}]}]}]}]})
        self.new()
        write(self.source / 'evidence/cost.json', {'fragments': [
            {'id': ea, 'facts': [{'key': 'monthlyCost', 'value': 100}], 'subjects': [f'{ea}:app-oms']} for ea in ('local', 'group')]})
        bricks = [{'brick': f'{view}:brick/ordr', 'applications': ['local:app-oms']} for view in ('web-product', 'store')]
        direct = {'product': 'web-product:product/gift', 'applications': ['group:app-oms']}
        write(self.source / 'links.json', {'brickLinks': bricks, 'productLinks': [direct]})
        products = {p['ref']: p for p in self.built()['products']}
        self.assertEqual(products['store:product/shop']['applications'], [{'ref': 'local:app-oms', 'direct': False, 'products': 2}])
        self.assertEqual(products['store:product/shop']['runCost'], {'dedicated': 0, 'share': 50})
        self.assertEqual(products['web-product:product/gift']['applications'], [{'ref': 'group:app-oms', 'direct': True, 'products': 1}])
        self.assertEqual(products['web-product:product/gift']['runCost'], {'dedicated': 100, 'share': 100})
        self.assertEqual(products['store:product/gift']['applications'], [])
        write(self.source / 'links.json', {'brickLinks': bricks, 'productLinks': [direct],
                                           'viewLinks': [{'type': 'same-as', 'from': 'web-product:product/shop', 'to': 'store:product/shop'}]})
        products = {p['ref']: p for p in self.built()['products']}
        self.assertEqual(products['store:product/shop']['runCost'], {'dedicated': 100, 'share': 100}, 'one product in two views')
        write(self.source / 'links.json', {'brickLinks': bricks, 'productLinks': [
            {'product': 'store:product/shop', 'applications': ['local:app-oms']}]})
        self.assertIn('through its bricks; remove them', self.launch('validate', 'shop').stdout)

    def test_outcomes_follow_the_plan_to_the_customer(self):
        domain = self.root / 'products/_config/product-domains/g/web'
        write(domain / 'product-deployments/products.json', {'portfolio': {'products': [{'id': 'shop', 'primaryCustomers': [{'id': 'buyr'}]}]}})
        write(domain / 'product-deployments/deployment.json', {'channels': [{'deployedBricks': [
            {'brickId': 'ordr', 'usedInProducts': [{'productId': 'shop'}]}]}]})
        write(domain / 'customers/customers.json', [{'customers': [{'id': 'buyr', 'name': 'Buyer', 'kpiPyramids': {'customerOutcomes': {
            'top': {'id': 'top', 'name': 'Orders right'}, 'branches': [{'id': 'time', 'name': 'On time', 'children': []}]}}}]}])
        self.new()
        path = self.root / 'ea/docs/g/local/repository.js'
        repository = json.loads(path.read_text().split(' = ', 1)[1].rstrip(';\n'))
        repository['elements'] += [
            {'id': 'obj-fast', 'type': 'objective', 'name': 'Faster', 'props': {'dueDate': '2027-06'}},
            {'id': 'wp-oms', 'type': 'work-package', 'name': 'New OMS', 'props': {'end': '2027-06', 'objectiveIds': ['obj-fast'], 'changesIds': ['app-oms', 'org-it']}}]
        kpi, objective = 'web-product:kpi/buyr/time', 'local:obj-fast'
        def outcome(end, application):
            repository['elements'][-1]['props']['end'] = end
            write(path, 'window.EA_REPOSITORY = ' + json.dumps(repository) + ';\n')
            write(self.source / 'links.json', {'brickLinks': [{'brick': 'web-product:brick/ordr', 'applications': [application]}],
                                               'outcomeLinks': [{'kpi': kpi, 'objectives': [objective]}]})
            return self.built()
        data = outcome('2027-06', 'local:app-oms')
        self.assertEqual(data['links']['outcomeLinks'][0]['work'], [
            {'objective': objective, 'workPackages': ['local:wp-oms'], 'changes': ['local:app-oms'], 'reached': ['local:app-oms']}])
        self.assertEqual([k['id'] for k in data['kpis']], ['time', 'top'], 'the KPI and what it is part of')
        self.assertEqual(self.findings(data, 'outcome'), [])
        titles = lambda data: [f['title'] for f in data['reconciliation']['findings'] if f['kind'] == 'outcome']
        self.assertEqual(titles(outcome('2027-09', 'local:app-oms')), ['Promised before the work is done'])
        self.assertEqual(titles(outcome('2027-06', 'group:app-oms')), ['The work does not reach this customer'])
        kpi = 'web-product:kpi/buyr/none'
        write(self.source / 'links.json', {'outcomeLinks': [{'kpi': kpi, 'objectives': [objective]}]})
        self.assertIn('unknown reference', self.launch('validate', 'shop').stderr)

    def test_owners_and_dates_of_bricks(self):
        self.new()
        domain = self.root / 'products/_config/product-domains/g/web'
        links = {'brickLinks': [{'brick': 'web-product:brick/ordr', 'applications': ['local:app-oms']}],
                 'teamLinks': [{'team': 'web-product:team/sales', 'units': ['local:org-it']}]}
        write(self.source / 'links.json', links)
        write(domain / 'teams/teams.json', {'teams': [{'id': 'sales', 'name': 'Sales'}]})
        def brick(**fields):
            write(domain / 'product-bricks/product-bricks.json', {'rootGroups': [
                {'name': 'Core', 'bricks': [{'id': 'ordr', 'name': 'Orders', 'ownerId': 'sales', **fields}]}]})
            return self.built()
        early, stranded = 'Available before anything is there to run it', 'Nothing left to run on'
        for application, fields, expected in (
                ({'introducedIn': 'pl-2027'}, {'availableFrom': '2027-Q2'}, [early]),
                ({'introducedIn': 'pl-2027'}, {'availableFrom': '2027-Q4'}, []),
                ({'introducedIn': 'pl-2027'}, {'availableFrom': '2027'}, []),
                ({'introducedIn': 'pl-2027'}, {}, []),
                ({'retiredIn': 'pl-2027'}, {}, [stranded]),
                ({'retiredIn': 'pl-2027'}, {'availableUntil': '2028'}, [stranded]),
                ({'retiredIn': 'pl-2028'}, {'availableUntil': '2027-06'}, [])):
            with self.subTest(application=application, fields=fields):
                self.date('local', **application)
                data = brick(**fields)
                self.assertEqual([f['title'] for f in data['reconciliation']['findings'] if f['kind'] == 'timing'], expected)
        self.assertEqual(data['bricks'][0]['owners'], ['local:org-it'])
        write(domain / 'product-deployments/products.json', {'portfolio': {'products': [{'id': 'shop', 'ownerId': 'sales'}]}})
        self.assertEqual(self.built()['products'][0]['owners'], ['local:org-it'])
        write(self.source / 'links.json', {**links, 'productLinks': [{'product': 'web-product:product/shop', 'owner': 'local:org-it'}]})
        self.assertIn('already follows from its team', self.launch('validate', 'shop').stdout)

    def test_stress_test(self):
        self.new()
        domain = self.root / 'products/_config/product-domains/g/web'
        write(domain / 'product-deployments/products.json', {'portfolio': {'products': [{'id': 'shop', 'primaryCustomers': [{'id': 'buyer'}]}]}})
        write(domain / 'product-deployments/deployment.json', {'channels': [{'deployedBricks': [{'brickId': 'ordr', 'usedInProducts': [{'productId': 'shop'}]}]}]})
        write(domain / 'customers/customers.json', [{'group': 'All', 'customers': [{'id': 'buyer', 'name': 'Buyer'}]}])
        def scenario(status):
            write(domain / 'residuality/residuality.json', {'stressors': [
                {'id': 'outage', 'name': 'Outage', 'status': status, 'impacts': [{'targetType': 'brick', 'targetId': 'ordr'}, {'targetType': 'vision', 'targetId': 'x'}]}]})
        path = self.root / 'ea/docs/g/local/repository.js'
        original = json.loads(path.read_text().split(' = ', 1)[1].rstrip().rstrip(';'))
        def elements(*extra):
            write(path, 'window.EA_REPOSITORY = ' + json.dumps({**original, 'elements': original['elements'] + [
                {'id': i, 'type': t, 'name': i, 'props': p} for i, t, p in extra]}) + ';\n')
        def links(**more):
            write(self.source / 'links.json', {'brickLinks': [{'brick': 'web-product:brick/ordr', 'applications': ['local:app-oms', 'local:app-pay']}], **more})
        pay = ('app-pay', 'application', {'vendor': 'PayCo', 'technologyIds': ['tech-db']})
        database = ('tech-db', 'technology', {})
        risk = lambda **p: ('risk-out', 'risk', {'likelihood': 3, 'impact': 4, 'status': 'open', 'elementIds': ['app-pay'], **p})
        work = ('wp-fix', 'work-package', {'changesIds': ['app-pay'], 'status': 'approved'})
        titles = lambda data: [f['title'] for f in data['reconciliation']['findings'] if f['kind'] == 'stress']

        scenario('candidate')
        elements(pay, database, risk())
        links(viewLinks=[{'type': 'uses', 'from': 'local:app-oms', 'to': 'group:app-oms'}])
        data = self.built()
        found = data['stress']['scenarios'][0]
        self.assertEqual((found['products'], found['customers'], found['owners'], found['nearRisks']),
                         (['web-product:product/shop'], ['web-product:customer/buyer'], ['local:org-it'], ['local:risk-out']))
        self.assertEqual(titles(data), ['A scenario nobody is working on'])
        failures = {(f['kind'], f['name'], (f['ref'] or '').split(':')[0]): f for f in data['stress']['failures']}
        brick = ['web-product:brick/ordr']
        self.assertEqual({key: (f['lost'], f['hurt']) for key, f in failures.items()}, {
            ('application', 'OMS', 'local'): ([], brick), ('application', 'app-pay', 'local'): ([], brick),
            ('application', 'OMS', 'group'): ([], brick),  # through the application that uses it
            ('technology', 'tech-db', 'local'): ([], brick), ('vendor', 'PayCo', ''): ([], brick)})

        elements(pay, database, risk(), work)
        self.assertEqual(titles(self.built()), [])
        scenario('integrated')
        links(stressorLinks=[{'stressor': 'web-product:stressor/outage', 'risks': ['local:risk-out']}])
        data = self.built()
        self.assertEqual(titles(data), ['Called solved in one view, an open risk in the other'])
        self.assertEqual(data['stress']['scenarios'][0]['nearRisks'], [])
        write(self.source / 'links.json', {'brickLinks': [{'brick': 'web-product:brick/ordr', 'applications': ['local:app-oms']},
                                                          {'brick': 'store:brick/ordr', 'applications': ['local:app-pay']}]})
        data = self.built()
        self.assertEqual(titles(data), ['High risk without a stress test'])
        self.assertEqual(next(f for f in data['stress']['failures'] if f['name'] == 'app-pay')['lost'], ['store:brick/ordr'])

    def view_links(self, *links, **others):
        write(self.source / 'links.json', {'viewLinks': [dict(zip(('type', 'from', 'to'), link)) for link in links], **others})

    def findings(self, data, *kinds):
        return [(f['kind'], f['severity'], f['subject']) for f in data['reconciliation']['findings'] if f['kind'] in kinds]

    def test_same_as_pools_evidence_and_compares_ratings(self):
        self.new()
        self.view_links(('same-as', 'local:app-oms', 'group:app-oms'), ('same-as', 'web-product:brick/ordr', 'store:brick/ordr'),
                        brickLinks=[{'brick': 'store:brick/ordr', 'applications': ['group:app-oms']}])
        cost = lambda name, value, *subjects: {'id': name, 'facts': [{'key': 'monthlyCost', 'value': value}], 'subjects': list(subjects)}
        shared = cost('shared', 100, 'local:app-oms', 'group:app-oms')
        write(self.source / 'evidence/cost.json', {'fragments': [shared]})
        self.assertEqual(self.launch('validate', 'shop', '--strict').returncode, 0, 'the other brick is linked through same-as')
        data = self.built()
        observed = data['reconciliation']['observed']
        self.assertEqual([observed[a]['monthlyCost'] for a in ('local:app-oms', 'group:app-oms')], [100, 100])
        self.assertEqual(observed['local:app-oms']['fragments'], ['shared'])
        self.assertEqual(self.findings(data, 'rating', 'double-cost', 'footprint'), [('rating', 'high', 'local:app-oms')])
        write(self.source / 'evidence/cost.json', {'fragments': [cost('platform', 100, 'group:app-oms'), cost('recharge', 30, 'local:app-oms')]})
        data = self.built()
        self.assertEqual(data['reconciliation']['observed']['local:app-oms']['monthlyCost'], 130)
        self.assertEqual(self.findings(data, 'double-cost'), [('double-cost', 'medium', 'group:app-oms')])

    def test_uses_and_migrates_to(self):
        self.new()
        self.view_links(('uses', 'group:app-oms', 'local:app-oms'), ('migrates-to', 'group:app-oms', 'local:app-oms'))
        self.assertEqual(sorted(self.findings(self.built(), 'dependency', 'migration')), [
            ('dependency', 'high', 'group:app-oms'), ('migration', 'high', 'group:app-oms'), ('migration', 'medium', 'group:app-oms')])
        self.view_links(('uses', 'local:app-oms', 'group:app-oms'), ('migrates-to', 'local:app-oms', 'group:app-oms'))
        self.assertEqual(self.findings(self.built(), 'dependency', 'migration'), [])

    def date(self, ea, **props):
        """Give the one application of a portfolio view these properties, and the view two plateaus."""
        path = self.root / f'ea/docs/g/{ea}/repository.js'
        data = json.loads(path.read_text().split(' = ', 1)[1].rstrip(';\n'))
        data['metamodel']['elementTypes'].append({'id': 'plateau', 'name': 'Plateau'})
        data['elements'][1]['props'] = props
        data['elements'] = data['elements'][:2] + [
            {'id': f'pl-{year}', 'type': 'plateau', 'name': year, 'props': {'date': f'{year}-12'}} for year in ('2027', '2028')]
        write(path, 'window.EA_REPOSITORY = ' + json.dumps(data) + ';\n')

    def test_dates(self):
        self.new()
        local = 'local:app-oms'
        for kind, start, end, expected in (
                ('uses', {'time': 'eliminate', 'retiredIn': 'pl-2028'}, {'retiredIn': 'pl-2027'}, [('timing', 'high', local)]),
                ('uses', {'time': 'eliminate', 'retiredIn': 'pl-2027'}, {'retiredIn': 'pl-2027'}, []),
                ('uses', {'time': 'migrate'}, {'retiredIn': 'pl-2027'}, [('timing', 'medium', local)]),
                ('uses', {'time': 'invest'}, {'retiredIn': 'pl-2027'}, [('timing', 'high', local)]),
                ('uses', {'lifecycle': 'active'}, {'introducedIn': 'pl-2027'}, [('timing', 'medium', local)]),
                ('uses', {'lifecycle': 'planned'}, {'introducedIn': 'pl-2027'}, []),
                ('uses', {'introducedIn': 'pl-2027'}, {'introducedIn': 'pl-2028'}, [('timing', 'medium', local)]),
                ('uses', {'introducedIn': 'pl-2028'}, {'introducedIn': 'pl-2027'}, []),
                ('uses', {}, {}, []),
                ('uses', {'time': 'invest'}, {'time': 'eliminate', 'retiredIn': 'pl-2027'}, [('dependency', 'high', local)]),
                ('migrates-to', {'time': 'migrate', 'retiredIn': 'pl-2027'}, {'introducedIn': 'pl-2028'}, [('timing', 'high', local)]),
                ('migrates-to', {'time': 'migrate', 'retiredIn': 'pl-2028'}, {'introducedIn': 'pl-2027'}, [])):
            with self.subTest(kind=kind, start=start, end=end):
                self.date('local', **start)
                self.date('group', **end)
                self.view_links((kind, local, 'group:app-oms'))
                self.assertEqual(self.findings(self.built(), 'timing', 'dependency'), expected)

    def test_view_link_errors(self):
        self.new()
        for links, message in (([('replaces', 'local:app-oms', 'group:app-oms')], 'type must be one of'),
                               ([('uses', 'local:app-oms', 'local:app-oms')], 'must be in different views'),
                               ([('uses', 'store:brick/ordr', 'local:app-oms')], 'views of the same type'),
                               ([('same-as', 'local:app-oms', 'group:org-it')], 'same-as cannot link application to organization-unit'),
                               ([('migrates-to', 'store:brick/ordr', 'web-product:brick/ordr')], 'migrates-to cannot link'),
                               ([('same-as', 'local:app-oms', 'group:app-oms'), ('same-as', 'group:app-oms', 'local:app-oms')], 'duplicate same-as'),
                               ([('migrates-to', 'local:app-oms', 'group:app-oms'), ('migrates-to', 'group:app-oms', 'local:app-oms')], 'migrate to each other'),
                               ([('same-as', 'local:app-oms', 'group:app-oms'), ('uses', 'local:app-oms', 'group:app-oms')], 'cannot be both')):
            with self.subTest(message):
                self.view_links(*links)
                self.assertIn(message, self.launch('validate', 'shop').stderr)

    def test_launcher_checks_toolkit_path_and_pin(self):
        self.new()
        self.set_config(revision='0' * 40)
        self.assertIn('requires unified-architecture-factory commit', self.launch('list').stderr)
        self.assertEqual(self.launch('list', UNIFIED_ALLOW_UNPINNED='1').returncode, 0)
        self.set_config(toolkit='../missing')
        self.assertIn('toolkit not found', self.launch('list').stderr)


if __name__ == '__main__':
    unittest.main()
