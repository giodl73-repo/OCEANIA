---
skill: roles-check
topic: seafloor-and-depth-roadmap
date: 2026-12-27
roles_used: [current, sounder, chart, beacon, harbor, keel, logbook, orbit]
p1_count: 0
verdict: APPROVED-WITH-CONDITIONS
source_commit: dd05b387c5d0816950ec3d5ad79d1b50713ab1b0
artifact_sha256: eef72f341345f05fefc5a13d7f15d7c3ff16af3296f6f90ee1ed0111702d92d2
---

# Seafloor and depth roadmap role review

**Artifact:** [Seafloor and depth roadmap](../../../plans/seafloor-and-depth-roadmap.md), a working-tree product and research plan relative to the recorded commit. The hash identifies the exact reviewed Markdown bytes. Scope covers scientific interpretation, source custody, map design, reader comprehension, accessibility, reproducibility, and status and release decisions. The verdict covers the plan and authorizes its first stage. Source admission, working implementation, reader and browser checks, and public release each require their own evidence.

The eight lenses come from the [repository role protocol](../../../.roles/ROLE.md). The sections below cross-reference the numbered roadmap headings. P2 findings describe conditions to carry into implementation or the specified later stage. P3 findings record strengths to preserve or refinements to consider. Each condition is written at the stage that can verify it.

## CURRENT — physical oceanography

Selected because the plan puts seabed geography, current velocity, and future transport evidence in one reader journey.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | The Kuroshio model sections and trench profile have separate lines and physical quantities. Their juxtaposition could imply a common water column or a steering mechanism. | P2 | §2, reader journey | Keep the current cuts as named regional context. Display the longitude, time, component, and extent alongside each handoff. Review any steering inference under a separate co-located study with candidate explanations and controls. |
| 2 | A line minimum supports the deepest sampled cell on the cut. A trench-wide statistic would require documented coverage and a defensible feature extent. | P2 | §2, sampling rule | Freeze the line before profiling. Publish the statistic with its exact cut, release, eligible distinct cells, ties, and gaps. |
| 3 | An instantaneous east–west velocity section offers a useful current example with finite temporal support. | P3 | §§2–3 | Carry the timestamp and component into cards and links. Use an explicitly defined time window for any persistent feature claim. |
| 4 | The Cape Hatteras candidate tests a different feature and current relationship. | P3 | §4 D | Write the shelf/slope classification and the expected spatial correspondence before measuring it. Record a result that could fail the proposed relationship. |
| 5 | Stage E separates wet geometry, normal flow, volume transport, and heat transport. | P3 | §4 E | Carry the sign convention, reference temperature, units, and coverage through to the evidence view when that stage is reviewed. |

## SOUNDER — climate-data stewardship

Selected because the central promise is an identifiable and interpretable source behind every displayed depth.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | Matching elevation and TID release names can still conceal a window, registration, index-order, or coordinate mismatch. | P2 | §2, sources and sampling | Record the exact queries, release, variables, axes, registration, CRS, units, fill metadata, retrieval times, and response hashes. Fail the join if the paired native coordinates disagree. |
| 2 | Provider source type says how a cell is supported. An IODP site may be independent of the product's publication and still share source lineage with the grid. | P2 | §§2–3 | Label TID as provider source type, verify quoted site depth from the exact primary record, and require lineage and vertical-reference checks before proposing a numerical accuracy comparison. |
| 3 | Raw elevation, raw source-type code, and displayed positive-down depth have different roles in the record. | P3 | §2, sampling rule | Keep all three traceable in sample details and the derived table. Record the display transformation and its units. |
| 4 | Land, unknown source type, missing source type, and missing bathymetry communicate different states. | P3 | §§2, 5 | Preserve each source-supported state through extraction, visualization, and export. |
| 5 | The depth index will inherit legacy references with uneven metadata. | P3 | §3 | Begin with an explicit typed subset. Preserve existing addresses and retain an accessible state for unclassified records. |

## CHART — ocean cartography

