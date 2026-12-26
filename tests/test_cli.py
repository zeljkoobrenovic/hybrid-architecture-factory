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
        domain = self.root / 'products/_config/product-domains/g/shop'
        write(domain / 'start/config.json', {'name': 'Shop'})
        write(domain / 'product-bricks/product-bricks.json',
              {'rootGroups': [{'name': 'Core', 'bricks': [{'id': 'ordr', 'name': 'Orders'}]}]})
        (self.root / 'products/docs/g/shop').mkdir(parents=True)
        repository = {'metamodel': {'elementTypes': [{'id': 'application', 'name': 'Application'}]},
                      'architecture': {'name': 'Shop EA'},
                      'elements': [{'id': 'app-oms', 'type': 'application', 'name': 'OMS', 'props': {}}]}
        write(self.root / 'ea/docs/g/shop/repository.js', 'window.EA_REPOSITORY = ' + json.dumps(repository) + ';\n')

    def run_cli(self, script, *arguments, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith('UNIFIED_')}
        return subprocess.run([sys.executable, str(script), *arguments], capture_output=True, text=True,
                              env=dict(clean, PYTHONDONTWRITEBYTECODE='1', **env))

    def new(self):
        return self.run_cli(TOOLKIT / 'unified.py', 'new', 'shop', '--project', str(self.project),
                            '--product-project', '../products', '--domain', 'g/shop',
                            '--portfolio-project', '../ea', '--architecture', 'g/shop')

    def launch(self, *arguments, **env):
        return self.run_cli(self.project / 'unified.py', *arguments, **env)

    def set_config(self, **values):
        path = self.project / 'unified.json'
        write(path, dict(json.loads(path.read_text()), **values))

    def test_new_link_validate_build(self):
        created = self.new()
        self.assertEqual(created.returncode, 0, created.stderr)
        self.assertNotEqual(self.new().returncode, 0, 'new must refuse an existing atlas')
        empty = self.launch('validate', 'shop')
        self.assertEqual(empty.returncode, 0, empty.stderr)
        self.assertIn("'ordr' is not linked", empty.stdout)
        self.assertEqual(self.launch('validate', 'shop', '--strict').returncode, 1)
        links = self.project / '_config/atlases/shop/links.json'
        write(links, {'brickLinks': [{'brickId': 'ordr', 'applicationIds': ['app-oms']}]})
        self.assertEqual(self.launch('validate', 'shop', '--strict').returncode, 0)
        built = self.launch('build', 'shop')
        self.assertEqual(built.returncode, 0, built.stderr)
        for page in ('index.html', 'shop/index.html', 'shop/atlas.js', 'shop/product/index.html',
                     'shop/portfolio/index.html', 'shop/links/index.html', 'shop/evidence/index.html'):
            self.assertTrue((self.project / 'docs' / page).is_file(), page)
        write(links, {'brickLinks': [{'brickId': 'ordr', 'applicationIds': ['app-missing']}]})
        self.assertIn('app-missing', self.launch('validate', 'shop').stderr)

    def test_launcher_checks_toolkit_path_and_pin(self):
        self.new()
        self.set_config(revision='0' * 40)
        self.assertIn('requires unified-architecture-factory commit', self.launch('list').stderr)
        self.assertEqual(self.launch('list', UNIFIED_ALLOW_UNPINNED='1').returncode, 0)
        self.set_config(toolkit='../missing')
        self.assertIn('toolkit not found', self.launch('list').stderr)


if __name__ == '__main__':
    unittest.main()
