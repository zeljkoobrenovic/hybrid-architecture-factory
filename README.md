# Unified architecture factory

A toolkit for unified architecture: it links customer-centric and
portfolio-centric views of an organisation and checks them against evidence. It holds
the page templates, the generator and the project template. Python 3.10+ standard library only.

| Way of working | Toolkit | Examples |
| --- | --- | --- |
| Customer-centric | `productscape-factory` | `productscape-examples` |
| Portfolio-centric | `ea-factory` | `ea-examples` |
| Unified | `unified-architecture-factory` | `unified-architecture-examples` |

The first two work on their own and know nothing about this one.

## What it shows

A unified architecture has **two or more views, in any mix**: several productscapes, several
portfolio views, or only one type.

| Part | Centred on | Where it comes from |
| --- | --- | --- |
| **Productscapes** | customers, products and the product bricks they are built from | Productscape domains |
| **Portfolio views** | capabilities, the application portfolio, standards, roadmap and governance | ea-factory architectures |
| **Links** | how products and bricks map onto applications, and so onto the capabilities those support, data assets onto data entities, customers onto stakeholders; and how two views of the same type connect | authored in `links.json` |
| **Evidence** | what is observed (cost, code activity, incidents, licences, head count), and where it contradicts a view | collected outside, stored in `evidence/` |

Add a productscape per product domain with its own customers and teams. Add a portfolio view
only where governance is separate, with its own owner and decision rights (a group and a
subsidiary, a merger, autonomous regions); not per department, and not for current and target
states, which plateaus already cover.

The views stay independent: each has its own project, toolkit and site, and does not know it is
part of a unified architecture. The generated site has a home page, a page per view
(`views/<view-id>/`), and the Links and Evidence pages. A view page shows the sibling site in a
frame under the shared nav, and the hash names the site page, for example
`views/bux-portfolio/index.html#elements/app-oms.html`. "Open on its own" leaves the frame.

## Create a unified architecture

Build the views in their own projects first. Then, from this toolkit:

```sh
python3 unified.py new my-org --project ../my-unified-architecture \
  --product shop=../my-landscape:retail/webshop \
  --product stores=../my-landscape:retail/stores \
  --portfolio group=../my-ea:retail/group
cd ../my-unified-architecture
python3 unified.py validate my-org
python3 unified.py build my-org
python3 -m http.server 8000 --directory ..
```

A view is `[view-id=]project:group/id`, with the project path relative to the data project.
Without a view ID it is named `<id>-product` or `<id>-portfolio`. `new` creates the project files
if they are missing, and empty links and evidence. It never invents links. `validate` lists the
product bricks still to be linked.

| Command | Purpose |
| --- | --- |
| `new ID --product VIEW ... --portfolio VIEW ...` | Create a scaffold with two or more views; refuses existing IDs |
| `list` | List the project's unified architectures |
| `info` | Show the toolkit, project and toolkit commit |
| `validate [ID ...] [--strict]` | Check links and evidence; `--strict` treats warnings as errors |
| `build [ID ...]` | Generate `docs/` |
| `pin` | Record the checked-out toolkit commit in `unified.json` |

`unified.json` holds the toolkit path and the pinned commit. The launcher refuses a
different commit. `UNIFIED_HOME` overrides the path, and `UNIFIED_ALLOW_UNPINNED=1` skips
the check during toolkit development.

## Source files

```text
_config/unified-architectures/<id>/
  architecture.json  name, title, description, disclaimer and the views
  links.json         brickLinks, productLinks, dataLinks, customerLinks, teamLinks, stressorLinks, outcomeLinks, viewLinks, rules
  evidence/*.json    evidence files
```

`architecture.json` lists the views. `domain` is the Productscape domain path; `architecture` is
the `<group>/<id>` of the EA site:

```json
"views": [
  {"id": "bux-product", "type": "product", "project": "../productscape-examples", "domain": "other/bux"},
  {"id": "bux-portfolio", "type": "portfolio", "project": "../ea-examples", "architecture": "financial-services/bux"}
]
```

