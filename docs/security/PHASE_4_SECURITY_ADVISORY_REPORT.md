# Phase 4 security advisory report

Date: 2026-12-08. Scope: `uv.lock` (72 registry packages). Evidence: `[V]` queried or observed in this phase, `[S]` upstream text, `[K]` from memory.

Detailed research is in [security-advisory-review.md](security-advisory-review.md). This report records the final state.

## 1. Result

- 17 advisories applied to the original lock: 16 are resolved, 1 (`anyio`) has no fixed release and is a documented exception.
- No critical advisory applied. The one high-severity `pydantic-ai-slim` advisory is resolved; the one high-severity `anyio` advisory remains.
- No affected feature was found in use by lab code (text search, not call-graph analysis).

## 2. Sources, and why more than one is needed

OSV, the GitHub global advisory database, the PyPI `vulnerabilities` field and `pip-audit` reported only **one** of these advisories (OpenTelemetry). The rest appear only in the upstream repository advisories (`https://github.com/<owner>/<repo>/security/advisories/<ID>`) `[V]`. Any future check must include repository advisories.

## 3. Resolved advisories

| Package | Advisory | Severity | Affected | Fixed in | Original | Final |
|---|---|---|---|---|---|---|
| pydantic-ai-slim | GHSA-m5vj-8mcw-82qx | high | 2.0.0b1 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-4cj4-hgwf-4hc4 | medium | 2.0.0b1 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-r879-rxgj-3g75 | medium | 2.0.0b1 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-jp94-mmr3-2pvv | medium | 2.0.0b1 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-484x-x9m4-62cj | medium | 2.46.0 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-7494-925c-rrxv | medium | 2.0.0b1 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-5fj9-5pjw-vpwc | medium | 2.0.0b1 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-5ppx-9jq6-6pmw | low | 2.0.0b1 to 2.65.0 | 2.66.0 | 2.62.0 | 2.74.0 |
| pydantic-ai-slim | GHSA-gm2p-369w-rcgv | low | 2.58.0 to 2.73.0 | 2.74.0 | 2.62.0 | 2.74.0 |
| opentelemetry-api | GHSA-mf5v-w3w3-f6cg | medium | up to 1.45.1 | 1.45.2 | 1.45.1 | 1.45.2 |
| pydantic | GHSA-3r8g-cqwr-jr29 | medium | 2.0 to below 2.14.2 | 2.14.2 | 2.14.1 | 2.14.2 |
| pydantic | GHSA-qpmf-fgh3-ff25 | medium | 2.13.0 to below 2.14.2 | 2.14.2 | 2.14.1 | 2.14.2 |
| httpx2 | GHSA-9333-m6rv-gmq9 | medium | below 2.18.0 | 2.18.0 | 2.16.0 | 2.18.0 |
| httpx2 | GHSA-3w8q-h8jv-vvhw | medium | 2.6.0 to below 2.18.0 | 2.18.0 | 2.16.0 | 2.18.0 |
| httpx2 | GHSA-5r6f-m46c-mphm | low | below 2.18.0 | 2.18.0 | 2.16.0 | 2.18.0 |
| websockets | GHSA-6m5v-9gmr-5665 | medium | below 17.4 | 17.4 | 17.3 | 17.4 |

GHSA-4cj4 was reproduced on 2.62.0 and is covered by a regression test that failed before the upgrade and passes after it `[V]`. The other advisories were not reproduced by the lead; their ranges come from the sources above.

`pydantic`, `httpx2` and `websockets` are transitive. `[tool.uv] constraint-dependencies` in `pyproject.toml` keeps a later re-lock from selecting a vulnerable version. This adds no dependency.

## 4. Remaining: documented exception

**anyio 4.15.1, GHSA-g36m-r6gw-cj73, high, `>=4.5.0, <=4.16.0`, no fixed release** `[V]`.

- Issue: a single `PathLike` command passed to `run_process` or `open_process` runs through the shell `[S]`.
- Why accepted: the lab code calls neither function `[V]` (text search). `pydantic_ai`'s local workspace code calls `open_process` with a string or argument list, and the lab does not use workspaces `[S]` (agent review).
- Condition: do not pass a single `PathLike` command to those functions.
- Follow-up: recheck for a fixed release. Upgrading to 4.16.0 does not help.

## 5. Final scan

Run on the final lock on 2026-12-08 `[V]`:

- OSV: no findings. GitHub global database: no findings. Malware records: none.
- Repository advisories, three range matches in the lab lock:

| Match | Verdict |
|---|---|
| anyio 4.15.1, GHSA-g36m | real, section 4 |
| pydantic-ai-slim 2.74.0, GHSA-2jrp-274c-jhv3 (high) | false match: the repository range is open-ended; the stated fix is 1.56.0 and OSV caps it there |
| certifi 2026.10.23, GHSA-6q48-6c7w-9gw2 (critical) | false match: open-ended range, fixed in 2026.10.18. Do not downgrade below that |

Ranges written as prose cannot be evaluated automatically; the agent review dismissed those by hand (its section 6).

## 6. Simulator environment (not changed)

`.sim/venv-dojo` was out of scope for upgrades. Its one open match is `anyio` 4.16.0 (GHSA-g36m). Its other range matches are open-ended ranges already fixed in the installed versions.

## 7. Limits

- Results hold for the scan date only.
- Vulnerabilities fixed without a published advisory are not covered.
- The 2026-12-07/08 text of `docs/research/AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md` section 8.1 lists only two affected packages; this report supersedes it. That file was not edited.
