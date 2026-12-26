# Unified architecture toolkit

Reusable generator and templates for unified architectures. Real atlases live in
**unified-architecture-examples** or another data project, never here.

- `unified.py`: the public CLI. It works on the current directory, `--project`, or `UNIFIED_PROJECT`
  (set by the launcher). Never infer the data project from the toolkit's location.
- `_wiring/atlas_model.py`: loads an atlas, validates references and runs the checks.
- `_templates/`: page templates. `frame.html` renders both `product/` and `portfolio/`: the atlas nav over the sibling site in an iframe.
- `project-template/`: launcher, agent instructions and `.gitignore` for data projects.
- `tests/`: CLI tests.

Use the Python standard library only. Generated pages must work as static HTML. The
product and portfolio views are read, never written.

After changes run `python3 -m unittest discover -s tests -v`, then rebuild
unified-architecture-examples with `UNIFIED_ALLOW_UNPINNED=1`, inspect the diff in `docs/`,
and load the five pages (home, product, portfolio, links, evidence) in a headless browser
to check for script errors.