Optional view fields:

- `title`: the name in the nav. The default is "Productscape" or "Portfolio view", or the
  source's own name when there are several views of that type.
- `scope`: one sentence on what this view covers, shown on its card.
- `partialLinks`: `true` turns off the warning about this productscape's unlinked bricks.

A productscape is read from the domain's source JSON: products, the bricks that products are
deployed with, customers and data assets. A portfolio view is read from the built EA site's
`repository.js`, the published contract of an ea-factory site.

**References** always name their view, because IDs are unique only within one view:

- `<view>:<product|brick|data|customer|team|stressor>/<id>` for an item of a productscape, such as `bux-product:brick/ordr`;
- `<view>:kpi/<customer-id>/<kpi-id>` for a KPI of a customer, such as `bux-product:kpi/cash/cash-c-09`;
- `<view>:<element-id>` for an element of a portfolio view, such as `bux-portfolio:app-oms`.

**Links** carry a `confidence` (`high`, `medium` or `low`) and an optional `note`:

| List | From | To |
| --- | --- | --- |
| `brickLinks` | `brick` | `applications`, and `capabilities` only as an exception (see below) |
| `productLinks` | `product` | `applications` only for those no brick covers, and `owner` (organization unit) only without a team |
| `dataLinks` | `dataAsset` | `dataEntities` |
| `customerLinks` | `customer` | `stakeholders` |
| `teamLinks` | `team` | `units` (organization units) |
| `stressorLinks` | `stressor` | `risks` |
| `outcomeLinks` | `kpi` | `objectives` |

```json
{"brick": "odido-product:brick/bill",
 "applications": ["odido-portfolio:app-billing"], "confidence": "medium",
 "note": "The Tele2 base is billed from Tele2 BSS until Transition 1."}
```

**Capabilities are derived.** A portfolio view already says which capabilities each application
supports, so a brick delivers the capabilities of its applications. Name `capabilities` in a link
only when that is wrong; they then replace the derived ones of the same portfolio view:

- to narrow them, when the application does more than the brick (an order system supports nine
  capabilities, the ordering brick delivers one);
- to claim one that none of the link's applications supports. The Evidence page reports it, because
  the views disagree: correct the portfolio view, or link the application that does support it.

`validate` warns when the named capabilities are the same as the derived ones.

**A product's applications are derived too.** A product runs on the applications behind its bricks.
Name `applications` in a product link only for those the product uses directly and none of its bricks
covers, such as an app or a portal; `validate` warns about the others. The Links page shows the
applications that the fewest products share first. For cost it shows two figures per product: the cost of
applications it uses alone, and an even share, which splits each application equally between the products
that run on it. The even shares add up to the cost of all applications behind products; they are a convention, not measured use.

**Owners and dates.** A productscape can name the team that owns a product or brick, and when it is
available (`availableFrom`, `availableUntil`). Link each team to its organization unit once; the owners of
products and bricks follow. The dates are checked against the plateaus in which the applications behind a
brick arrive and retire.

**Stress test.** The Stress test page follows what breaks through the links, both ways:

- *Scenarios* are the stressors of a productscape (`residuality.json`). The productscape site does not show
  them; this page is where they appear, and links to a scenario open it here. From the bricks a scenario hits
  follow the products and customers, the applications, their owners and the open work that changes them.
- *What if it fails?* takes an application, a technology or an outside vendor down and shows which
  bricks stop or lose a part, and which products and customers notice. It includes applications of
  other views that use it. It knows nothing about standby systems, workarounds or interfaces.
- *Risks* are those of the portfolio views, beside the scenarios that test them.

Only `stressorLinks` is authored: join a scenario to a risk when both describe the same event. The page
suggests risks on the same systems. Scenarios carry no probability; likelihood and impact stay with the
risk. The Evidence page reports a scenario nobody is working on, a scenario called solved while its risk is
open, and a high risk (likelihood × impact of at least the rule `highRisk`, 12 by default) that no scenario reaches.

