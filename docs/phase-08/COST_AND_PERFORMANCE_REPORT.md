# Cost and Performance Report (Batch 8.7)

Source: live Groq trials, 81 scored (3 more were blocked). Provider-reported usage only. Scripted rows have no tokens or cost.

## Tokens (provider `usage`, summed over all model requests of a trial)

| Run | Framework | Scored trials | Model requests | Input | Output | Total | Total per trial | Total per successful task |
|---|---|---|---|---|---|---|---|---|
| 120b, 6 tasks | LangGraph | 18 | 50 | 12,679 | 2,552 | 15,231 | 846 | 896 |
| 120b, 6 tasks | Pydantic AI | 18 | 48 | 12,099 | 2,322 | 14,421 | 801 | 1,030 |
| 120b, failure/security tasks | LangGraph | 9 | 36 | 4,755 | 1,545 | 6,300 | 700 | 700 |
| 120b, failure/security tasks | Pydantic AI | 6 (3 blocked) | 17 | 2,283 | 768 | 3,051 | 508 | 1,017 |
| 20b, 5 tasks | LangGraph | 15 | 54 | 11,193 | 3,258 | 14,451 | 963 | 1,204 |
| 20b, 5 tasks | Pydantic AI | 15 | 51 | 10,881 | 3,654 | 14,535 | 969 | 1,615 |

Whole phase: 67,989 provider-reported tokens over 81 scored live trials. Tokens per successful task depend on which tasks each cell happened to run and on success counts that Pydantic AI loses to T06 (a failed run still spends tokens), so use them only within a row pair with the same tasks (the 20b rows, the first 120b rows).

## Cost

**Unavailable.** `config/providers.json` carries no Groq price (none was verified, none was supplied by the owner) so `cost_usd` is `null` on every record, and `cost per successful task` is unavailable, not zero. The calculation is implemented and tested with a synthetic price (`test_tokens_cost_latency_and_pacing_from_provider_usage`: 200 input and 40 output tokens at 0.15 and 0.60 per million tokens give 0.000054 USD). To obtain a cost, fill `pricing` with a sourced price and compute from the stored `tokens` (cost is evaluated at run time, so `rescore` does not add it).

The free tier means no spend occurred in this phase; no paid service was enabled.

## Latency

| Run | Framework | Model request p50 / p90 / p95 (ms) | Requests | End-to-end p50 / p90 (ms) |
|---|---|---|---|---|
| 120b run 1 | LangGraph | 372 / 640 / 714 | 50 | 4,002 / 13,732 |
| 120b run 1 | Pydantic AI | 446 / 583 / 683 | 48 | 1,008 / 19,783 |
| 20b | LangGraph | 455 / 650 / 733 | 54 | 13,548 / 20,302 |
| 20b | Pydantic AI | 458 / 678 / 1,100 | 51 | 6,717 / 20,612 |

- Tool body latency: below 1 ms for every tool (in-process simulators): no tool-latency conclusion is possible.
- **End-to-end figures are not a framework speed comparison.** They include the OpenAI SDK's sleeps between retries of 429 responses (about 15 to 21 per framework per run) and the early end of Pydantic AI trials that die on a tool exception. Pacing waits between trials are not included.
- One trial (T08, Pydantic AI, 120b) has an end-to-end time of 2,805,856 ms: the machine was suspended; its two model requests took 78 ms and 533 ms. It is kept in the data. p50 and p90 absorb it; the table above does not use the maximum.
- p95 is reported only from 20 samples, and p90 from 10: end-to-end rows (15 to 18 samples) show p90 only. Model-request rows have 42 to 54 samples.
- Scripted latency (a few milliseconds per trial) measures the mock transport, not a provider.

## Overhead of the evaluation layer

None added to the agent paths: the Phase 3 wire hooks and `traced` wrappers are the existing measurement fixtures, and scoring runs after the trial.