Selected because the pilot relies on matching orientation and evidence across locator, map, and section.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | A label, gazetteer geometry, transect, and off-line site mark can look like interchangeable boundaries. | P2 | §2, reader journey | Give each geometry its own symbol and legend label. Source any footprint independently. Confirm both line endpoints and an off-line site against the displayed profile and source coordinates. |
| 2 | The reader may interpret vertical exaggeration, map scale, or optional source-type colours as physical relief or quality. | P2 | §§2, 5 | Test distance and positive-down depth axes, projection, scale, any exaggeration, ordered depth colours, and discrete source labels. Check coastal alignment and missing-cell appearance. |
| 3 | Repeated station samples can make the display appear to have more independent spatial support. | P3 | §2, sampling rule | Retain native cell IDs and mark shared-cell selections in evidence details. Show station and cell counts in the method summary. |
| 4 | Profile gaps and shoreline support need deliberate treatment at small scale. | P3 | §§2, 5 | Inspect visible breaks and distinct land styling with narrow viewports and zoom. Keep critical annotations and the scale readable. |
| 5 | The regional model handoff and the selected trench cut serve different navigational functions. | P3 | §2, reader journey | Use the same context label wherever the current-section link appears. Preserve the trench selection when returning from it where existing navigation supports that. |

## BEACON — public-science editing

Selected because the first test of the journey is what a reader understands and can repeat with the evidence beside them.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | “How deep?” can refer to the bottom, a reported water depth, or the depth limit of a model section. | P2 | §§2–3, 5 | Put the quantity name next to every number and test all three in the reader tasks. Keep source, support, and limit close to the value. |
| 2 | A highlighted deepest sample is easy to repeat as a claim about the whole trench. | P2 | §§2, 5 | Use cut-specific text at the highlight, detail card, and shareable link. Have readers state its scope in their own words. |
| 3 | The first screen has a concrete job from feature to profile to evidence. | P3 | §§1–2 | Use that sequence for the primary route and put sampling detail near the selected evidence. |
| 4 | “Type Identifier” and OSW are useful terms with plain-language entry points. | P3 | §§1–3 | Introduce “provider source type” in the site UI and spell out Ocean States of the World on first use. Bring the technical labels into the source detail. |
| 5 | A future transport view could invite confusion between temperature, heat content, and transport. | P3 | §4 E | Define a gate as the named cross-section, then explain how flow through it and the reference convention enter the heat estimate. |

## HARBOR — accessibility

Selected because the pilot promises equivalent access to a location, a value, and its source across interaction modes.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | A text description alone would leave the precise station value and evidence URL in the graphical interaction. | P2 | §§2, 5 | Verify that keyboard and screen-reader users can select a station, read source and units, open the same evidence URL, and reach the export from the table path. |
| 2 | Synced selection, missing values, and errors need to communicate with and without the palette. | P2 | §5 | Verify focus visibility, redundant state cues, chart and table parity, and brief announcements that preserve focus. Test mobile touch, reflow, and zoom. |
| 3 | Bathymetry values and source types call for different visual and text encodings. | P3 | §§2, 5 | Put units in table headings, use explicit state labels, and pair categorical legend colours with symbols or text. |
| 4 | Position and summary are useful even with the graphics collapsed on a narrow screen. | P3 | §§2, 5 | Provide a concise profile summary, including direction and gaps, and check reading and focus order. |
| 5 | The journey can be completed as a series of selections. | P3 | §§2, 5 | Keep animation optional. If added, verify reduced-motion behavior on the same route. |

## KEEL — reproducibility engineering

Selected because the atlas will derive a line profile from two gridded fields and share selections between outputs.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | Nearest-cell ties, repeated cells, fills, and coordinate ordering can silently change the sample or the statistic. | P2 | §§2, 5 | Pin the environment and build command. Validate axes, paired cell IDs, bounds, signs, counts, ties, and missing states with local fixtures and repeat-build checksum comparison. |
| 2 | The map, table, profile, and download can appear correct individually and disagree about the selected station. | P2 | §§2, 5 | Use the existing evidence address as the entry point. Open a link cold, exercise refresh and unknown selections, and compare exact selectors and displayed values across views. |
| 3 | Two distinct operations exist for routine regeneration and provider refresh. | P3 | §2, sampling rule | Keep the default path offline. Treat refreshed source inputs as a newly pinned receipt. |
| 4 | A staged derived file should never appear served while half-written. | P3 | §4 B | Use the project's existing builder and publication conventions to validate outputs before promotion and check repeatability after an interrupted run. |
| 5 | A bounded release favors a lightweight map derivative and table. | P3 | §§4–5 | Measure the pilot against the actual bundle ceiling and capture the byte delta alongside the candidate revision. |

