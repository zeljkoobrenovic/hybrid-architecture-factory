# Unified architecture data project

This project owns `_config/unified-architectures/<id>/` and the generated `docs/`. A unified
architecture joins two or more views, each a product view (a Productscape domain) or a
portfolio view (an ea-factory architecture), and adds links and evidence.

The templates and generator belong to the separate **unified-architecture-factory**
toolkit; `python3 unified.py info` locates it. `unified.json` records its path and pinned
commit. After updating the toolkit checkout, run `python3 unified.py pin`.

The views are read, never written. Edit them in the projects named in `architecture.json`,
and rebuild an EA site before this project, which reads its `repository.js`.

Edit only these files:
- `_config/unified-architectures/<id>/architecture.json`
- `_config/unified-architectures/<id>/links.json`
- `_config/unified-architectures/<id>/evidence/*.json`

Every reference in links and evidence starts with a view ID from `architecture.json`:
- `<view>:<id>` for an element of a portfolio view;
- `<view>:<product|brick|data|customer|team|stressor>/<id>` for an item of a product view.

Links are judgments: give each a confidence. Keep people data aggregated to organization units.

After changes, run:

```sh
python3 unified.py validate --all --strict
python3 unified.py build --all
```
