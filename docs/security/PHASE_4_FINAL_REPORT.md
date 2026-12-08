# Phase 4 final report

Date: 2026-12-08.

## Decision: PASS WITH LIMITATIONS

The advisories that have a fix are resolved and no test changed outcome between the baseline and the final run. It is not "complete" because:

1. **One high-severity advisory is unresolved:** `anyio` 4.15.1, [GHSA-g36m-r6gw-cj73](https://github.com/agronholm/anyio/security/advisories/GHSA-g36m-r6gw-cj73). No fixed release existed at the scan date. No path to it was found in the lab.
2. **The offline suite is not clean:** 3 pre-existing stale tests fail.
3. **One concurrency test is flaky,** more often after the upgrade.
4. **Verification is offline only.** No live model call was made.

## What changed

- 18 locked packages upgraded, none added or removed. Main moves: `pydantic-ai-slim` 2.62.0 to 2.74.0, OpenTelemetry 1.45.1 to 1.45.2, `pydantic` 2.14.1 to 2.14.2, `httpx2` 2.16.0 to 2.18.0, `websockets` 17.3 to 17.4, `openai` 3.39.0 to 3.50.0. Full table: [dependency compatibility](PHASE_4_DEPENDENCY_COMPATIBILITY.md).
- `pyproject.toml`: raised floors and three transitive security constraints.
- 6 new tests in `tests/security/test_dependency_security.py`.
- 1 expected exception name updated in `tests/phase_03/test_batch2_natural_termination.py`.
- No change under `phase-01/`, `phase-02/` or `phase-03/`, so the Batch 8 approval logic is untouched. The 3 stale tests are untouched.

## Security

16 of 17 applicable advisories are resolved. Details, sources, false matches and the `anyio` reachability analysis: [advisory report](PHASE_4_SECURITY_ADVISORY_REPORT.md). This is not a claim of zero vulnerabilities.

## Validation

Final suite 700 passed, 3 failed, 17 live tests deselected. Batch 8: 55/55 and 39/39. Security tests 6/6 in three repetitions. Request payloads byte-identical; spans differ only by `"durable": null`; no blocked network attempt was logged. Commands, counts, exit codes and failure classes: [regression report](PHASE_4_REGRESSION_REPORT.md).

## Git commits made during the phase

The phase instructions did not call for commits. Three commits containing Phase 4 files are on `phase-01` and on `origin`.

| Commit | Parent | Author and committer time (IST) | Pushed (local reflog) | Message | Content |
|---|---|---|---|---|---|
| `9fde66a` | `263afe0` | 2026-12-08 09:07:33 | 09:07:40 | fixing | 2 review documents |
| `a22984a` | `9fde66a` | 2026-12-08 09:25:33 | 09:25:44 | bug fixes | `pyproject.toml`, `uv.lock`, security tests, advisory review |
| `71a0ba0` | `a22984a` | 2026-12-08 10:36:43 | 10:36:54 | fixing bugs | 2 Phase 4 reports, 1 review edit, the Batch 2 test change |

- Author and committer on all three: `anjinapp-aryan`, the repository's configured identity.
- `HEAD`, local `phase-01` and `origin/phase-01` are all `71a0ba0`; `git ls-remote` showed the same on the remote.
- Every file in `a22984a` and `71a0ba0` is Phase 4 work. The lockfile diff holds the 18 version changes with their file hashes, the three constraints, the raised floors and new `resolution-markers`. Nothing unrelated was found.
- **Who ran the commits is not established.** No Claude Code transcript for this project from that period shows a commit command, no repository git hook is installed, and the short messages match the maintainer's earlier ones. A manual commit from the editor is the likely explanation, but it is not proven.
- `71a0ba0` was made while the repeat runs were still pending. It committed files; the tested content did not change.
- History was not altered.

## For the maintainer

1. Confirm that you made `9fde66a`, `a22984a` and `71a0ba0`. If not, review repository access.
2. Accept or reject the `anyio` exception.
3. Decide, in a later phase, about the 3 stale tests and the flaky test.
4. Commit the closure documents if you accept them. They are uncommitted.
5. `CLAUDE.md` still says that `run()` returns no tool calls after a failed run, and that neither framework detects repeated calls. The first is outdated; the second now means "not by default". It was not edited.
6. Keep the PC awake during long runs.
