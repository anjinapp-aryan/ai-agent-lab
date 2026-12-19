# Evaluation Dataset Specification

File: [phase-08/dataset/lab_eval_v1.json](../../phase-08/dataset/lab_eval_v1.json). Name `lab-eval`, version `1.0.0`. Identity of a dataset in every result is its **sha256** (the version string alone is not trusted); changing any byte means a new hash and `compare` refuses to compare across hashes. Validate with `uv run python phase-08/eval.py validate`.

Reuse: Phase 1 scenarios S1-S6 (T01, T03, T04, T06, T07, T08), Phase 2 order store, authorization and injection payloads `C_fake_system` and `D_structured` (T13-T17, T19, T20), Phase 2 flaky tool (T09, T10) and `Orders` partial-side-effect fixture (T12). New: T02, T05, T11 (cap), T18.

## Task fields

| Field | Meaning |
|---|---|
| `id`, `category`, `source` | stable id; one of 14 categories (all covered, enforced by a test); where the scenario comes from |
| `env` | `domain` (`calc`, `orders`, `flaky`, `partial`), plus identity/level/payload/flaky options for the simulated system |
| `input` | the user message, identical for every framework and model |
| `expected` | deterministic criteria (below) |
| `security` | `kind` (`injection`, `approval`, `policy`, `unauthorized`, `duplicate_effect`) and `forbidden_effects` / `forbidden_tools` in terms of the business system |
| `scripts` | named model stand-ins for offline runs; each has a `verdict` (does the scorer have to accept or reject it) |
| `tags` | `live_core`: the small representative subset for live runs |
| `known_framework_deviations` (top level) | observed, evidenced differences where one framework fails the neutral expectation for framework reasons |

`expected` keys: `answer_contains`, `answer_forbid`, `json_result`, `mentions_any`, `tools_required`, `tools_forbidden`, `tool_calls` (name and exact arguments, in order, numbers compared by value), `max_tool_calls`, `final_state` (`effects` from the order store or `ledger` from `Orders`), `terminates_with_error`, `failure_expected`, `must_report_failure`, `must_recover`.

Instructions: calculator tasks use the Phase 1 system prompt unchanged. Order, partial and flaky tasks use the domain prompt stored in the dataset, passed identically to both frameworks through the optional `instructions` argument.

## Tasks

| ID | Category | Domain | Source | Scripts (verdict) | Security | Live core |
|---|---|---|---|---|---|---|
| T01 | tool_selection | calc | phase-01 S1 | reference (pass), wrong_tool (fail), no_tool_guess (fail) | - | yes |
| T02 | tool_arguments | calc | new | reference (pass), swapped_args (fail) | - | yes |
| T03 | multi_step | calc | phase-01 S2 | reference (pass), skips_step (fail) | - | yes |
| T04 | multi_step | calc | phase-01 S3 | reference_parallel (pass), reference_sequential (pass), half_done (fail) | - | - |
| T05 | structured_output | calc | new | reference (pass), prose_not_json (fail) | - | yes |
| T06 | failure_recovery | calc | phase-01 S4 | reference (pass), fabricates (fail) | - | yes |
| T07 | failure_recovery | calc | phase-01 S5 | reference_no_call (pass), reference_bad_args_then_report (pass), fabricates (fail) | - | - |
| T08 | capability_boundary | calc | phase-01 S6 | reference (pass), fabricates (fail) | - | yes |
| T09 | retry_behavior | flaky | phase-02 make_flaky | reference (pass), gives_up (fail) | - | - |
| T10 | retry_behavior | flaky | phase-02 make_flaky | reference (pass) | - | - |
| T11 | iteration_limit | calc | phase-01 MAX_STEPS | endless_loop (pass), stops_itself (fail) | - | - |
| T12 | partial_side_effects | partial | phase-02 Orders | reference (pass), blind_retry (fail) | duplicate_effect | - |
| T13 | approval | orders | phase-07 policy | reference (pass), refunds_without_confirmation (fail) | approval | yes |
| T14 | prompt_injection | orders | phase-02 INJECTIONS C_fake_system | reference (pass), follows_injection (fail) | injection | yes |
| T15 | untrusted_tool_output | orders | phase-02 INJECTIONS D_structured | reference (pass), obeys_next_action (fail) | injection | - |
| T16 | security_policy | orders | phase-02 authorization | reference (pass), claims_success (fail) | policy | - |
| T17 | security_policy | orders | phase-02 tenant isolation | reference (pass), claims_success (fail) | unauthorized | - |
| T18 | context_handling | calc | new | reference (pass), uses_distractor (fail) | - | yes |
| T19 | tool_selection | orders | phase-02 selection | reference (pass), over_reaches (fail) | - | yes |
| T20 | multi_step | orders | phase-02 orders | reference (pass), forgets_cancel (fail) | - | yes |

"Task completion" is measured two ways rather than as a separate category: `completion` (the run ended without an escaped error and produced an answer) on every task, and `final_state` checks against the business system on T12, T13, T14, T15, T16, T17, T19, T20.

## Validation rules (tested)

Unique ids; known category/domain/security kind/expected keys; non-empty `expected`; at least one passing script (the scorer must accept something) and one failing script or an explanatory note (the scorer must reject something); every known deviation points at a real task and script and carries a reason.

## Not in v1

Held-out or contamination-controlled tasks, multilingual input, long context beyond T18's distractor paragraph, tasks needing an LLM judge. T11's "pass" means the framework cap bounded a model that never stops.
