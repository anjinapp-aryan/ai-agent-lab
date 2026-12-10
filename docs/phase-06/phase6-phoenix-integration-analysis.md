# Phase 6 Phoenix Integration Analysis (Agent A)

Date: 2026-12-09. Source-level reuse audit of Arize Phoenix as an optional, local-only trace viewer for the existing LangGraph and Pydantic AI agents. Nothing in the lab was changed. Evidence tags: [V] verified in this session, [S] secondary (docs, registry, GitHub metadata), [K] memory.

Scratch work lived outside the repo (venvs, lock copies, logs). No LLM calls were made. The only network use was package download, GitHub, PyPI, Docker Hub and OSV metadata reads.

## 1. Recommendation

**REUSE Phoenix as an optional viewer, run in its own environment, never added to the lab's `pyproject.toml` or `uv.lock`.**

- Server: `arize-phoenix==22.2.0` in a separate `uvx` tool environment, with a constraints file of the audited versions (section 4).
- Lab side: no new dependency is needed. The existing `opentelemetry-exporter-otlp-proto-http` already posts to Phoenix. Only `tracing.py` needs a new, explicit target setting (a later, separately approved change).
- Licence: ELv2 server, acceptable for local self-use. Flag one documentation inconsistency (section 2).
- Blockers: none technical. One legal note (section 2) and the DNS-rebinding exposure (section 6).

## 2. Licence [V]

Read from the GitHub repo files and from the installed wheel metadata (`licenses/LICENSE`, `licenses/IP_NOTICE`).

| Package (version) | PyPI metadata | LICENSE file text | IP_NOTICE |
|---|---|---|---|
| `arize-phoenix` 22.2.0 (server, UI) | Elastic-2.0 | Elastic License 2.0 | says ELv2, plus patent notice |
| `arize-phoenix-evals` 3.10.0 | Elastic-2.0 | Elastic License 2.0 | says ELv2, plus patent notice |
| `arize-phoenix-otel` 0.17.3 | Apache-2.0 | Apache-2.0 | **says ELv2** |
| `arize-phoenix-client` 3.8.0 | Apache-2.0 | Apache-2.0 | **says ELv2** |
| `arize-phoenix-sqlean` 0.2.2 (dep of server) | Zlib AND MIT AND BSD-2/3 AND PSF-2.0 | permissive | none |

- GitHub's API reports the repo licence as `NOASSERTION` (spdx `NOASSERTION`), so it must be read by hand, as `docs/reuse-policy.md` requires.
- **ELv2 usage restrictions, exact text [V]:** (1) you may not provide the software to third parties as a hosted or managed service that gives users access to any substantial set of its features; (2) you may not move, change, disable or circumvent license-key functionality, nor remove or obscure functionality protected by a license key; (3) you may not alter, remove or obscure licensing, copyright or other notices. You must give recipients a copy of the terms, and mark modified copies. The patent licence ends if you claim the software infringes a patent. Licence terminates on violation, with a 30-day cure on first notice.
- Local, single-user, unmodified use is within these terms. The lab does not host Phoenix for others, does not modify it and does not touch license keys. This repo gives no legal advice.
- **Inconsistency, `LEGAL REVIEW REQUIRED` only if the lab ever redistributes or bundles the Apache packages:** `arize-phoenix-otel` and `-client` ship an Apache-2.0 LICENSE but an IP_NOTICE that says ELv2. The lab does not need either package (section 5), which avoids the question.
- IP_NOTICE also names US patents 11,315,043 and 11,615,345. The ELv2 patent grant covers use of the software as licensed.
- Transitive licences of the 146-package server environment [V, from installed metadata]: mostly MIT, Apache-2.0, BSD. Notable: `ldap3` LGPLv3, `certifi` MPL-2.0, `orjson` MPL-2.0 AND (Apache-2.0 OR MIT), `tqdm` MPL-2.0 AND MIT. No GPL/AGPL found. These are installed as unmodified dependencies in an isolated environment.

