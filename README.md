# Unified architecture factory

A toolkit for unified architecture: it links a product-centric view and a
portfolio-centric view of one organisation and checks both against evidence. It holds
the page templates, the generator and the project template. Python 3.10+ standard library only.

| Way of working | Toolkit | Examples |
| --- | --- | --- |
| Product-centric | `productscape-factory` | `productscape-examples` |
| Portfolio-centric | `ea-factory` | `ea-examples` |
| Unified | `unified-architecture-factory` | `unified-architecture-examples` |

The first two work on their own and know nothing about this one.

An atlas currently links exactly one product view and one portfolio view.

An organisation atlas shows one organisation through four views:

| View | Centred on | Where it comes from |
| --- | --- | --- |
| **Product view** | customers, products and the product bricks they are built from | a Productscape domain (`productscape-examples`) |
| **Portfolio view** | capabilities, the application portfolio, standards, roadmap and governance | an ea-factory architecture (`ea-examples`) |
| **Links** | how products and bricks map onto capabilities and applications, data assets onto data entities, customers onto stakeholders | authored in the atlas, in `links.json` |
| **Evidence** | what is observed (cost, code activity, incidents, licences, head count), and where it contradicts either view | collected outside, stored in the atlas's `evidence/` |

The product and portfolio views stay independent: each has its own project, toolkit and
site, and neither knows about the atlas. The atlas only reads what they publish, adds the
links and the evidence, and generates one home page plus a page per view. All pages share
the atlas nav at the top. The Product and Portfolio pages (`product/`, `portfolio/`) show the
sibling site underneath that nav in a frame, and the hash names the site page, for example
`portfolio/index.html#elements/app-tmo-bss.html`. Chips on the Links and Evidence pages
link through those frame pages, and "Open on its own" leaves the atlas.

## Create a unified architecture

Build the two views in their own projects first. Then, from this toolkit:

```sh
python3 unified.py new my-org --project ../my-unified-architecture \
  --product-project ../my-landscape --domain my-group/my-domain \
  --portfolio-project ../my-ea --architecture my-group/my-architecture
cd ../my-unified-architecture
python3 unified.py validate my-org
python3 unified.py build my-org
python3 -m http.server 8000 --directory ..
```

`new` creates the project files if they are missing, and an atlas with empty links and
evidence. It never invents links. `validate` lists the product bricks still to be linked.

| Command | Purpose |
| --- | --- |
| `new ID --domain G/ID --architecture G/ID` | Create an atlas scaffold; refuses existing IDs |
| `list` | List the project's atlases |
| `info` | Show the toolkit, project and toolkit commit |
| `validate [ID ...] [--strict]` | Check links and evidence; `--strict` treats warnings as errors |
| `build [ID ...]` | Generate `docs/` |
| `pin` | Record the checked-out toolkit commit in `unified.json` |

`unified.json` holds the toolkit path and the pinned commit. The launcher refuses a
different commit. `UNIFIED_HOME` overrides the path, and `UNIFIED_ALLOW_UNPINNED=1` skips
the check during toolkit development.

## An atlas

```text
_config/atlases/<id>/
  atlas.json        name, description, disclaimer, and where the two views are published
  links.json        brickLinks, productLinks, dataLinks, customerLinks, rules
  evidence/*.json   evidence files
```

`atlas.json` names the views. `project` is relative to the data project. `domain` is the
Productscape domain path; `architecture` is the `<group>/<id>` of the EA site:

```json
"views": {
  "product":   {"project": "../productscape-examples", "domain": "other/odido"},
  "portfolio": {"project": "../ea-examples", "architecture": "telecom/odido"}
}
```

The product view is read from the Productscape domain's source JSON: products, the
bricks that products are deployed with, customers and data assets. The portfolio view is
read from the built EA site's `repository.js`, the published contract of an ea-factory
site.

**Links** carry a `confidence` (`high`, `medium` or `low`) and an optional `note`. Product
links also carry the owning organization unit and a `managementMode` (`product`,
`portfolio` or `saas`):

```json
{"brickId": "bill", "capabilityIds": ["cap-invoicing", "cap-payments"],
 "applicationIds": ["app-billing", "app-payments"], "confidence": "medium",
 "note": "The Tele2 base is billed from Tele2 BSS until Transition 1."}
```

**Evidence** uses the Productscape evidence fragment format
(`{config, fragments: [{id, type, title, description, facts, links, tags}]}`), with
two additions:

- `subjects` says what a fragment is about. Each subject is `portfolio:<element-id>` or
  `product:<product|brick|data|customer>/<id>`.
- Facts can have a `key`. The checks read `monthlyCost`, `annualCost`, `costTrend3m`,
  `commits90d`, `team`, `p1Incidents90d`, `seats`, `activeUsers90d` and `headcount`.

Keep people data aggregated to organization units. Do not store records about
individual people.

## Checks

The Evidence page runs these rules. Thresholds are in `links.json` under `rules`.

| Check | Fires when |
| --- | --- |
| Retiring yet actively developed | An application marked eliminate (or phasing out with a retirement plateau) has many commits |
| Cost rising on retiring systems | Cost grows on an application marked eliminate or migrate |
| Development on containment standards | A repository is active on containment or retired technology |
| Hosting differs from the model | There is public-cloud spend on an application with no public-cloud technology modelled |
| Built by another unit | The committing team is not the owner on record |
| Unhealthy applications | An application has frequent P1 incidents |
| Low licence utilisation | Active users are a small share of licensed seats |
| No observed footprint | A live application has no evidence at all |
| Product and portfolio views disagree | A brick the product view invests in runs only on tolerate or eliminate applications, or runs partly on applications being eliminated |
| Links to review | A link has low confidence |

Records that point at nothing are listed as unmapped.

## Validation

`validate` reports these as errors:

- unknown products, bricks, data assets or customers;
- unknown portfolio elements, or elements of the wrong type;
- malformed subjects;
- duplicate evidence IDs.

It reports a product brick with no link as a warning. `--strict` treats warnings as
errors.

## Verify the toolkit

```sh
python3 -m unittest discover -s tests -v
```