```json
{"stressor": "bux-product:stressor/account-takeover", "risks": ["bux-portfolio:risk-ato-fraud"], "confidence": "high"}
```

**Outcome links** join a customer's KPI to the objectives that should improve it. That is all you
author: the work packages behind an objective, the applications they change and whether the customer's
products run on those are derived. Link the most specific KPI that fits; the pyramid shows what it is
part of. Leave out objectives that no customer would notice; the Links page lists them.

```json
{"kpi": "bux-product:kpi/cash/cash-c-09", "objectives": ["bux-portfolio:obj-withdrawal"], "confidence": "high"}
```

One link may point into several portfolio views. A brick may have several links, for example
with a different confidence per portfolio; the other lists take one link per item.

**Links between views of the same type** go in `viewLinks`, with `type`, `from`, `to`, and
optionally `confidence` and `note`. Both ends are in different views.

| `type` | Links | Meaning |
| --- | --- | --- |
| `same-as` | two items of the same kind | One real thing, modelled in both views |
| `uses` | a product or brick to a product, brick or data asset; an application to an application or technology | `from` depends on something the other view owns |
| `migrates-to` | an application to an application; a technology to a technology | `from` is replaced by `to` in the other portfolio |

```json
{"type": "same-as", "from": "subsidiary:app-ciam", "to": "group:app-ciam",
 "note": "The subsidiary uses the group platform."}
```

`same-as` works across more than two views, but never makes two items of one view the same.
Evidence on `same-as` applications is pooled: each record counts once, and both items show the
total. A brick that is the same as a linked brick counts as linked. Keep `viewLinks` sparse:
add one where it answers a question, not for every similar name.

**Evidence** uses the Productscape evidence fragment format
(`{config, fragments: [{id, type, title, description, facts, links, tags}]}`), with
two additions:

- `subjects` lists references to what a fragment is about.
- Facts can have a `key`. The checks read `monthlyCost`, `annualCost`, `costTrend3m`,
  `commits90d`, `team` (a reference to an organization unit), `p1Incidents90d`, `seats`, `activeUsers90d` and `headcount`.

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
| No observed footprint | A live application has no evidence at all, in a portfolio view that has some |
| Product and portfolio views disagree | A brick the productscape invests in runs only on tolerate or eliminate applications, or runs partly on applications being eliminated |
| Views rate the same item differently | One view marks a `same-as` item as leaving (migrate, eliminate, containment, retired, sunset, divest) and another does not |
| Depends on something being retired | An item `uses` something its own view rates as leaving |
| Migration does not add up | The target of `migrates-to` is itself leaving, or the item that migrates is still rated invest or tolerate |
| Dates do not fit | An application outlives something it `uses`, uses something that arrives later, or retires before the target of its `migrates-to` arrives. A product or brick is available before any application behind it arrives, or outlives all of them. Dates of applications come from the plateaus in `introducedIn` and `retiredIn`, so they are only as precise as the plateaus |
| Cost may be counted twice | Separate cost records point at the two sides of a `same-as` link, such as a platform and its recharge |
| Capability without support | A link names a capability that none of its applications supports in the portfolio view |
| Customer outcomes at risk | Every work package behind an objective ends after its due date, or the work changes no application that the customer's products run on |
| Links to review | A link has low confidence |

Records that point at nothing are listed as unmapped.

## Validation

`validate` reports these as errors:

- fewer than two views, duplicate view IDs, or the same source used twice;
- references without a known view, to unknown items, or to items of the wrong type;
- view links inside one view, between views of different types, or that contradict each other;
- unknown fields in links, and duplicate evidence IDs.

It gives one warning per productscape that lists the bricks with no link, and one per link that
names capabilities or applications it does not need to. `--strict` treats
warnings as errors.

## Verify the toolkit

```sh
python3 -m unittest discover -s tests -v
```