## 3. Versions, history, compatibility [V unless marked]

PyPI JSON read 2026-12-09.

| Package | Latest | Python | Release cadence |
|---|---|---|---|
| `arize-phoenix` | 22.2.0 (2026-12-08) | >=3.11,<3.16 | 719 releases total; 29 in last 90 days; 22.0.0 (11-20), 22.0.1 (11-21), 22.1.0 (11-26), 22.2.0 (12-08) |
| `arize-phoenix-otel` | 0.17.3 (2026-11-06) | >=3.11,<3.16 | 32 releases; 2 in last 90 days |
| `arize-phoenix-client` | 3.8.0 (2026-11-23) | >=3.11,<3.16 | 78 releases; 3 in last 90 days |
| `arize-phoenix-evals` | 3.10.0 (2026-11-10) | >=3.11,<3.16 | 98 releases; 9 in last 90 days |

- Health: repo not archived, last push 2026-12-09, GitHub release 22.2.0 on 2026-12-08. 1237 open issues (not triaged by this audit).
- Rapid major-version churn: 20.x to 22.x in about six weeks. 21.0.0 changed auth defaults and has a migration note; 22.0.0 has `MIGRATION.md` notes. Pin exact versions.
- OTel compatibility: server requires `opentelemetry-sdk/exporter-otlp/proto >=1.45.0`. Lab pins 1.45.2, which satisfies it [V]. The server environment resolved to 1.46.1 [V], isolated from the lab.
- Dependency tree [V]: `pip install arize-phoenix==22.2.0` resolved **146 packages**, 489 MB of site-packages. Large pulls include `pydantic-ai-slim[anthropic,bedrock,google,mcp,openai,ui]` 2.77.0, `boto3`, `google-genai`, `anthropic`, `openai` 3.66.0, `pandas`, `numpy`, `pyarrow`, `grpcio`, `cryptography`, `fastmcp-slim`, `mcp`, `pydantic-monty` (pinned ==1.5.0), `bashkit`, `sqlglot` (==30.21.0), `strawberry-graphql` (==0.341.2). Exact pins of some of its own dependencies make it hostile to share a lockfile with other projects.
- Docker [S]: image `arizephoenix/phoenix:22.2.0` (also `-nonroot`, `-debug`), digest `sha256:f749fc17...1526`, about 332 MB. The Dockerfile sets `ENV PHOENIX_HOST=::` (all interfaces), so Docker needs explicit port publishing to `127.0.0.1` on the host. Docker was not running on this machine, so no container was started [not tested].

## 4. Advisories [V]

Queried OSV (`querybatch`, all 146 packages at the resolved versions) and `pip-audit -r freeze.txt --no-deps`.

| Scope | Result |
|---|---|
| 146 resolved server-environment packages, OSV | 0 advisory records |
| Same set, `pip-audit` | No known vulnerabilities found |
| `arize-phoenix` package history (OSV) | 1 record: GHSA-gfv3-m769-5xm3 / CVE-2026-53998, **critical**, format string injection in `applyChatTemplate` GraphQL, affects >=13.0.0, fixed 15.7.0. **22.2.0 is not affected.** Impact when it applied: unauthenticated disclosure of server `os.environ` and `PHOENIX_SECRET` on auth-off installs |

Caveats: OSV/pip-audit cover known, published advisories only. The lab-side set was not re-audited here (Phase 4 report covers it). `anyio` in the lab (4.15.1, open GHSA-g36m-r6gw-cj73) is not part of the Phoenix environment, which has anyio 4.16.0.

## 5. Isolation and lock impact [V]

Tested on copies of `pyproject.toml` and `uv.lock` under scratch; the repo's `uv.lock` hash was unchanged afterwards (`198bceb3...4e54a5`) and `git status` shows only the new `docs/phase-06/` directory.

Adding a `[dependency-groups] phoenix = [...]` entry to the copy and running `uv lock`:

