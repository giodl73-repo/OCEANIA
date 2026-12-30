# OCEANIA · An atlas of the world ocean

**OCEANIA** is a research atlas of the world ocean, from currents,
eddies and fronts to the named features of the seafloor. Explore where water
moves, how heat crosses ocean boundaries and what lies beneath a route.

OCEANIA was originally published as **Ocean States of the World (OSW)**.
Existing OSW data identifiers and OCEANLINES observation interfaces retain their names.

[![validate](https://github.com/giodl73-repo/OCEANIA/actions/workflows/validate.yml/badge.svg)](https://github.com/giodl73-repo/OCEANIA/actions/workflows/validate.yml)

## Enter OCEANIA

**[Open the OCEANIA site](https://giodl73-repo.github.io/OCEANIA/)** for the
working atlas. This repository also includes the full seafloor
collection, the larger eddy register and regional studies. To run it locally,
start `python -m http.server 8000 --bind 127.0.0.1` from the repository root.
Open the [local seafloor map](http://127.0.0.1:8000/almanac/seafloor-inventory.html?map=world&feature=1463#inventory-world)
or [local ocean atlas](http://127.0.0.1:8000/atlas/).

| Explore the ocean | Follow heat | Inspect evidence |
|---|---|---|
| **[Open the interactive atlas →](atlas/)**<br>Explore 56 ocean states, 36 shaped features, and the Atlas 10 depth ladder. | **[Follow one warm event →](event/)**<br>Follow a marine heatwave through five evidence screens. | **[Open the Exchange Observatory →](exchange/)**<br>Inspect state contents, exchange, stability and evidence across 128 borders. |

[Open the full annotated map](figures/osw-fluid-geography.svg) ·
[Browse the ocean motion almanac](almanac/) ·
[Compare ocean-first projections](projections/)

## What the working atlas covers

| Collection | What you can explore | Start here |
|---|---|---|
| **Currents** | 111 current identities with length estimates. 94 have direct width references. Explore routes, seasons, and depth evidence with the measurement definition attached. | [Lengths](almanac/lengths.html) · [Widths](almanac/widths.html) · [Seasons](almanac/seasons.html) · [Evidence query](almanac/query.html) |
| **Eddies** | 136 research entries comprising 112 individual source records, 20 recurring regions and 4 families. The 468 evidence records cover size, duration, recurrence, structure and motion. | [Eddy measurements](almanac/eddies.html) · [Source register](research/eddy-measurement-register-v1.json) |
| **Fronts and water columns** | Locate the Gulf Stream front on a dated map, inspect observed Antilles sections or compare modelled velocities across the Kuroshio Extension. | [Gulf Stream front](almanac/index.html#motion-map-section) · [Antilles](almanac/antilles-sections.html) · [Kuroshio Extension](almanac/kuroshio-extension-section.html) |
| **Seafloor** | 5,358 approved records across 83 source terms. Every ID has a local relief map, two sections and source evidence. | [World map](almanac/seafloor-inventory.html?map=world#inventory-world) · [All 83 terms](almanac/README.md#seafloor-coverage-by-term) |
| **Ocean geography and exchange** | Locate a water column in one of 56 Longhurst provinces. Compare gyres, water masses, gates and upwelling zones. Explore the evidence for exchange across 128 borders, including a 48-record gateway audit. | [Water column](column/) · [Exchange Observatory](exchange/) · [Gateway audit](research/seafloor-gazetteer-v1.md#gateway-audit) |
| **Concepts and processes** | The field guide explains how to identify ocean objects. Its registry covers 116 terms across 13 types and links them through 112 relationships. | [Field guide](guides/) · [Object registry](research/ocean-object-classification.csv) · [Relationships](research/ocean-object-relations.csv) |

## Inside the seafloor collection

The [physical ocean coverage guide](research/README.md#physical-ocean-coverage) tracks the remaining evidence gaps for currents, eddies, water columns and gateways.

The [27 December 2026 GEBCO snapshot](research/seafloor-gazetteer-v1.md#complete-inventory)
counts each approved ID once. The examples below use exact source terms.
Singular and plural terms such as `Seamount` and `Seamounts` have separate counts.

| Look for | Selected GEBCO terms and record counts | What to inspect |
|---|---|---|
| Highs and chains | Seamount (1,546) · Hill (335) · Guyot (203) · Knoll (196) · Seamount Chain (16) | [Width and footprint of a local high](almanac/seafloor-inventory.html?feature=378&through=extremum&offset=500#local-terrain) |
| Deep and incised terrain | Canyon (451) · Trough (146) · Trench (39) · Deep (23) | [Japan Trench floor and flanks](almanac/seafloor.html?trench=1463#trench-profile) |
| Long features and broad regions | Ridge (400) · Basin (277) · Fracture Zone (157) · Abyssal Plain (52) | [Ridge sections](almanac/ridges.html) · [Basin depth distributions](almanac/basins.html) |
| Shallow features | Bank (417) · Reef (73) · Shoal (22) · Shelf (18) | [Widths at a fixed depth](almanac/seafloor-inventory.html?feature=59&depth=100#local-terrain) |
| Less common names | Tablemount (5) · Mud Volcano (3) · Pingos (3) · Sill (2) | [Name origins and survey credits](almanac/seafloor-inventory.html?coverage=other_terms&feature=3478#inventory-naming) |

**How much is measured?** All 5,358 records have a 48 × 48 km terrain window.
Of these, **2,920** also have a feature-specific profile or distribution and
**219** more have a supplementary mapped profile. The remaining **2,219**
have local terrain only. The local tests resolve [widths on both axes for 2,634 records](almanac/seafloor-inventory.html?coverage=paired)
and [closed footprints for 2,158](almanac/seafloor-inventory.html?coverage=closed).
A nearby high or low can belong to a neighbouring feature.

Use [shared-depth review](almanac/seafloor-inventory.html?coverage=shared_cell) to compare 23 cells shared by 46 named records. Open a section through the marked sample, read its GEBCO source type, or export the terrain grid and check which cells form a closed footprint. The [seafloor evidence guide](research/seafloor-gazetteer-v1.md#source-support-at-measured-highs-and-lows) explains survey support and why a local contour can differ from the mapped extent of a named feature.

Explore [4,084 name origins](almanac/seafloor-inventory.html?field=origin),
download [3,546 reported quantities from 1,852 records](almanac/seafloor-inventory.html?coverage=sizes)
or [check how depth, relief, area and volume are measured](research/seafloor-gazetteer-v1.md#local-terrain).
The [four regional trench additions](research/seafloor-gazetteer-v1.md#regional-trench-additions)
sit outside the approved count.

## Find your way around

| To find | Start here |
|---|---|
| Ocean features, processes, and classification | [Read the field guide](guides/) · [Classification](guides/CLASSIFICATION.md) |
| Maps, named features and measurements | [Ocean motion almanac](almanac/) · [Seafloor inventory](almanac/seafloor-inventory.html) · [Inventory data](almanac/seafloor-inventory.json) |
| Scientific claims, measurements, and data | [Research and evidence](research/README.md) · [Open the research note](research/) · [Check every source](SOURCE-REGISTER.md) |
| Python, Rust, and browser code | [Code map](analysis/) · [Contributing and validation](CONTRIBUTING.md) · [Workbench acceptance replay](ACCEPTANCE.md) |
| Design and measurement protocols | [Plans and roadmap](plans/) |
| Past releases and decisions | [Read the project history](docs/history/) · [Release documentation](docs/releases/) |

Temperature, heat content, anomaly, and transport are different measurements.
The evidence pages identify the depth, time interval, and source behind each claim.

OCEANIA is a working atlas preview. Check the source, date and scope on each view.
[About this build](about.html#status) · [Earlier project notes](research/PROJECT-NOTES.md) · [Citation](CITATION.cff)

## License

The project uses the [MIT License](LICENSE). Scientific data and derived layers
have their own terms. See the [third-party notices](THIRD-PARTY-NOTICES.md).
