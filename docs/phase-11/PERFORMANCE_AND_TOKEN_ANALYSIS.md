# Performance and token analysis

Machine: Windows 11, RTX 5060 Ti 16 GB, 20 CPU threads, llama.cpp b13368 (Vulkan). Data: `phase-11/results/performance.json` (one request at a time) and the evaluation files (parallel, shared GPU). API cost: **USD 0**; no provider was called.

## 1. Embedding, one request at a time

62 queries; documents in one batch of 46 short texts.

| Model | File MB | Query p50 / p95 ms, GPU | Query p50 / p95 ms, CPU | Documents per second, GPU / CPU | Server memory MB, GPU / CPU |
|---|---|---|---|---|---|
| minilm | 46 | 2.4 / 3.3 | 1.7 / 2.2 | 668 / 1,091 | 162 / 75 |
| bge | 67 | 3.1 / 4.2 | 3.4 / 5.2 | 442 / 456 | 184 / 96 |
| nomic | 146 | 3.5 / 4.1 | 6.7 / 8.2 | 416 / 175 | 291 / 171 |

At this size a GPU is not needed. Even the slowest case adds under 10 ms to a query, far less than any chat call. Memory is process memory only, not GPU memory.

## 2. Chat, one request at a time (7B, 11 requests each)

| Context | Input tokens | p50 ms | p90 ms |
|---|---|---|---|
| 3 retrieved memories | 87 | 78 | 91 |
| Full 120-turn history | 1,183 | 403 | 406 |

Eleven samples do not support a p95. Up to two of the short prompts repeat, so prompt caching may flatter that row slightly. No equivalent clean measurement exists for the 9B model.

## 3. Tokens per question against quality (9B)

| Context | Input tokens | Correct /60 | Input tokens per correct answer |
|---|---|---|---|
| Embedding | 270 | 45 | 360 |
| Summary | 224 | 55 | 244 |
| Embedding + summary | 405 | 57 | 426 |
| Full history | 1,332 | 51 | 1,567 |
| Embedding + truncated history | 1,483 | 54 | 1,648 |

Truncating each turn to 12 words saved only 2% of tokens (1,302 against 1,332) because these turns are already short, and it cost 9 correct answers.

## 4. Cost of building memory

Per 120-turn conversation, 12 extraction calls (one per 10 turns); the summary is one call.

| Path | Input tokens | Time |
|---|---|---|
| Lab extraction | about 3,800 | 8 to 15 s |
| Mem0 extraction | about 99,000 to 103,000 | 6 to 37 s |
| One summary | about 1,200 | 1.3 to 3.2 s |

Mem0 sends about 8,000 prompt tokens per `add`, against about 200 to 240 for the lab prompt: 35 to 40 times more. Most of that is a fixed instruction prompt, so a provider's prompt cache could reduce the price; that was not tested.

**Break-even against full history (9B).** Mem0 saves about 1,060 input tokens per question here, so its build cost is recovered after roughly 95 questions about the same conversation. Lab extraction recovers after about 3, but with lower recall. This is arithmetic from the measured means, not a separate measurement, and it moves in favour of memory as conversations grow.

## 5. Caveats

- Parallel timings in the evaluation files (for example 1,121 to 5,783 ms per extraction call) include queueing on a shared GPU, and part of the 7B run overlapped other jobs. Do not compare systems with them.
- No concurrency, throughput or scale test was run. The largest index held one LoCoMo dialogue.
- One machine; small quantised models.