| Candidate | Packages 73 to | Existing pins changed |
|---|---|---|
| `arize-phoenix==22.2.0` | 169 (+96) | **3 changed:** `openinference-instrumentation` 0.1.72 to 0.1.84, `openinference-semantic-conventions` 0.1.42 to 0.1.48, `tenacity` 9.2.1 to 9.1.4 (a downgrade) |
| `arize-phoenix-otel==0.17.3` | 77 (+4: grpcio, otlp, otlp-grpc, itself) | 0 |
| `arize-phoenix-client==3.8.0` | 78 (+5) | 0 |
| `arize-phoenix-evals==3.10.0` | 81 (+8, pandas and numpy) | 0 |

- Conclusion: **the server must not go in the lab lock.** It moves two instrumentation packages that the lab's tracing relies on and downgrades `tenacity`, and it adds 96 packages. `pydantic`, `openai`, `langchain-core` and `opentelemetry-*` pins did not change in this test only because the resolver kept the existing lock where it could; the server's own environment resolved `openai` 3.66.0 and `pydantic-ai-slim` 2.77.0, which differ from the lab's 3.50.0 and 2.74.0, showing the two would diverge if separate resolution were ever forced.
- The client and otel packages are not needed. The lab already has an OTLP/HTTP exporter; REST read-back is plain HTTP (stdlib `urllib` worked, section 8). `arize-phoenix-client` would be optional convenience only, with 0 pin changes.
- Isolated approaches, in order of preference:
  1. `uvx` with a constraints file (the audited freeze). `uv tool run` keeps it outside the project. Verified: `uvx --python 3.12 --from arize-phoenix==22.2.0 --constraints freeze.txt phoenix --help` installed 146 packages into a tool dir and ran [V]. A full `phoenix serve` through uvx was also verified (see Open items).
  2. A separate venv: `uv venv --python 3.12 <dir>; uv pip install --python <dir>\Scripts\python.exe arize-phoenix==22.2.0` [V, this is how the server was run for all tests below].
  3. Docker [not tested].
- Python: the lab is 3.12; Phoenix supports 3.11 to 3.15. A client venv built from a copy of the lab lock with `uv sync --frozen --python 3.12` reproduced the lab's pins (note: without `--python`, uv chose CPython 3.14.7 [V]).

## 6. Local start command, binding, storage, telemetry, auth [V]

**Default bind (22.2.0 source and observed):** `phoenix.config.HOST = "127.0.0.1"`. With no `PHOENIX_HOST` set, `netstat`/`Get-NetTCPConnection` showed listeners on `127.0.0.1:16006` (HTTP + OTLP/HTTP) and `127.0.0.1:14317` (gRPC) only. This default matters: older Phoenix released as `0.0.0.0` [K]; the Docker image sets `PHOENIX_HOST=::`. Set it explicitly anyway. Prometheus (port 9090, unauthenticated) is off unless `PHOENIX_ENABLE_PROMETHEUS` is set and binds to the same host.

Exact environment and command (PowerShell, default ports; the audited tests used 16006/14317 to avoid clashing with other processes):

```
$env:PHOENIX_HOST = "127.0.0.1"
$env:PHOENIX_PORT = "6006"
$env:PHOENIX_GRPC_PORT = "4317"
$env:PHOENIX_WORKING_DIR = "<explicit dir, e.g. D:\WORK_SPACE\ai-agent-lab\.sim\phoenix-data>"
$env:PHOENIX_TELEMETRY_ENABLED = "false"
$env:PHOENIX_ALLOW_EXTERNAL_RESOURCES = "false"
$env:PHOENIX_DISABLE_MODEL_COST_AUTO_UPDATE = "true"
$env:PHOENIX_DISABLE_AGENT_ASSISTANT = "true"
$env:PHOENIX_ENABLE_MCP_SERVER = "false"
$env:PHOENIX_CSRF_TRUSTED_ORIGINS = "http://127.0.0.1:6006"
uvx --python 3.12 --from arize-phoenix==22.2.0 --constraints <freeze.txt> phoenix serve
```

