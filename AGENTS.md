# Unified architecture toolkit

Reusable generator and templates for unified architectures. Real ones live in
**unified-architecture-examples** or another data project, never here.

- `unified.py`: the public CLI. It works on the current directory, `--project`, or `UNIFIED_PROJECT`
  (set by the launcher). Never infer the data project from the toolkit's location.
- `_wiring/unified_model.py`: loads a unified architecture, validates references and runs the checks.
- `_templates/`: page templates. `frame.html` renders every `views/<id>/` page: the shared nav over the sibling site in an iframe.
- `project-template/`: launcher, agent instructions and `.gitignore` for data projects.
- `tests/`: CLI tests.

Use the Python standard library only. Generated pages must work as static HTML. The
views are read, never written.

There can be several views of each type, or none of one type. Identify items by their full
reference (`<view>:...`), never by a bare ID.

After changes run `python3 -m unittest discover -s tests -v`, then rebuild
unified-architecture-examples with `UNIFIED_ALLOW_UNPINNED=1`, inspect the diff in `docs/`,
and load every page (home, each view, links, evidence) in a headless browser
to check for script errors.
