# Research and evidence

| If you need | Start here |
|---|---|
| What OSW claims and where the claim comes from | [Research note](index.html) · [Claims ledger](claims-ledger.csv) · [Source register](../SOURCE-REGISTER.md) · [BibTeX](REFERENCES.bib) |
| A measurement for a current or eddy | [Global current atlas](../almanac/reference-routes.html#route-atlas) · [Current lengths](../almanac/lengths.html) · [Current widths](../almanac/widths.html) · [Eddy measurements](../almanac/eddies.html) |
| Depth evidence and outstanding gaps | [Coverage dashboard](../almanac/dashboard.html) · [Query workbench](../almanac/query.html) |
| Named seafloor features | [World map](../almanac/seafloor-inventory.html?map=world#inventory-world) · [Counts for all 83 terms](../almanac/README.md#seafloor-coverage-by-term) · [Feature catalogs](../almanac/README.md#seafloor-catalogs) · [Name origins and credits](seafloor-gazetteer-v1.md#name-and-discovery) |
| Seafloor dimensions and depth | [Reported sizes](seafloor-gazetteer-v1.md#reported-dimensions) · [Local terrain and sections](seafloor-gazetteer-v1.md#local-terrain) · [Mapped surveys](seafloor-gazetteer-v1.md#supplementary-mapped-surveys) · [Inventory JSON](../almanac/seafloor-inventory.json) · [Offline checks](seafloor-gazetteer-v1.md#reproduce-the-working-artifact) |
| Seafloor source quality and attribution | [Direct-source coverage at highs, lows and footprints](seafloor-gazetteer-v1.md#source-support-at-measured-highs-and-lows) · [Evidence for all 23 shared-cell pairs](seafloor-gazetteer-v1.md#outline-review-for-the-23-shared-cell-pairs) · [Pair review CSV](source-data/seafloor-gazetteer-v1/shared-extrema-outline-review.csv) |
| Ocean states and feature definitions | [Province directory](longhurst-province-reference.csv) · [Provisional region registry](osw-region-reference.csv) · [Zone catalog](zone-catalog.csv) · [Classification registry](ocean-object-classification.csv) |
| How a result was obtained | [Evidence receipt guide](../guides/14-EVIDENCE-RECEIPTS.md) · [Worked receipts](ocean-object-evidence-receipts.json) · [Measurement protocols](../plans/README.md#measurement-and-evidence) |
| Study write-ups | [Ocean motion, heat budgets, experiments, and predictions](studies/) |

## Physical ocean coverage

See the [100-question physical ocean audit](physical-ocean-question-audit.md) for the simulated panel scores, evidence and remaining gaps.

Start the local-only seafloor follow-up with [51 seamounts selected for summit review](seafloor-gazetteer-v1.md#follow-up-on-records-with-local-terrain-only).

| Collection | Coverage in the working atlas | What needs more evidence |
|---|---|---|
| [Seafloor](seafloor-gazetteer-v1.md#complete-inventory) | All **5,358 named records** across **83 exact terms** have a terrain map and two local sections. **2,920** have feature-specific coverage and **219** have supplementary mapped coverage. | The other **2,219** have local terrain. Named summit, floor and boundary measurements depend on identifiable feature geometry and survey support. |
| [Gateways](seafloor-gazetteer-v1.md#gateway-audit) | All **48** sills, gaps, passages and saddles now have a case note and a map link. **12** have documented exchange. | The other **36** need evidence of flow through the named feature. A section across the full opening is needed where the controlling depth or width is unresolved. |
| [Currents](../almanac/lengths.html) | **111** length estimates and **94** current identities with a direct width reference. | **Eight** entries refer to widths of named members. **Nine** still need scoped width evidence. The [width register](current-width-register-v1.json) records each decision and the measurement’s section, depth and season where available. |
| [Eddies](../almanac/eddies.html) | **136** identities, regions and families with **468** evidence records. **125** entries have their own measurements and **11** link to primary context. | **34** entries lack an attributed size measurement and **35** lack duration evidence. Distinguish track duration, study duration and recurrence when filling these gaps. [Eddy register](eddy-measurement-register-v1.json) |
| Fronts and water columns | A [dated Gulf Stream front](../almanac/index.html#motion-map-section), [observed Antilles sections](../almanac/antilles-sections.html), [Kuroshio Extension model sections](../almanac/kuroshio-extension-section.html) and [Pacific NECC seasonal width candidates](../almanac/necc-section.html). | Each view has its own sampling dates, geometry and method. Pacific NECC width candidates still need scientific review. |

The nine current width gaps are Western and southern Australian boundary flow, the Greenland–Middle Atlantic shelf-current hypothesis, Gulf Stream System, Indian Ocean South Equatorial Countercurrent, Indonesian Throughflow, Norwegian Current, Red Sea saline overflow, South Indian Current and Spitsbergen Atlantic Current. For systems with multiple branches, retain widths by named section and branch. A section width should carry its depth, time and boundary definition.

## Trace a measurement

1. Open its object card or query row and read the definition, place, time, and unit.
2. Follow the source or receipt link for the underlying observation, model, or editorial method. Acquired originals and acquisition records are under [`source-data/`](source-data/).
3. Check the [working atlas status](../about.html#status) before comparing counts or coverage with the working almanac.

Versioned run receipts and runtime snapshots document specific builds. Follow
them from the study or validation record that cites them. The
[project archive](../docs/history/) collects earlier navigation and milestones.
