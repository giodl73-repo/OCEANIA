# Seafloor and depth roadmap

**Status:** Reviewed plan for an OSW atlas working slice, 2026-12-27. See the [eight-role review](../signals/roles/check/seafloor-and-depth-roadmap-roles-check-2026-12-27.md).

## 1. Product decision

Add **Seafloor** as a named atlas map layer. Start with one Japan Trench journey that takes a reader from the regional map to a cross-trench seabed profile, to the source behind a selected depth. Make **Depth evidence** a way to find and compare typed evidence across journeys and existing records. The map, profile, table, and evidence link should all answer the same question: “How deep is it here, and how do we know?”

In Ocean States of the World (OSW), currents and eddies describe moving water, and ocean states organize evidence about the water occupying a region and depth. Seafloor supplies the lower boundary and geographic context for each. Keep the existing routes into currents, eddies, and ocean states. A regional journey can connect all four with labels that say exactly what each view shows. The source of record for the existing vocabulary is the [classification guide](../guides/CLASSIFICATION.md).

| Object | What it describes | First use |
| --- | --- | --- |
| Named undersea feature | A published name, feature class, and geographic reference | Japan Trench locator |
| Seabed grid | Estimated elevation at a grid cell, with a separate source classification where available | Regional map and along-line profile |
| Reported site depth | A source-reported water depth with site or hole coordinates, terminology, and method where documented | Expedition 386 site context |
| Water-column evidence | A variable, sampled depth or interval, observation or model, geometry, and time | Nearby Kuroshio Extension velocity sections |
| Geographic gate | A defined section through which an identified quantity can be measured or estimated | Later Drake Passage transport slice |

Start with geographies that teach distinct relationships. Japan Trench introduces seafloor shape and how it is known. Cape Hatteras is a candidate to test a shelf and slope and a current that changes its relationship to the margin. Drake Passage introduces transport through a defined gate. Ridges, sills, canyons, seamounts, and abyssal plains become browseable as evidence is admitted for each class. The [seafloor guide](../guides/08-SEAFLOOR-COASTS-AND-TOPOGRAPHIC-STEERING.md) already establishes the geographic vocabulary.

## 2. Japan Trench pilot

### Reader journey

1. Open the regional map from **Seafloor**. Locate and name the Japan Trench, see the source and date of the grid, and locate the two ends of the cross-trench line. Make the locator, line, and any expedition site marks visually distinct. A gazetteer locator establishes a named reference location or source geometry. Any displayed footprint needs separately sourced, typed geometry.
2. Open the seabed profile. Show horizontal distance in kilometres from the labeled start, a positive-down depth axis in metres, the line orientation, and the stated vertical exaggeration if one is used. Mark unavailable cells and land explicitly. Give the reader enough regional relief to see both flanks and the trough.
3. Select a station from the map, profile, or table and land on the same evidence address. Show the requested station location, the source cell centre if distinct, depth or signed elevation with its reference and precision, the grid release, and the provider's source type. The deepest sampled grid cell gets a label that scopes it to this cut and names the release. Show equal minima as ties where present.
4. Inspect a dated IODP site if a source record passes admission. Show its coordinates, reported water depth, source terminology, site or hole identity, and source location. Show its distance to the line before any side-by-side reading. Keep source-provided datum and method visible, including documented gaps. The map never snaps a site to a convenient grid cell or places it on the profile as though it lies on the cut.
5. Follow a regional context link to the [existing Kuroshio Extension sections](../almanac/kuroshio-extension-section.html). The section title, longitude, date, variable, and model sampling extent travel with the link. The current page uses selected HYCOM east–west velocity cuts with samples to 5,000 m. The trench profile and each model section keep their own line, depth semantics, and temporal support. A shared section or inference about topographic steering requires a new study and its own evidence.
6. Reopen the evidence from a stable URL and download a small table with units and provenance. Provide the same selection, evidence link, and a concise profile summary through the keyboard and the readable table.

Build the hero map from the pinned regional bathymetry using shaded relief and a restrained, ordered depth ramp. Give Japan's coastline, the trench label, and the cut enough contrast to establish orientation. Keep the relief derivative and the data used for picks traceable to their source and processing steps. Cropping, shading, and resampling belong in the rendering metadata, while numerical readouts resolve to retained native cells. Use a separately labeled source-type view or toggle for coverage inspection. Let the profile carry the quantitative story at narrow widths, with the map available to orient it.