The audited test runs used the same variables with the venv's `phoenix.exe serve`. `.sim/` is git-excluded (CLAUDE.md), which makes it a reasonable data location; it was not created here.

- **Storage [V]:** SQLite at `$PHOENIX_WORKING_DIR\phoenix.db` (plus `-wal`, `-shm`), default `~\.phoenix` if the variable is unset. Postgres only if `PHOENIX_SQL_DATABASE_URL` or `PHOENIX_POSTGRES_*` is set. Traces include prompts and tool arguments, so keep the directory out of git and delete it when done. Retention default is 0 days (no automatic deletion), shown in Settings.
- **Product telemetry [V from source]:** `PHOENIX_TELEMETRY_ENABLED` defaults to **true**, and with it the server injects a Scarf.sh pixel (`static.scarf.sh/a.png?x-pxid=98877b05-...`, hard-coded default ID in `get_env_scarf_sh_pixel_id`) into the HTML, loaded by the browser. FullStory loads only if `PHOENIX_FULLSTORY_ORG` is set. Both are off when `PHOENIX_TELEMETRY_ENABLED=false` or `PHOENIX_ALLOW_EXTERNAL_RESOURCES=false`. With either set to false the served HTML contained no `scarf.sh`, `fullstory.com` or Google Fonts reference [V]; it still contains an `og:image` meta tag pointing at raw.githubusercontent.com, which a browser does not fetch.
- **Other outbound paths [V from source and bundle]:** model-price manifest from GitHub (`PHOENIX_DISABLE_MODEL_COST_AUTO_UPDATE` or external-resources off disables it), Google Fonts (`allow_external_resources` guarded in template), the UI fetching the latest version from `pypi.org` and the GitHub star widget (both guarded by `window.Config.allowExternalResources`), WASM sandbox binary download, a Mintlify docs MCP server for the assistant (created only if the assistant is enabled AND external resources are allowed), GitHub MCP for the assistant (`api.githubcopilot.com`). The playground and LLM providers call out only to providers the operator configures; none is configured here. The vendored web bundle also contains a MediaPipe embedding loader pointing at an `r2.dev` URL; its runtime use was not exercised [not verified].
- **Egress test [V]:** server started with `PHOENIX_ALLOW_EXTERNAL_RESOURCES=false`, `PHOENIX_TELEMETRY_ENABLED=false`, and `HTTP_PROXY`/`HTTPS_PROXY` pointed at a loopback sinkhole that logs and refuses everything. After startup, span ingestion, REST reads and UI page loads: **the sinkhole log was empty** and a point-in-time scan showed **0 non-loopback connections** by the server processes. Limits: proxy variables catch `httpx`/`requests` clients, not raw sockets; the connection scan is a sample; gRPC and DNS were not captured. A headless Edge with every non-loopback hostname forced to NOTFOUND (`--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"`) opened `/projects` and `/settings/general` and logged only `127.0.0.1` plus Edge's own Microsoft hosts (`edge.microsoft.com`, `bing.com`, `office.com`, also present when loading `about:blank`); no `scarf.sh`, `fullstory`, `googleapis`, `pypi.org` or `github.com` request was attempted by the page. This was a no-telemetry configuration only. The default (telemetry on) configuration was not browser-tested, to avoid sending anything out.
- **Auth default [V]:** disabled for loopback hosts (`Authentication Disabled` in the boot banner, `GET /v1/projects` returned 200 anonymously). Non-loopback hosts enable auth automatically; `PHOENIX_ENABLE_AUTH` overrides. So a loopback bind is the only protection.
- **Browser-origin exposure [V]:** with auth off, a POST to `/v1/traces` with `Origin: http://evil.example` returned 200, and a GET with a forged `Host: evil.example` returned the project list. That means DNS rebinding and cross-origin writes are possible against a loopback Phoenix. Setting `PHOENIX_CSRF_TRUSTED_ORIGINS=http://127.0.0.1:6006` made foreign `Origin` and `Referer` return 401 (and the CORS preflight 401). **A forged `Host` header was still accepted** [V], so rebinding reads from a browser that sends no Origin are not fully closed. Mitigation: do not browse untrusted sites while the viewer runs, or require `PHOENIX_ENABLE_AUTH=true`.
- **Other surfaces:** `/mcp` is mounted by default (`PHOENIX_ENABLE_MCP_SERVER` defaults true per source; disabled above), and the assistant defaults on; both disabled in the recommended env. The UI still shows a "Chat" navigation entry with the assistant disabled [V, screenshot]; its function was not tested.

