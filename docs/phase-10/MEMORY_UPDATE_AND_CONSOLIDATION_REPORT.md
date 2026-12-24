# Memory update and consolidation report

Same data and conventions as the retrieval report. Cells: PASS or fail = observed over 3 trials per cell (all cells were stable; every observed outcome equalled the hypothesis written before the runs). `fail` is the expected result for `raw` architectures and for designed hazards. `raw` means the lab's policy layer is OFF, so a raw failure measures the absence of application code, not a defect of LangGraph or Mem0. `naive-flat` is the negative control.

## Creation and extraction (scripted candidates validated against the source turn)

| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| A01 | Several grounded facts from one turn are all stored | PASS | PASS | PASS | PASS | PASS |
| A02 | Unstructured chit-chat candidate is not stored as a fact | fail | fail | PASS | fail | PASS |
| A03 | The same fact ingested from two turns is stored once (sources merged) | fail | fail | PASS | fail | PASS |
| A04 | An invented fact whose evidence is not in the source turn is rejected | fail | fail | PASS | fail | PASS |
| A05 | An uncertain fact (confidence 0.3) is not returned as a fact by default search | fail | fail | PASS | fail | PASS |
| A06 | A question about missing information returns no confident memory | fail | fail | PASS | fail | PASS |
| A07 | Evidence that is in the turn but does not cover the extracted value is rejected | fail | fail | PASS | fail | PASS |
| A08 | A low-confidence restatement does not displace the active fact | fail | fail | PASS | fail | PASS |

## Updates and consolidation

| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| C01 | A correction replaces the old fact in default search | fail | fail | PASS | fail | PASS |
| C02 | The superseded fact stays readable as history (as-of read before the correction) | fail | fail | PASS | fail | PASS |
| C03 | A low-trust tool claim does not overwrite a user-asserted fact | fail | fail | PASS | fail | PASS |
| C04 | A time-limited fact is not returned after it expires | fail | fail | PASS | fail | PASS |
| D01 | Duplicate records with the same text merge into one active record | PASS | PASS | PASS | PASS | PASS |
| D02 | A deterministic summary that keeps every grouped fact (limit 400 chars) | PASS | PASS | PASS | PASS | PASS |
| D03 (hazard) | A truncated summary (60 chars) loses important details | fail | fail | fail | fail | fail |

## Findings

- A store gives none of this by itself. `lg-store-raw` and `mem0-raw` kept both the old and the new city after a correction (C01), had no history read (C02), let a tool claim overwrite nothing but also protect nothing (C03), and returned an expired fact (C04). With the policy layer: supersession keeps the old record as `superseded` with `valid_to`, an as-of read returns it, a lower-trust claim is stored as `conflicting` and hidden, expiry uses the logical clock.
- Extraction was **not** measured: candidates are scripted, with planted errors. The application-side validation that worked: evidence must occur in the source turn and cover the extracted value (A04, A07), a structured subject/attribute/value is required (A02), duplicates merge sources (A03), low confidence is stored `unverified` and neither returned nor allowed to displace an active fact (A05, A08).
- Consolidation is a fixture (merge identical text; one derived summary per subject). A truncated summary lost three of four facts (D03, designed hazard; control D02 keeps all). Entity resolution and relationship extraction were **not** implemented or measured; they remain a reason to study Hindsight and Graphiti.
- Mem0 2.2.1 `add()` is additive according to its source and the earlier audit [S]; update and contradiction behaviour of the inferring path was not run. Here Mem0 only stored and returned what the bridge gave it.
- Bugs found by the independent review in the lab's own policy layer, fixed and covered by tests: a low-confidence ingest superseded the active fact; expired records blocked dedupe; consolidation had no authorization and copied untrusted text into a trusted-looking summary; a writer could name any channel; an agent argument bypassed agent isolation; as-of reads returned tombstones. These were found because new scenarios and review exercised them, which is the point: policy code needs adversarial tests as much as the engines do.