### Sources and their responsibilities

| Source | What to pin | What the pilot uses it for |
| --- | --- | --- |
| [IHO–IOC GEBCO Gazetteer of Undersea Feature Names](https://www.gebco.net/data-products/undersea-feature-names) | Exact Japan Trench record ID, name, feature class, retained geometry, retrieval date and source bytes or fingerprint | Name, identity, and locator geometry. Resolve the official record before choosing what to draw. |
| [GEBCO 2026 Grid and Type Identifier grid](https://www.gebco.net/data-products-gridded-bathymetry-data/gebco2026-grid) | Paired release, exact window, coordinate axes, registration, variable names, fill conventions, timestamp and checksums | The signed-elevation grid and provider data-type codes sampled at the same native cell. The provider documents a 15-arc-second, cell-centred grid and vertical reference caveats. |
| [IODP Expedition 386 Basin S2 chapter](https://publications.iodp.org/proceedings/386/104/386_104.html), [methods](https://publications.iodp.org/proceedings/386/102/386_102.html), and [expedition summary](https://publications.iodp.org/proceedings/386/101/386_101.html) | Exact table or section, site or hole, coordinates, units, datum and depth method when stated, date, and persistent source reference | Candidate site evidence near Sites M0092 and M0095. Verify the exact record before quoting a depth. Carry unresolved provenance or datum as explicit unknowns. |
| [Kuroshio section protocol](zonal-current-velocity-curtains-protocol-v1.md) and its local source receipts | Product and version, line, variable, model timestamp, vertical sampling and mask | Regional water-column context with independently addressable evidence. |

Reuse the existing [GEBCO source receipt pattern](../research/longhurst-2007-gebco-2026-source-receipt.json) and [third-party notice](../THIRD-PARTY-NOTICES.md#gebco-2026). Keep grid source type separate from uncertainty. The Type Identifier tells the reader what kind of input contributed at a cell. It supplies neither a numerical error estimate nor an independent sounding. A reported expedition depth is an independently published reference. Calling it independent evidence for grid accuracy requires tracing the grid inputs and the site's measurement lineage.

### Freeze the line and sampling rule first

- Use Basin S2 as the candidate window. Choose a single cross-trench line from named geographic and coverage criteria that capture both flanks and the trough. Record the selection rationale, start/end coordinates and order, and the regional extent in a receipt before deriving any profile statistics. Give any later alternative line a new ID and its own rationale.
- Begin with a WGS84 geodesic in along-line distance and stations spaced at most 250 m, including both endpoints. This is a proposed project spacing. Evaluate it against the native cells encountered and record the actual rule before extraction. Use the nearest grid cell centre with a deterministic tie rule in a declared coordinate/index order. Check that the elevation and TID arrays align before joining them by native cell identity.
- Keep the requested station coordinate and native cell centre, indices, signed elevation, raw TID code, release, and station distance. Adjacent stations can share a native cell. Report station and distinct-cell counts separately. Derive the profile statistic from the distinct valid seabed cells along the frozen cut. Retain both source values and display-unit transformations. Record a single command and pinned environment that reproduce the derived files from the retained source bytes. Refreshing source data creates a new receipt and runs outside the default offline checks.
- Preserve fill, outside-window, unknown type, missing type, and non-seabed states with explicit reasons. Validate the sign convention and source semantics before classifying shoreline cells. Leave visible breaks where valid profile evidence is absent. A derived relief or slope needs its own method, spatial support, and precision and can follow the first pilot.
- Cite the exact profile rule in its table and endpoint link. The pilot's depth claims stay at line scale. A trench-wide maximum needs an admitted feature footprint, completeness criteria, and a separately reviewed operator.

## 3. What “depth” means in OSW

The depth index should group evidence by quantity and source support. A value of 5,000 m can mean a model's sampling extent on a section. A displayed seabed depth needs a seabed grid cell or a documented site record. Spell out the distinction wherever both appear in the same journey.

| Evidence kind | What gets displayed | Required distinguishing fields |
| --- | --- | --- |
| Grid seabed depth | Depth derived from signed cell elevation at a named position | Grid release, cell, datum or source caveat, source-type code, sample rule |
| Deepest sampled grid cell on a cut | A statistic with cut name, grid version, ties and coverage | Transect ID, eligible and valid cell counts, sampling operator, selector |
| Reported site water depth | The provider's value and wording | Site or hole ID, coordinate, method, date or citation, vertical reference if stated |
| Current core depth | Location of a selected velocity feature | Velocity component, direction, core definition, data and time window, resolution |
| Threshold crossing depth | Defined boundary or interval with open-ended and ambiguous cases | Variable and threshold, interpolation rule, multiple crossing policy, censoring and mask |
| Sampling limit | Deepest examined or available value on the named slice | Section or sample, time, product, support, limit reason |
| Pressure or depth band | Native pressure or the named interval used to group evidence | Native unit, conversion method and reference if used, band vocabulary and bounds |

Start from the [column address specification](../guides/15-OCEAN-COLUMN-ADDRESS.md) and [machine-readable vocabulary](../research/ocean-column-address-v1.json). Keep existing references resolvable. Reuse their depth bands where the source supports them. Add typed views through the existing evidence contracts before introducing a new store or public schema. The first depth-index view should cover a small explicit sample of existing references and the new pilot, with legacy or unclassified records still accessible under their current terms.

Every admitted record should expose an ID, evidence kind, subject, spatial address and support, temporal support or explicit absence, vertical quantity and reference, source and release, selection method, and coverage or quality caveats. Facet the index by kind, geography, source, and date or support as available. Compare like kinds on compatible spatial supports and vertical references. Show documented unknowns in detail views and preserve source precision. A numerical comparison between a site and a grid cell also needs a declared distance rule and a datum and method check.

## 4. Delivery sequence and ownership

| Stage | Deliverable | Lead and check | Exit condition |
| --- | --- | --- | --- |
| A. Admit sources and freeze cut | One Japan Trench receipt, official feature record, pinned paired bathymetry window, exact transect or documented block, and a disposition for the Basin S2 site candidates | SOUNDER and KEEL, with CURRENT checking claims | Fixed inputs, checksums, coverage and datum notes, and a line selected before calling a depth statistic. |
| B. Ship a working journey | Small derived profile file, map and profile with matching selection, table, evidence links, and a regional link to Kuroshio | CHART and HARBOR, with BEACON checking route and comprehension | A reader can answer the pilot question, inspect the underlying grid evidence, and navigate the same journey without a pointer or colour cue. |
| C. Pilot the depth index | Read-only depth evidence view with a narrow set of typed Japan Trench and existing entries and compatibility checks | KEEL and SOUNDER, with HARBOR checking navigation | Evidence kinds and addresses remain stable and can be traced to their existing or new sources. Unclassified records remain reachable. |
| D. Test generality | Review Cape Hatteras shelf/slope as the first transfer candidate and document whether the same contract fits | CURRENT and CHART, with SOUNDER checking evidence | A second accepted feature class or a recorded reason to choose a different benchmark. A shelf-break rule, if used, has its own operator and sensitivity checks. |
| E. Add one geographic gate | Drake Passage journey with a declared cross-section and separable bathymetry, flow, volume transport, and heat transport evidence | CURRENT and SOUNDER, with KEEL checking the operator | Start from the [existing Drake ORAS5 field receipt](../research/osw-m3-oras5-drake-section-field-2018.json). Require section geometry, velocity normal to the gate, wet-cell areas, time coverage, sign convention, and source/mask checks. A heat estimate additionally requires the temperature and reference convention and the density and heat-capacity treatment. |
| F. Review edition change | Reader review, regressions, source and content allowlists, payload check, exact candidate revision, and publication decision | LOGBOOK with HARBOR and BEACON, plus evidence sign-off from CURRENT and SOUNDER | Selected public files pass the [publication contract](ocean-motion-atlas-publication.md) and the bundle builder's byte ceiling, or stay in the working edition. |

Start with A and then B. C can start in the working atlas after B proves the evidence address. D follows once there is a stable contract to test. E is a separately gated study and can be scoped alongside D using the existing receipt. F is the publication gate for any slice proposed for the screened edition. Keep both the currently screened edition and the proposed release candidate identifiable by revision.

Put protocols and roadmaps under `plans/`, source-backed evidence and receipts under `research/`, supported public entry points in the atlas or `almanac/`, and role records under `signals/roles/check/`. Use a consistent study ID across builder, receipt, and generated files. Follow existing ownership and data-loading paths. Keep transient downloads and regenerable large sources out of the published bundle. The [research index](../research/README.md), [guides](../guides/), and [main roadmap](ROADMAP.md) are the route back to project context.

## 5. Evidence to accept the pilot

| Gate | Evidence to collect | Failure disposition |
| --- | --- | --- |
| Sources | Exact gazetteer identity, paired window metadata and checksums, data-use acknowledgement, and a disposition for every IODP candidate shown or considered | Block profile admission on feature or paired-grid failure. Leave unavailable site evidence out of the plotted journey and state its status. |
| Reproduction | Two offline builds from pinned inputs produce identical evidence bytes, stable IDs, station and cell counts, and a small raw-to-output audit. Check an endpoint, a valid trench cell, repeated cells, a tied minimum, and any encountered missing or land status. Exercise absent states with fixtures. | Block the journey while reproducibility or data interpretation disagrees. Keep raw inputs and generated outputs distinguishable by path and checksum. |
| Cartography | Name the projection and show scale and grid release near the map. Check the map and profile against the frozen line, including native cell placement and coastline alignment. Test shared selection at endpoints and a middle station, distance and positive-down axes, ordered depth colours, discrete provider source-type labels, land and gaps, site offsets, and handoff to the separately labeled model cuts. | Hold the working feature for changes when a position, source, selected value, or geometry is ambiguous. |
| Accessibility | Keyboard-only and mobile/narrow-width pass. Verify visible focus, labels and units in a screen-reader spot check, reliable contrast, profile parity through table and text, and a usable link and download without hover. Check that selection and missing-data states are distinguished without colour and announced without moving focus. | Require a working equivalent path for each essential task. |
| Addressing | Open a known evidence link in a clean session. Verify refresh, map/profile/table agreement and unknown selection handling. Check that the table and export agree on ID, value and units. | Repair address handling before adding indexed entries or inviting outside readers. |
| Reader comprehension | Observe at least two readers finding the cut, explaining one grid value, separating a reported site depth and model extent, and identifying what the deepest sampled cell describes. Record task outcomes and exact wording that caused errors. | Revise and retest recurring confusion. If a site is unavailable, use a labeled source reference for the distinction task and record the limited scope. |
| Publication | Verify a named candidate revision, public allowlist, derived-file sizes, attributions, lens sign-offs, and a rollback path to the screened build. | Keep the journey in the working edition while any publication condition is open. |

## 6. Next work and deferred decisions

The first implementation ticket is **admit the Japan Trench sources and freeze one cross-trench cut**. Save the official record, pin the paired GEBCO window and its coordinate metadata, and verify the exact Expedition 386 site or hole record if admissible. Review the frozen line and source receipt with SOUNDER, CURRENT, and KEEL before producing a public-facing statistic. Escalate a source, registration, or datum mismatch as a named finding in that receipt.

Decide the visual palette with the actual regional grid and mobile readouts. Decide whether to add slope, a broader route of named features, or a common Kuroshio–trench study after the first reader tasks and a compatibility check in another geography. If the program later explores a boundary analogue beyond Earth, specify the shared property, forcing, vertical coordinate, physical boundaries and observation method. State the limits of the correspondence and identify a measurable outcome that would disprove it before reusing a class or measure. That work has a separate review gate.

## 7. Full-snapshot coverage

The [full inventory](../almanac/seafloor-inventory.html) now covers **5,358 of 5,358 approved records** in the 2026-12-27 census. Every ID has its exact term, locator, any reported dimensions, native grid evidence, a 48 km terrain map and two local sections. The most detailed supported survey is a feature-specific profile for 2,920 IDs, a supplementary mapped profile for 219 and a local terrain window for 2,219. The [coverage table](../almanac/seafloor-inventory.html#inventory-types) separates these outcomes for all 83 terms.

All 244 valid lines and outlines without a supported feature-specific profile received a [supplementary survey](../research/seafloor-gazetteer-v1.md#supplementary-mapped-surveys). For future refinements, prioritise better boundaries, survey tracks or independent soundings where the source cannot establish a named summit, floor or outline. Keep the existing limits visible even when a [local terrain measurement](../research/seafloor-gazetteer-v1.md#local-terrain) succeeds. A nearby high, low or width can describe a different feature.

The mapped Hill batch assessed all 290 valid outlines and delivered 289 paired summit cuts. Lontor Hill has a documented grid coverage limit. [Hill measurement results](../research/seafloor-gazetteer-v1.md#hills)

The seamount locator batch checked 254 records with reported minimum depth and relief. It delivered 104 paired cuts and recorded a coverage limit for the other 150. All 104 new profiles resolve widths on both axes at 500 m below summit. [Seamount measurement results](../research/seafloor-gazetteer-v1.md#seamounts)

The Ridge atlas surveyed all 221 mapped lines, using repeated perpendicular sections. It measured 1,119 supported crest stations across 209 ridges and retained coverage reasons for the other 12 surveyed records. [Ridge measurement results](../research/seafloor-gazetteer-v1.md#ridges)

The Basin atlas surveyed all 73 mapped outlines. It links area-weighted depth bands, median depths, and deep-volume estimates for 72 basins, and records the surface-grid coverage limit for Quar Basin. [Basin measurement results](../research/seafloor-gazetteer-v1.md#basins)

The fracture zone survey measured opposite-side depth differences at all 2,606 sections across 143 mapped traces, with supported local trough widths at 1,052 sections. [Fracture zone measurement results](../research/seafloor-gazetteer-v1.md#fracture-zones)

The mapped Guyot batch delivered paired summit profiles for all 82 valid outlines, including 76 closed summit footprints with separate area measurements for the upper 50 m. [Guyot measurement results](../research/seafloor-gazetteer-v1.md#guyots)

The Bank atlas surveyed all 55 mapped outlines and delivered depth distributions for 53, with estimates of seabed area shallower than 50, 100, and 200 m. Gebe and Saeteok retain documented sampling limits. [Bank measurement results](../research/seafloor-gazetteer-v1.md#banks)

The mapped Knoll batch delivered paired summit cuts for all 102 valid outlines. At 100 m below the summit, 86 have widths on both cuts and 64 have closed upper footprints. [Knoll measurement results](../research/seafloor-gazetteer-v1.md#knolls)

The Valley atlas assessed all 72 records with mapped geometry, including 66 line surveys and nine outline surveys. It links supported floor measurements or depth distributions for 62 distinct valleys. [Valley measurement results](../research/seafloor-gazetteer-v1.md#valleys)

The Escarpment atlas assessed all 54 records with mapped geometry, including 49 line surveys and seven outline surveys. It links supported depth steps or depth distributions for 53 distinct escarpments, with a supported 2 km slope on 979 sections. [Escarpment measurement results](../research/seafloor-gazetteer-v1.md#escarpments)

The Spur atlas assessed all 58 records with mapped geometry, including 34 line surveys and 24 outline surveys. It links supported crest measurements or depth distributions for 57 distinct spurs, including 169 cross-sections with a width 100 m below the crest. [Spur measurement results](../research/seafloor-gazetteer-v1.md#spurs)

The Rise atlas assessed all 48 records with mapped geometry, including 27 line surveys and 21 outline surveys. It links 419 supported central and flank comparisons and equal-area depth maps for every outline. [Rise measurement results](../research/seafloor-gazetteer-v1.md#rises)

The Seamount group atlas assessed all 79 records with mapped geometry, including 39 line surveys and 40 outline surveys. It records multiple resolved highs on 73 cross-sections and maps the extent and connectivity of shallow patches at three depth thresholds. [Seamount group measurement results](../research/seafloor-gazetteer-v1.md#seamount-groups)

The Terrace atlas assessed all 23 records with mapped geometry, including eight line surveys and 15 outline surveys. It records 174 sampled gentle spans, eight of which have resolved bounding slopes, and adds depth and slope maps for all 15 outlines. [Terrace measurement results](../research/seafloor-gazetteer-v1.md#terraces)

The Sea-channel atlas surveyed all 39 mapped lines across both gazetteer spellings. It links supported floors for 35 channels and longitudinal grades for 318 intervals across 29 channels. [Sea-channel measurement results](../research/seafloor-gazetteer-v1.md#sea-channels)

The Channel Atlas assessed all seven mapped lines with the exact term `Channel`. It links 272 supported floors and 226 grades. All 71 records across the three terms now appear in the linked atlases. [Channel measurement results](../research/seafloor-gazetteer-v1.md#channels)

The Plateau atlas surveyed all 17 records with mapped geometry. It links 119 supported cross-sections along six mapped lines and shallow-surface maps for all 11 outlines. [Plateau measurement results](../research/seafloor-gazetteer-v1.md#plateaus)

The Abyssal Plain atlas surveyed all 16 records with mapped geometry, with 54 depth and slope sections across three lines and area-weighted slope distributions for 13 outlines. [Abyssal plain measurement results](../research/seafloor-gazetteer-v1.md#abyssal-plains)

The Reef atlas assessed all 22 records with mapped geometry. It links ten sections at Ashmore Reef, shallow-area estimates for seven outlines, and grid coverage maps for 14 outlines with insufficient native samples. [Reef measurement results](../research/seafloor-gazetteer-v1.md#reefs)

The Reef Group Atlas surveyed all four mapped `Reefs` records. It adds seven cross-sections at Portlock, connected shallow patches at Daiktutu, and native-cell coverage maps at Alamang and Morowali. [Reef group measurement results](../research/seafloor-gazetteer-v1.md#reef-groups)

The Hill Group Atlas surveyed all 53 records with mapped geometry. It links supported cuts or depth distributions for every one, with local relief in 44 outlines and 213 resolved grid-scale highs across 40 hill groups. [Hill group measurement results](../research/seafloor-gazetteer-v1.md#hill-groups)

The Fan Atlas surveyed all 12 records with mapped geometry. It links 90 supported sections and 84 grades along six lines, plus depth and slope maps for all six outlines. [Fan measurement results](../research/seafloor-gazetteer-v1.md#fans)

The Hole Atlas surveyed all nine records with mapped geometry. It links 21 supported floor sections and seven depth maps. Five outlines contain a closed floor patch at one or more measured levels. [Hole measurement results](../research/seafloor-gazetteer-v1.md#holes)

The Caldera Atlas surveyed all eight mapped outlines. It maps floor patches and resolves 20 enclosed depressions across Amami, Apolaki, Kikai, and Monowai. [Caldera measurement results](../research/seafloor-gazetteer-v1.md#calderas)

The Shoal Atlas assessed six mapped outlines across the `Shoal` and `Shoals` terms. It links two depth distributions and four maps that show the native cells behind each coverage limit. At Nachtigaller it measures closed shallow patches at 50 m and 100 m depth. [Shoal measurement results](../research/seafloor-gazetteer-v1.md#shoals)

The Gap Atlas surveyed all 12 mapped records, with 38 supported floor sections, 25 grades, and seven outline depth distributions. Six outlines support routes with a measured limiting depth. [Gap measurement results](../research/seafloor-gazetteer-v1.md#gaps)

The Canyon Group Atlas surveyed all 14 mapped `Canyons` records, with 169 resolved floors across 144 cuts and 11 depth and slope maps. It retains 21 cuts with more than one floor. [Canyon group measurement results](../research/seafloor-gazetteer-v1.md#canyon-groups)

The Shelf Atlas surveyed all nine mapped shelves. It records 97 supported depth sections, 22 shelf slope transitions, and four maps of shallow, gently sloping area. [Shelf measurement results](../research/seafloor-gazetteer-v1.md#shelves)

The Slope Atlas surveyed all seven mapped records. It resolves descent length, depth change, and angle on 50 cross-sections, and maps slope and depth inside five outlines. [Slope measurement results](../research/seafloor-gazetteer-v1.md#slopes)

The Knoll Group Atlas surveyed all 13 mapped `Knolls` records. Its 11 outline maps resolve 38 highs and measure 12 closed summit caps. Its two lines provide nine depth sections and six resolved highs. [Knoll group measurement results](../research/seafloor-gazetteer-v1.md#knoll-groups)

The Seamount Chain Atlas surveyed all 16 mapped chains. It resolves 37 summits along the lines and 29 spacings between them. Seven outline maps show distance and local relief for 47 separated grid highs. [Chain measurement results](../research/seafloor-gazetteer-v1.md#seamount-chains)

The Passage Atlas surveyed all seven mapped passage lines. It links 23 supported floor sections, 10 along-line grades, and seven connected grid routes with limiting depths inside fixed survey corridors. [Passage measurement results](../research/seafloor-gazetteer-v1.md#passages)

The Saddle Atlas surveyed all nine mapped records. It adds nine depth distributions and identifies paired saddle sections at Pūkākī, Seelig, and South Tasman. [Saddle measurement results](../research/seafloor-gazetteer-v1.md#saddles)

The Peak catalog assessed all ten mapped peaks. It adds nine paired summit profiles and seven closed upper footprints, with a documented native-grid coverage limit at Ferraz. [Peak measurement results](../research/seafloor-gazetteer-v1.md#peaks)
