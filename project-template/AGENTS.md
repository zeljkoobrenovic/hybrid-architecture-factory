# Unified architecture data project

This project owns `_config/atlases/<id>/` and the generated `docs/`. An atlas joins a
product view (a Productscape domain) and a portfolio view (an ea-factory architecture),
and adds links and evidence.

The templates and generator belong to the separate **unified-architecture-factory**
toolkit; `python3 unified.py info` locates it. `unified.json` records its path and pinned
commit. After updating the toolkit checkout, run `python3 unified.py pin`.

The two views are read, never written. Edit them in the projects named in `atlas.json`,
and rebuild the EA site before the atlas, which reads its `repository.js`.

Edit only these files:
- `_config/atlases/<id>/atlas.json`
- `_config/atlases/<id>/links.json`
- `_config/atlases/<id>/evidence/*.json`

Use namespaced references in evidence subjects:
- `portfolio:<id>` for an element of the EA architecture;
- `product:<product|brick|data|customer>/<id>` for an item of the Productscape domain.

Links are judgments: give each a confidence. Keep people data aggregated to organization units.

After changes, run:

```sh
python3 unified.py validate --all --strict
python3 unified.py build --all
```
