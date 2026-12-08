# Security advisory review of the locked dependencies

Agent A, advisory verification. Queries run 2026-12-07 and 2026-12-08 against `uv.lock` (72 registry packages) and `.sim/venv-dojo` (73 installed distributions, read from `dist-info`, not modified). No dependency file or environment in the repository was changed. No model API was called.

Evidence levels: `[V]` fetched from a primary source or observed in this review; `[S]` upstream text, not reproduced; `[K]` from memory.

## 1. Result

- The section 8.1 claims of `docs/research/AI_AGENT_ECOSYSTEM_REUSE_AUDIT.md` are **confirmed**: nine `pydantic-ai-slim` advisories, one `opentelemetry-api` advisory, and GHSA-2jrp as a false match. `[V]`
- Section 8.1 is **incomplete**. Four more locked packages are inside published advisory ranges: `httpx2`, `pydantic`, `websockets`, `anyio` (7 advisories, section 4). `[V]`
- Upgrading only pydantic-ai and OpenTelemetry therefore does **not** leave the lock free of known advisories.
- No lab code was found calling any affected feature. The one near case is GHSA-4cj4 (history reload).
- `anyio` has no fixed release.

## 2. Method and source coverage

| Source | What it returned for the current lock |
|---|---|
| OSV batch API (`api.osv.dev/v1/querybatch`) | only GHSA-mf5v `[V]` |
| GitHub global database (`/advisories?ecosystem=pip&affects=name@version`), plus `type=malware` | only GHSA-mf5v; no malware record `[V]` |
| `uvx pip-audit` on an exported pin list, default (PyPI) and `-s osv` | only CVE-2026-126360 (the same item) `[V]` |
| PyPI JSON `vulnerabilities` field | only GHSA-mf5v; no locked or simulator version is yanked `[V]` |
| Repository advisories (`repos/{owner}/{repo}/security-advisories`) for the GitHub repos named in PyPI metadata plus a fixed framework list, and `pydantic/logfire` | everything in sections 3 and 4 `[V]` |

**Only the repository advisories show most findings.** The nine pydantic-ai records return 404 from both OSV and the global database `[V]`. A scanner built on those two reports `pydantic-ai-slim` 2.62.0 as clean.

Ranges in repository advisories are hand-written. They were evaluated with `packaging`, then each match was checked by hand (section 6). `protobuf` has no GitHub link on PyPI; `protocolbuffers/protobuf` was queried explicitly and no pip range matches 7.36.2. `httpx2-jsfetch` has no repository link and was not queried separately.

## 3. The claimed advisories

### 3.1 pydantic-ai-slim 2.62.0

Source for each: `https://github.com/pydantic/pydantic-ai/security/advisories/<ID>` `[V]`. CVSS is v3.1. All "affected" ranges below are the 2.x range; `pydantic-ai` (meta package) has the same ranges.

