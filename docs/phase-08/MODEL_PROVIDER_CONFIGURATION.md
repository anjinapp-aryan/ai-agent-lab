# Model Provider Configuration

Table: [phase-08/config/providers.json](../../phase-08/config/providers.json) (data only, no secrets). Resolver: `lab8.providers.resolve`. Clients: the existing OpenAI-compatible `ChatOpenAI` (LangGraph) and `OpenAIChatModel` (Pydantic AI) through `lab3.trajectory`; no provider client was added and no LiteLLM.

| Provider | Credential | Default model ID | Model ID verified? | Notes |
|---|---|---|---|---|
| groq | `GROQ_API_KEY`, or the Phase 1 pair `MODEL_PROVIDER=groq` + `API_KEY` | `openai/gpt-oss-120b` (also `-20b`) | yes (used since Phase 1) | 30 requests/min and about 200K tokens/day per model; runs are paced 4 s per model request |
| gemini | `GEMINI_API_KEY` | `gemini-3.6-flash` | no | Phase 1: tool calls through LangGraph returned HTTP 400. Such runs are recorded BLOCKED with the provider's error, not as agent failures. |
| nvidia | `NVIDIA_API_KEY` | `openai/gpt-oss-120b` | no ([K]) | NVIDIA NIM hosted endpoint; confirm the model ID in the catalog before the first run |
| ollama | none (local) | `llama3.1:8b` | no | Never pulled automatically. Probe checks `/api/tags`; absent model is BLOCKED with "never pulled automatically". Execution type B. |
| openrouter | `OPENROUTER_API_KEY` | `openai/gpt-oss-120b` | no | Optional aggregator. `independent: false`: never counted as an independent provider, because it routes to other providers' weights. |

## Statuses

`CONFIGURED`, `NOT CONFIGURED` (no key, unknown id, local server down), `NOT PROBED` (local server, probe not requested), `BLOCKED` (reachable but unusable, with reason). Nothing contacts a network unless `--probe` (localhost only) or a live run is requested. Keys are read from the process environment or from git-ignored `.env.<APP_ENV>` files through the existing `load_env()`, and only when live evaluation is explicitly on. `providers.public()` strips the secret; a test asserts it never appears in printed status.

## Live opt-in

`LAB_EVAL_LIVE=1` **and** `--yes-live`, otherwise the command exits before reading any env file. pytest live tests keep the existing `--run-live -m live` convention. Defaults: `--trials 3`, tag `live_core`. A key present for one provider is never offered to another (tested).

## Rate limits and failures

- The trial pacer sleeps `min_interval_s x model_requests` minus elapsed time after each trial.
- A trial that ends with a provider error and a 429 is retried up to 3 attempts (sleep 30 s, 60 s); `attempts` is stored. The OpenAI SDK's own retries are visible on the wire and counted in `http_errors` / `rate_limited`.
- Any other provider error that ends the run (401, 403, 404, 400, 5xx) is recorded `status: blocked` with `blocked_reason`, not retried, and **excluded from agent success rates but counted and reported**.
- Three blocked trials in a row stop the matrix. A "tokens per day" body raises `ProviderExhausted` and stops that provider.
- Pricing: `null` until supplied with a source. Cost is then unavailable, never zero. Ollama is priced as zero per token with the stated caveat.

## Cross-provider validation claim

Phase 8 may claim cross-provider validation only if at least two independent live providers ran successfully. See [MULTI_MODEL_EVALUATION_RESULTS.md](MULTI_MODEL_EVALUATION_RESULTS.md) for what actually ran.
