# Contributing

OCEANIA welcomes corrections, source improvements, map concepts, and
reproducible data layers.

Every contribution should preserve these boundaries:

- distinguish temperature, heat content, anomaly, and transport;
- declare depth, time interval, spatial support, and reference state;
- identify each artifact as conceptual, observational, modeled, or quantitative;
- cite the source supporting each scientific claim;
- state what the cited evidence cannot establish;
- keep surface products separate from full-depth inference;
- allow negative, regional, non-transfer, and observationally unresolved results.

Run the complete local checks before proposing a change:

Two graph-extraction checks require checksum-pinned journal originals. They are
excluded from Git and acquired separately with
`python analysis/acquire_local_paper_fixtures.py`. Run this before the local
offline suite. GitHub CI builds the browser engine from the locked Rust
dependencies.

```powershell
cd analysis
python -m unittest discover -p "test_*.py"
Get-ChildItem -Filter "*.py" | ForEach-Object { python -m py_compile $_.FullName }
node --check ..\atlas\app.js
```

If a checked source audit changes, regenerate its affected query and index data
and rebuild the shipped browser engine with the pinned Rust toolchain using the
[query engine build script](analysis/build_rust_query_engine.py). The browser
engine embeds reviewed source text. Run the shipped WASM checks against the
regenerated data and binary together before opening a release PR.

Atlas releases are reviewed through the functional lenses in [`.roles/`](.roles/ROLE.md).
The synthesized review belongs under `signals/roles/check/` and records its
source commit, selected roles, severities, and verdict. These internal lenses
organize quality control; they do not replace external scientific peer review.

SVG figures must contain a `<title>` and `<desc>` accessibility element and
must remain legible at their declared view-box size.
