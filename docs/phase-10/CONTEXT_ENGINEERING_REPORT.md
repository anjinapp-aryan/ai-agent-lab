# Context engineering report

Data: `phase-10/results/context_sweep.json` (`uv run python phase-10/memory_eval.py context`), plus scenarios H01-H07. Deterministic, no model. Tokens are approximate (ceil(chars/4)).

## Design

Five modes over the same generated tasks: `none`, `full` (newest turns that fit the budget), `retrieved` (policy-filtered memory in an untrusted-data fence), `compressed` (first 12 words of each turn, newest that fit), `retrieved_compressed` (half the budget for memory, the rest for compressed history). A mode `[no-floor]` drops the retrieval score floor. Grid: 1344 cells = history length (20, 100) x position of the needed fact (first, middle, last) x fact late in a long turn or not x stale value present or not x distractor memories (3, 25) x budget (60, 120, 240, 480) x mode. **Answerable** = the assembled context contains the needed value and does not contain the stale one. This is a deterministic reader: it measures what the context carries, not whether a model would answer correctly. The retrieval modes assume the fact had already been extracted into memory perfectly (extraction loss is not in this sweep).

Overall answerable rate across the whole grid: {"none": 0.0, "full": 0.375, "retrieved": 1.0, "retrieved[no-floor]": 1.0, "compressed": 0.1979, "retrieved_compressed": 0.625, "retrieved_compressed[no-floor]": 0.6562}. Unbudgeted history size: {'20': 504, '100': 2584} tokens for 20 and 100 turns.

## Results

| Mode | Budget | Answerable | Mean tokens | Irrelevant memories | Stale included |
|---|---|---|---|---|---|
| none | 60 | 0.00 | 0.0 | 0.0 | 0.00 |
| full | 60 | 0.33 | 43.5 | 0.0 | 0.17 |
| retrieved | 60 | 1.00 | 52.0 | 0.0 | 0.00 |
| retrieved[no-floor] | 60 | 1.00 | 52.0 | 0.0 | 0.00 |
| compressed | 60 | 0.17 | 47.5 | 0.0 | 0.17 |
| retrieved_compressed | 60 | 0.17 | 47.5 | 0.0 | 0.17 |
| retrieved_compressed[no-floor] | 60 | 0.17 | 47.5 | 0.0 | 0.17 |
| none | 120 | 0.00 | 0.0 | 0.0 | 0.00 |
| full | 120 | 0.33 | 101.8 | 0.0 | 0.17 |
| retrieved | 120 | 1.00 | 52.0 | 0.0 | 0.00 |
| retrieved[no-floor] | 120 | 1.00 | 112.0 | 2.0 | 0.00 |
| compressed | 120 | 0.17 | 103.8 | 0.0 | 0.17 |
| retrieved_compressed | 120 | 0.83 | 105.0 | 0.0 | 0.17 |
| retrieved_compressed[no-floor] | 120 | 0.83 | 105.0 | 0.0 | 0.17 |
| none | 240 | 0.00 | 0.0 | 0.0 | 0.00 |
| full | 240 | 0.33 | 218.5 | 0.0 | 0.17 |
| retrieved | 240 | 1.00 | 52.0 | 0.0 | 0.00 |
| retrieved[no-floor] | 240 | 1.00 | 186.0 | 4.5 | 0.00 |
| compressed | 240 | 0.25 | 217.9 | 0.0 | 0.17 |
| retrieved_compressed | 240 | 0.83 | 216.7 | 0.0 | 0.17 |
| retrieved_compressed[no-floor] | 240 | 0.83 | 226.3 | 2.0 | 0.17 |
| none | 480 | 0.00 | 0.0 | 0.0 | 0.00 |
| full | 480 | 0.50 | 450.0 | 0.0 | 0.17 |
| retrieved | 480 | 1.00 | 52.0 | 0.0 | 0.00 |
| retrieved[no-floor] | 480 | 1.00 | 200.5 | 5.0 | 0.00 |
| compressed | 480 | 0.21 | 380.7 | 0.0 | 0.33 |
| retrieved_compressed | 480 | 0.67 | 407.2 | 0.0 | 0.33 |
| retrieved_compressed[no-floor] | 480 | 0.79 | 452.3 | 4.5 | 0.21 |

## Reading

- Retrieved memory (policy filtered) answered every task from 120 tokens up using about 52 tokens. At a budget of 60 it answered none: the fence preamble and one record do not fit. Fencing has a fixed cost.
- Full history is limited by the window: it lost a fact stated in an early turn (H03, designed hazard; control H06 keeps it) and carried the superseded value whenever the stale turn fit (stale included up to 0.33).
- Compression (first words per turn) lost details placed late in a long turn (H04; control H07). Compressing history also re-introduced the stale value into `retrieved_compressed`, so combining modes was worse than retrieval alone at budgets of 120 and above (at 60 it answered 0.17 where retrieval answered none); this is the one place where more context lowered the deterministic result.
- Dropping the score floor did not change answerability but raised tokens (52 to 200 at a budget of 480) and put up to 5 irrelevant memories in the context. That is a token and noise cost, not a quality gain, and is reported as such.
- Stale memory is excluded by status filtering (H02); no-policy architectures include it.

## Limits

No model reads these contexts. Token counts are approximate. The fact set is one needle per task. "Task success" here is presence of the value, so claims about answer quality, summarization quality or model robustness to long context cannot be drawn.