## LOGBOOK — repository stewardship

Selected because the user wants a navigable repository and the atlas has separate working and screened editions.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | Passing the working-journey check grants a different status from passing the public release gate. | P2 | §§4 F, 5 | Record the exact candidate revision, selected source and content files, ownership/sign-off, bytes, attribution and rollback path before scheduling publication. |
| 2 | A cropped grid, generated profile, source receipt, and roadmap are easy to scatter or duplicate. | P2 | §§4, 6 | Keep a consistent study ID and use established directories and indexes. Record one authoritative location per file type and check that raw downloads are outside the selected public files. |
| 3 | The linked plan and this receipt identify the current review boundary. | P3 | §6 | Refresh the review on material plan or scope changes. Attach later evidence to its own stage receipts and revisions. |
| 4 | Links across plans, guidance, and evidence are part of maintainability. | P3 | §4 | Keep a single entry from the plans index and main roadmap. Link the admitted source receipt from the research index when it exists. |
| 5 | Deferred decisions need ownership and a visible trigger. | P3 | §§4, 6 | Track the geography transfer, shared Kuroshio study, and Drake transport on their stage gates. |

## ORBIT — planetary comparison

Selected to define the boundary of any future extension of the project's vertical and boundary vocabulary.

| # | Finding | Severity | Section | Recommendation |
| --- | --- | --- | --- | --- |
| 1 | An Earth seabed depth, a pressure coordinate, and the visible layer of a giant planet refer to different physical surfaces or supports. | P2 | §§3, 6 | Keep the first pilot Earth-specific and retain typed vertical quantities. Require explicit comparands, physical boundaries, and observation support before translating an evidence field. |
| 2 | A future analogy based on matching visual shapes could imply a shared mechanism without a test. | P2 | §6 | Require a separately reviewed hypothesis and a measurable result that would falsify it before reuse of the class or metric. This gate belongs to the future comparison decision. |
| 3 | The trench and Drake stages each establish an Earth-side reference before any analogy is attempted. | P3 | §4 | Carry the forcing, framing, and measured quantity forward if those slices later supply reference cases. |
| 4 | Reference surface and measured vertical quantity are already separate fields in the proposed index. | P3 | §3 | Preserve native units and uncertainty when assessing future comparability. |
| 5 | A future analogy may be useful for one process while other processes fail to transfer. | P3 | §6 | Evaluate one identifiable property at a time. Prefer a physically interpretable budget or scaled relationship when the data support it. |

## Synthesis

- **Roles reviewed:** 8. **P1 blockers:** 0. **P2 conditions:** 16. **P3 notes:** 24.
- **Verdict:** APPROVED-WITH-CONDITIONS at planning scope. The next authorized milestone is Stage A for the Japan Trench. Later stages have dedicated acceptance evidence, including the optional planetary comparison gate.
- **Top finding:** The same number can describe seabed elevation converted to depth, an expedition's reported water depth, or the limit of available model samples. Every displayed number needs its physical quantity, address, source support, and reference attached from the first journey.
- **Cross-role consensus:** CURRENT and SOUNDER require line-scoped, typed claims. CHART, BEACON, and HARBOR need those distinctions in the map, profile, table, and shared URL. KEEL requires an executable check for parity and deterministic regeneration. LOGBOOK requires proof at the candidate revision before any publication.

## Amendments incorporated in the roadmap

1. **Bind the source and line before deriving a depth.** Sections 2 and 5 now require paired native-cell checks, a fixed cut, raw station and cell identity, separate station and distinct-cell counts, explicit gaps, and an offline build from pinned inputs. Stage A provides the first source receipt and exact transect.
2. **Make the types and reader checks part of the pilot.** Sections 2, 3, and 5 label seabed, expedition, and model values by quantity and support. They require a shared selection and a usable table route, distinct states and focus behavior, and observed reader tasks that test the distinction and scope of the deepest sample.
3. **Tie promotion to an explicit edition decision.** Sections 4–6 gate screened publication on a named candidate revision, selected files, byte ceiling, attribution, and rollback evidence. Drift or an incomplete gate keeps the candidate in the working edition. A future planetary comparison needs its own hypothesis and evidence review.