## 7. Server run evidence [V]

- `uv pip install arize-phoenix==22.2.0` into a scratch venv: success, 146 packages, Python 3.12.2.
- Start: boot banner reported `Arize Phoenix v22.2.0`, `Authentication Disabled`, `Telemetry Disabled`, Web UI `http://127.0.0.1:16006`, OTLP gRPC `http://127.0.0.1:14317`, OTLP HTTP `http://127.0.0.1:16006/v1/traces`. Start-up took 12 to 30 s on first runs (migrations). `GET /healthz` returns 200. Warnings seen: `boto3 is installed but aioboto3 is not` and SQLAlchemy reflection warnings; harmless.
- Screenshots (headless Edge) showed the Projects page with the two projects and Settings > General (platform version 22.2.0, hostname `http://127.0.0.1:16006`). **Individual trace and session views were not looked at**; only the REST API verified span content.
- A full `phoenix serve` through `uvx --constraints` also started cleanly (Open items).

## 8. Ingestion and read-back [V]

Client environment: built from a copy of the lab lock (`uv sync --frozen --python 3.12`), so OTel 1.45.2 and the lab's OpenInference packages, with the repo scripts run with `LAB_NO_ENV_FILES=1` and no model call.

- **Endpoint:** `POST http://127.0.0.1:<port>/v1/traces`. The stock `OTLPSpanExporter(endpoint=".../v1/traces")` worked directly.
- **Content types [V]:** `application/x-protobuf` 200; with `Content-Encoding: gzip` 200; `application/json` **415** (unsupported); `text/plain` 415; `Content-Encoding: br` 415; invalid protobuf 422. Re-sending the same span ids did not create duplicates (count stayed 3).
- **Project selection [V]:** resource attribute `openinference.project.name` selected the project (`synth-proj` was created automatically). With no such attribute, spans went to project `default` (the lab's `service.name` is not used as a project name). Phoenix also honours the `PHOENIX_PROJECT_NAME` env for its own clients (config source) [source only].
- **Session grouping [V]:** span attribute `session.id` created a session visible at `GET /v1/projects/{project}/sessions` and `GET /v1/sessions/{session_id}` (trace ids listed).
- **Read-back routes [V]:**
  - `GET /v1/projects` lists projects.
  - `GET /v1/projects/{name}/spans?limit=N` returns `data[]` with `name`, `span_kind`, `status_code`, `parent_id`, `context.trace_id/span_id`, `attributes`, `events`, start/end times. Events (e.g. `approval.requested`) round-trip.
  - `GET /v1/projects/{name}/spans?session_id=...`, `/v1/projects/{name}/traces`, `/v1/projects/{name}/spans/otlpv1` also returned 200. Unknown project returns 404.
  - Ingestion is asynchronous: poll until the expected span ids appear (typically under a second to a few seconds here).
  - Python-side read-back needs no extra package: stdlib `urllib` was used. Use a proxy-free opener.
- **Real lab spans [V], scripted models, existing `lab_common.tracing.setup_tracing` plus an extra OTLP processor to Phoenix:**

| | LangGraph | Pydantic AI |
|---|---|---|
| Spans sent / received in `default` | 14 / 14 | 5 / 5 |
| Kinds received | CHAIN 6, AGENT 3, LLM 3, TOOL 2 | AGENT 1, TOOL 2, LLM 2 |
| Status received | OK 13, ERROR 1 | OK 3, ERROR 2 |
| `session.id` on spans | none | present |
| Resource `service.name` | `ai-agent-lab-langgraph` | `ai-agent-lab-pydantic-ai` |

  This matches the observability strategy's table (14 and 5 spans). Neither lab run sets `openinference.project.name`, so both land in `default`; the lab would need to add the resource attribute to separate them. LangGraph lacks `session.id`, as already noted in the strategy doc.

## 9. Capability classification

| Capability | Class | Note |
|---|---|---|
| OTLP/HTTP trace ingestion, projects, sessions, span tree view, REST read-back | **REUSE** | Verified end to end; viewer only |
| Isolated `uvx`/venv server with a constraints file | **COMPOSE** | Own environment; nothing in lab lock |
| `tracing.py` new local target (endpoint env var, `openinference.project.name`, `session.id` for LangGraph) | **ADAPT** | Small config change to existing exporter; needs approval, not done here |
| Automated ingestion test against `/v1/projects/{p}/spans` | **COMPOSE** | stdlib HTTP, proven above; skip when no server |
| `arize-phoenix-otel` (register helper) | **REJECT** | Redundant with the existing OTel setup; Apache/ELv2 notice mismatch |
| `arize-phoenix-client` | **REFERENCE** | Optional; stdlib is enough; Apache LICENSE, ELv2 IP_NOTICE mismatch |
| `arize-phoenix-evals` and Phoenix evaluators/experiments/datasets | **REJECT** | Eval framework; lab policy says do not build or adopt a second eval layer here; ELv2; pulls pandas and numpy |
| Playground, prompts, PXI assistant, Chat, MCP server | **REJECT** | Need model keys and outbound calls; disabled |
| Cost tracking from token attributes | **REFERENCE** | Needs token usage (absent for scripted LangGraph runs); price manifest fetch disabled |
| gRPC ingestion (4317) | **REJECT** | Cannot be disabled by env; unused, loopback only |
| Docker image | **REFERENCE** | Not tested; default `PHOENIX_HOST=::` requires `127.0.0.1:` port publishing |
| Postgres storage, auth/LDAP/OAuth, TLS, Prometheus | **REJECT** | Not needed for a local viewer |

## 10. Minimum dependency set

- Lab repo: **no change**. Existing `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-http` (1.45.2) already work.
- Viewer, separate environment only: `arize-phoenix==22.2.0` plus its audited transitive set (146 packages, `freeze.txt` equivalent; 0 OSV or `pip-audit` findings at 2026-12-09) on Python 3.12.
- Nothing else. Do not install `arize-phoenix-otel`, `-client` or `-evals`.

## 11. Limits and unverified items

- Trace/session UI pages were not inspected; only Projects and Settings screenshots and REST output.
- Egress evidence covers the server's HTTP client traffic and the browser UI under a no-telemetry configuration. Telemetry-on behaviour is from source only [S/K]. Server DNS and raw-socket traffic were not captured.
- Docker image not run (daemon unavailable).
- Windows only. Windows service stop and a clean shutdown were by process kill.
- Third-party advisories published after 2026-12-09 are not covered; recheck before use.
- The gap that gRPC cannot be turned off and that a forged Host header is accepted are both observed or read in source for 22.2.0 only.

## Open items

- uvx start verified [V]: `uvx --python 3.12 --from arize-phoenix==22.2.0 --constraints freeze.txt phoenix serve` with the section 6 variables (ports 16006/14317) became healthy in 7 s, listened only on `127.0.0.1:16006` and `127.0.0.1:14317`, and reported `Authentication Disabled`, `Telemetry Disabled`. Note: run it from a directory whose constraints path has no spaces, or pass the path as a single quoted argument; an unquoted path with a space failed (`File not found`) in the first attempt.
- All Phoenix, uvx and sinkhole processes started in this audit were stopped; no listeners remain on 6006, 4317, 9090, 16006, 14317 or 18999.
