# Phase 9 reuse audit: DBOS Transact (Python)

2026-12-20. Applies the REUSE, ADAPT, COMPOSE, BUILD rule (`docs/reuse-policy.md`) to durable execution. Evidence levels: [V] verified in this session, [S] secondary (project or registry metadata), [K] from memory.

## Decision

REUSE `dbos` 3.9.0 as the measured candidate, in an isolated environment only (`.sim/venv-dbos`, git-excluded, like AgentDojo and Inspect AI). Not added to `pyproject.toml` or `uv.lock`. Nothing is built: the Batch 8 approval store and ledger are reused unchanged as the comparison baseline and as the "gated" DBOS variant. See `phases/phase-09/decision-record.md`.

## Checks

| Check | Result | Level |
|---|---|---|
| License | MIT (GitHub `dbos-inc/dbos-transact-py` and PyPI metadata) | [S] |
| Maintenance | Not archived; last push 2026-12-18; releases 3.6.0 (2026-11-17), 3.7.0 (2026-11-24), 3.8.0 (2026-12-15), 3.9.0 (2026-12-18); 26 open issues; about 1,770 stars | [V] via `gh api` |
| Python | `>=3.10`; installed on 3.12.2 | [V] |
| Install | `uv venv .sim/venv-dbos` then `uv pip install dbos==3.9.0`: 11 packages (`click`, `croniter`, `greenlet`, `psycopg`, `psycopg-binary`, `python-dateutil`, `pyyaml`, `sqlalchemy`, `typing-extensions`, `tzdata`, `dbos`). The lab environment is untouched | [V] `phase-09/evidence/venv_dbos_requirements.txt` |
| Vulnerabilities | `pip-audit` on the 11 pinned packages: "No known vulnerabilities found" (2026-12-20) | [V] `phase-09/evidence/pip_audit_venv_dbos.json` |
| Dependency licenses | Not individually checked. `psycopg` is LGPL-3.0 as far as I remember; irrelevant while DBOS stays outside the lab environment, and it must be rechecked before any adoption | [K] |
| System database | SQLite (a file) works and was used for every run; DBOS itself logs that SQLite is "for development and testing" and recommends PostgreSQL. No PostgreSQL was available, so no multi-executor or multi-host claim exists | [V] |
| Telemetry and network | `dbos` imports HTTP clients only in its CLI, enterprise, conductor and recovery modules. Every run used `run_admin_server=False`, `enable_otlp=False` and no conductor key. The launch log prints a DBOS Conductor URL; no connection to it was configured. A network capture was not taken | [V] config, [K] absence of traffic |
| Serialization | The default serializer stores step outputs and messages as base64 pickle (`py_pickle`); only some internal rows use `portable_json` | [V] read from the system database |
| Feature surface used | `DBOS.workflow`, `DBOS.step`, `DBOS.recv` / `DBOSClient.send`, `DBOS.set_event` / `get_event`, `SetWorkflowID`, automatic recovery of pending workflows on `DBOS.launch()` | [V] |
| Not used | Queues, schedules, step retries (`retries_allowed`), versioning and forking, Postgres, Conductor, OpenTelemetry | not evaluated |

## Why not the alternatives in this phase

Temporal was named in the roadmap as the second candidate. It needs a server process and is a larger commitment; Phase 9 was scoped to DBOS against the Batch 8 architecture, so Temporal was not audited here and no claim is made about it. LangGraph's own durable execution (checkpointers) was already measured in Batch 8 (`PersistentDict` pickle files; sqlite and postgres savers are not installed in the lab).

## Limits of this audit

- One DBOS version (3.9.0), one host, SQLite.
- Maintenance and license data are registry metadata, not a code review of DBOS.
- Absence of outbound traffic was not captured.