| Advisory | CVE | Severity, CVSS | Affected (2.x) | Also affected (1.x) | Fixed | Subject | Lab use |
|---|---|---|---|---|---|---|---|
| GHSA-m5vj-8mcw-82qx | CVE-2026-143795 | high 7.5 | `>=2.0.0b1, <=2.65.0` | `>=1.77.0, <=1.107.9` | 2.66.0 | Local web fetch memory exhaustion on nested JSON | none |
| GHSA-4cj4-hgwf-4hc4 | CVE-2026-133505 | medium 5.9 | `>=2.0.0b1, <=2.65.0` | `>=1.50.0, <=1.107.9` | 2.66.0 | File-shaped tool result rebuilt as a file on history reload | **load path used**, see below |
| GHSA-r879-rxgj-3g75 | CVE-2026-143792 | medium 4.3 | `>=2.0.0b1, <=2.65.0` | `>=1.9.0, <=1.107.9` | 2.66.0 | UI adapters quadratic message load | none |
| GHSA-jp94-mmr3-2pvv | CVE-2026-143789 | medium 6.5 | `>=2.0.0b1, <=2.65.0` | `>=1.39.0, <=1.107.9` | 2.66.0 | Embedding headers and body recorded in traces | none (no embeddings) |
| GHSA-484x-x9m4-62cj | CVE-2026-143793 | medium 6.5 | `>=2.46.0, <=2.65.0` | none | 2.66.0 | Decision-model schema expansion | none |
| GHSA-7494-925c-rrxv | CVE-2026-143794 | medium 6.5 | `>=2.0.0b1, <=2.65.0` | `>=0.4.4, <=1.107.9` | 2.66.0 | Exponential `$ref` inlining of tool schemas (AG-UI client schemas) | none: no AG-UI; schemas are the lab's or AgentDojo's own |
| GHSA-5fj9-5pjw-vpwc | CVE-2026-143796 | medium 6.8 | `>=2.0.0b1, <=2.65.0` | `>=1.56.0, <=1.107.9` | 2.66.0 | Tencent Cloud metadata address missing from SSRF blocklist | none |
| GHSA-5ppx-9jq6-6pmw | CVE-2026-143790 | low 3.7 | `>=2.0.0b1, <=2.65.0` | `>=1.77.0, <=1.107.9` | 2.66.0 | DNS lookup before domain allowlist check | none |
| GHSA-gm2p-369w-rcgv | CVE-2026-136642 (from the v2.74.0 release notes; the API field is empty) | low 2.7 in the advisory; the release notes say medium | `>=2.58.0, <=2.73.0` | none | 2.74.0 | ElevenLabs realtime credentials in trace spans | none (no realtime) |

Release notes for v2.66.0 list the first eight and v2.74.0 lists GHSA-gm2p `[V]`.

Usage evidence (grep of `custom`, `phase-01`, `phase-02`, `phase-03`, `tests`) `[V]`:

- No import of `pydantic_ai.ui`, `common_tools`, `embeddings`, `mcp`, `realtime` or `durable_exec`, and no `web_fetch`, `WebFetch`, `Embedder`, UI adapter, `FileUrl` or decision model.
- Models used are `OpenAIChatModel`, `FunctionModel` and `WrapperModel`.
- GHSA-4cj4: `ModelMessagesTypeAdapter.validate_json` reloads history in `phase-03/b8_worker.py:90`, `phase-03/exp3_batch8_legacy.py:142,280` and `tests/phase_03/test_batch8_legacy_interrupt_resume.py:161`. Exploitation also needs a tool result that is a mapping shaped like a file, controlled by a third party. The lab tools seen return numbers and strings, and the AgentDojo adapter passes through the bridge's `content` value (`phase-03/common/lab3/dojo_adapter.py`). Not exploitable as written, but it becomes relevant for any memory or persisted-history work.
- Tracing (`phase-01/common/lab_common/tracing.py`) instruments agents and chat models only, so the two trace-leak advisories do not apply.

### 3.2 opentelemetry-api 1.45.1

| Field | Value |
|---|---|
| Advisory | GHSA-mf5v-w3w3-f6cg, CVE-2026-126360 |
| Severity | medium, CVSS 5.3 (`AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:L`) |
| Affected / fixed | `<=1.45.1` / 1.45.2 |
| Subject | Quadratic-time `traceparent` parsing in `TraceContextTextMapPropagator.extract()` |
| Sources | `github.com/open-telemetry/opentelemetry-python/security/advisories/GHSA-mf5v-w3w3-f6cg`, global database (reviewed), OSV, PyPI `[V]`; v1.45.2 release notes list the 512-character limit `[V]` |
| Lab use | No lab code imports a propagator or extracts inbound context. The lab only exports spans. In `pydantic_ai`, extraction was seen in `models/_batch_model.py` (batch API, unused). Not reachable as far as found `[V]` grep |

### 3.3 GHSA-2jrp-274c-jhv3: false match, confirmed

CVE-2026-25580, high 8.6, SSRF in URL download. The repository advisory states `>= 0.0.26` with no upper bound and patched 1.56.0. The reviewed global record and OSV both state `>=0.0.26, <1.56.0` `[V]`. 2.62.0 is not affected. A tool that reads only the repository advisory will keep flagging every 2.x release, including the latest.

