# OCEANIA workbench acceptance

OCEANIA maintains one ocean atlas with connected atlas, almanac, event, and
research views. This record covers the almanac query journey. The
[review roles](.roles/ROLE.md) govern software and source review, and the
[publication checklist](PUBLICATION-CHECKLIST.md) governs scientific releases.
The evidence follows [CHARTER's workbench contract](https://github.com/giodl73-repo/CHARTER/blob/main/contracts/workbenches.md).

## Query a dated source snapshot

Open the [public query workbench](https://giodl73-repo.github.io/OCEANIA/almanac/query.html).
Open the advanced query and run this request:

```json
{"collection":"objects","record_type":"named_current","evidence":"scoped_width","limit":5}
```

| Requirement | Fixture and steps | Expected outcome | Observed outcome and evidence |
| --- | --- | --- | --- |
| One useful task | At 390 CSS pixels, run the example by keyboard and download JSON. | The dated snapshot returns named currents with scoped-width evidence. The exported result matches the native result. | Found 70 records and requested a page of five. Browser and native results matched. |
| One failure and recovery | Add an unknown field filter such as `{"field":"fake","op":"eq","value":0}`, then restore the original query. | The error disables stale exports. The corrected query restores the original download. | Reported **Unknown field** and disabled the download. Recovery matched the original bytes. |
| Runtime and data identity | Check the served WASM and the downloaded bundle digest against the [manifest](almanac/query-engine.manifest.json). | The executed engine and exported data identifier match the pinned snapshot. | Both matched. |

## Reproduce the native comparison

On Windows, use a fresh checkout with line-ending conversion disabled.
With `core.autocrlf=true`, Git converted a checksum-pinned research JSON
file on checkout, and the native engine correctly rejected its source pin.
The commands below preserve the committed bytes.

    git -c core.autocrlf=false clone https://github.com/giodl73-repo/OCEANIA.git
    cd OCEANIA
    cargo +1.95.0 test --locked --manifest-path rust/osw-query/Cargo.toml
    cargo +1.95.0 run --quiet --locked --manifest-path rust/osw-query/Cargo.toml --bin osw-query-cli -- almanac/query-data.json request.json

Save the example request as `request.json`. Compare the command output with
the `result` field in the browser download.

Tested revision: `cc85a073a7951a4dd5a8cbc64288e9b8b933f6bd`.
Environment: Windows, Rust 1.95.0, Chromium through Playwright.
Reviewer and review date: Automated portfolio verification, 2026-12-15.
WASM SHA-256: `f4b45cdf06796331005378cb6b457398fc6702eb70f5de7d4e3a9f8b07495ad6`.
Query bundle SHA-256: `2b31d58423f639b5bcdbf3a1ce4fb341a8065f38b267cc5fbd2e941ad0051ac4`.
Verified export SHA-256: `4bb65bfed21af0e0dfd05bfbab6cc0728077e4f3a824b574257a096e095ca690`.

Decision and open evidence: The dated query snapshot and browser export passed.
The [source register](SOURCE-REGISTER.md) documents evidence scope and reuse.
CHARTER's 68 VTRACE errors and 16 role advisories remain open for review.