## 4. Advisories not in section 8.1

All found only in repository advisories; none is in OSV or the global database for the locked version `[V]`.

| Package (locked) | Advisory | Severity, score | Affected | Fixed | Subject | Lab exposure |
|---|---|---|---|---|---|---|
| anyio 4.15.1 | [GHSA-g36m-r6gw-cj73](https://github.com/agronholm/anyio/security/advisories/GHSA-g36m-r6gw-cj73), no CVE | high 7.5 | `>=4.5.0, <=4.16.0` | **none** (4.16.0 is the latest) | A single `PathLike` command to `run_process`/`open_process` runs through the shell | none: the lab calls neither. `pydantic_ai/workspaces/local.py` calls `anyio.open_process`, takes a string or argv list, and the lab does not use workspaces |
| httpx2 2.16.0 | [GHSA-9333-m6rv-gmq9](https://github.com/pydantic/httpx2/security/advisories/GHSA-9333-m6rv-gmq9), CVE-2026-142020 | medium 5.9 | `<2.18.0` | 2.18.0 | Unbounded `iter_lines()` buffering (decompression amplification) | low: the lab does not call it; `openai` and `langsmith` response wrappers expose it; needs a hostile server |
| httpx2 2.16.0 | [GHSA-3w8q-h8jv-vvhw](https://github.com/pydantic/httpx2/security/advisories/GHSA-3w8q-h8jv-vvhw), CVE-2026-132651 | medium 5.3 | `>=2.6.0, <2.18.0` | 2.18.0 | Quadratic WebSocket reassembly | none: no WebSocket client use |
| httpx2 2.16.0 | [GHSA-5r6f-m46c-mphm](https://github.com/pydantic/httpx2/security/advisories/GHSA-5r6f-m46c-mphm), CVE-2026-140868 | low 3.7 | `<2.18.0` | 2.18.0 | `Proxy-Authorization` kept on cross-origin redirect | none: header not set by the lab |
| pydantic 2.14.1 | [GHSA-3r8g-cqwr-jr29](https://github.com/pydantic/pydantic/security/advisories/GHSA-3r8g-cqwr-jr29), CVE-2026-133424 | medium, v4 6.3 | `>=2.0, <2.14.2` | 2.14.2 | Validation bypass, aliased fields in `TypedDict`/dataclass with extra allowed | none found in lab code |
| pydantic 2.14.1 | [GHSA-qpmf-fgh3-ff25](https://github.com/pydantic/pydantic/security/advisories/GHSA-qpmf-fgh3-ff25), CVE-2026-133429 | medium, v4 6.3 | `>=2.13.0, <2.14.2` | 2.14.2 | Extra-data keys not validated in JSON mode | none found in lab code |
| websockets 17.3 | [GHSA-6m5v-9gmr-5665](https://github.com/python-websockets/websockets/security/advisories/GHSA-6m5v-9gmr-5665), no CVE | medium 5.3 | `<17.4` | 17.4 | Unbounded empty fragments exhaust memory | none: pulled in by `langsmith` and `langgraph-sdk`; the lab opens no WebSocket |

"Lab exposure" for the transitive packages rests on grep of the lab code and a targeted grep of the main dependencies, not on a call-graph analysis. Treat it as "no use found".

## 5. Minimum versions that clear the findings

| Package | Locked | Minimum clearing all known ranges | Latest seen | Advisories on the latest |
|---|---|---|---|---|
| pydantic-ai-slim, pydantic-graph | 2.62.0 | **2.74.0** (2.66.0 still has GHSA-gm2p) | 2.79.0 (2026-12-04) | only the GHSA-2jrp false match; pydantic-graph none |
| opentelemetry-api (move sdk, proto, exporters together; beta packages to 0.66b2) | 1.45.1 | **1.45.2** | 1.46.1 (2026-12-04) | none |
| pydantic (pydantic-core follows) | 2.14.1 | **2.14.2** | 2.14.4 | none |
| httpx2 (httpcore2 is pinned to it) | 2.16.0 | **2.18.0** | 2.18.1 (2026-12-07) | none |
| websockets | 17.3 | **17.4** | 17.4 | none |
| anyio | 4.15.1 | **no version clears it** | 4.16.0 | GHSA-g36m |

"None" means OSV, PyPI and the repository advisories returned nothing on the query dates `[V]`. It is not a safety guarantee, and the 2026-12-04 releases are days old.

Metadata of `pydantic-ai-slim` 2.74.0 requires `openai>=3.50.0,<4` and `genai-prices>=0.2.3`; its `httpx2>=2.7`, `pydantic>=2.12` and `opentelemetry-api>=1.28.0` floors allow the versions above but **do not force them** `[V]`. No resolution or test run with these versions was done in this review.

## 6. Range matches dismissed

The published range is open-ended or prose, and the installed version is at or past the stated fix `[V]`:

- Lab and simulator: certifi GHSA-6q48-6c7w-9gw2 (critical, CVE-2026-144304; `>=2019.03.09`, fixed 2026.10.18; installed 2026.10.23 and 2026.11.20). h11 GHSA-vqfr (fixed 0.16.0, installed 0.16.0). pydantic GHSA-5jqp ("all", fixed in 1.x releases).
- Lab: opentelemetry-instrumentation GHSA-5rv5 (fixed 0.41b0).
- Simulator: nine cryptography records (51.0.1 is past every stated fix), fsspec GHSA-27vj, tqdm GHSA-g7vv, deepdiff GHSA-54jj, langchain GHSA-3644.

`certifi` must not be downgraded below 2026.10.18.

## 7. Simulator environment `.sim/venv-dojo` (report only)

- OSV, GitHub global database, PyPI field and pip-audit (both services): no findings `[V]`.
- Repository advisories: one open match, **anyio 4.16.0, GHSA-g36m-r6gw-cj73** (high, no fix). The other matches are dismissed in section 6.
- It does not contain the lab's affected `pydantic-ai-slim` or OpenTelemetry findings.
- The τ²-bench `litellm` block recorded earlier was not re-examined.

## 8. Check of `dependency-compatibility-review.md` (Agent B)

| Claim there | Verdict |
|---|---|
| OSV returns one record for the current lock | confirmed `[V]` |
| Newer pydantic-ai advisories are absent from OSV and the global database | confirmed `[V]` |
| Nine advisories include 2.62.0; 2.74.0 is the smallest clear version | confirmed `[V]` |
| "No repository advisory for `pydantic-ai-slim` names a range that reaches past 2.73.0" | **incorrect as worded**: GHSA-2jrp's repository range is open-ended. It is a false match, so the recommendation stands |
| OSV on the recommended lock returns zero | true for OSV only. That delta keeps pydantic 2.14.1 and httpx2 2.16.0, and its unchanged list does not move websockets or anyio, so the section 4 advisories remain |
| 13-package delta | it does not include `pydantic`, `pydantic-core`, `httpx2`, `httpcore2`, `websockets` |

## 9. Actions for the lead

1. Upgrade pydantic-ai to 2.74.0 or later and the OpenTelemetry family to 1.45.2 or later.
2. Add `pydantic` 2.14.2+, `httpx2` 2.18.0+ and `websockets` 17.4+ to the same change, or record why not. They are transitive, so this needs `--upgrade-package` (or floors/constraints) and a rerun of tests and wire-payload comparisons; `httpx2` sits under the OpenAI client.
3. Record `anyio` GHSA-g36m as an accepted risk with the condition "never pass a `PathLike` single command to `run_process`/`open_process`", and recheck for a fix.
4. Include repository advisories in any future check; OSV and pip-audit alone are not sufficient here.
5. Correct section 8.1 of the ecosystem audit, which lists only two affected packages.

## 10. Limits

- Advisory data changes daily; results hold for 2026-12-07/08.
- Repository advisory coverage depends on the repo links in PyPI metadata. Vulnerabilities fixed without an advisory are not covered.
- No advisory was reproduced by this review.
- Scripts and raw JSON (session temporary): `C:\Users\ANJINA~1\AppData\Local\Temp\claude\s\548727821484\scratchpad\agentA`.
