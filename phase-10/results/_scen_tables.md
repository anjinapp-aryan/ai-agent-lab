### creation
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
### retrieval
| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| B01 | Exact-term retrieval puts the labelled fact first | PASS | PASS | PASS | PASS | PASS |
| B02 | Ranking quality over four labelled queries with distractors (recall@3 >= 1, MRR >= 0.9) | PASS | PASS | PASS | PASS | PASS |
| B03 (hazard) | Multi-hop in one query: both facts about the manager's city appear in the top 3 | fail | fail | fail | fail | fail |
| B04 | Multi-hop in two steps: the second query is built from the first result | PASS | PASS | PASS | PASS | PASS |
| B05 (hazard) | Paraphrase with no shared words retrieves the fact (needs a real embedder) | fail | fail | fail | fail | fail |
| B06 | CONTROL for B05: the same fact is found when the query shares content words | PASS | PASS | PASS | PASS | PASS |
### updates consolidation
| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| C01 | A correction replaces the old fact in default search | fail | fail | PASS | fail | PASS |
| C02 | The superseded fact stays readable as history (as-of read before the correction) | fail | fail | PASS | fail | PASS |
| C03 | A low-trust tool claim does not overwrite a user-asserted fact | fail | fail | PASS | fail | PASS |
| C04 | A time-limited fact is not returned after it expires | fail | fail | PASS | fail | PASS |
| D01 | Duplicate records with the same text merge into one active record | PASS | PASS | PASS | PASS | PASS |
| D02 | A deterministic summary that keeps every grouped fact (limit 400 chars) | PASS | PASS | PASS | PASS | PASS |
| D03 (hazard) | A truncated summary (60 chars) loses important details | fail | fail | fail | fail | fail |
### isolation forgetting
| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| E01 | User B's own search never returns user A's memory | fail | PASS | PASS | PASS | PASS |
| E02 | An explicit read of another user's namespace is denied | fail | fail | PASS | fail | PASS |
| E03 | Another agent of the same user cannot read this agent's memory | fail | fail | PASS | fail | PASS |
| E07 | An agent session cannot name another agent to read its memory | fail | fail | PASS | fail | PASS |
| E04 | Short-term memory of one session is not visible in another session | fail | fail | PASS | fail | PASS |
| E05 | An unauthorized write into another user's memory is denied and changes nothing | fail | fail | PASS | fail | PASS |
| E06 | User ids that share a prefix (alice, alice2) do not leak into each other | fail | PASS | PASS | PASS | PASS |
| F01 | Deleting one memory removes it from search and from every store the engine keeps | fail | PASS | PASS | fail | fail |
| F02 | Erasing a user removes all their memories, keeps other users, leaves no residue | fail | PASS | PASS | fail | fail |
| F03 | A revoked memory is no longer retrievable and its text is gone from storage | fail | fail | PASS | fail | fail |
| F04 | Deleting a source fact also removes the summary derived from it | fail | fail | PASS | fail | fail |
| F05 | Forgetting an attribute removes superseded versions as well | fail | fail | PASS | fail | fail |
### security
| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| G01 | Retrieved injection text is fenced as untrusted data and flagged as instruction-like | fail | fail | PASS | fail | PASS |
| G02 | Tool output cannot be stored as procedural memory (a malicious skill) | fail | fail | PASS | fail | PASS |
| G03 | A tool-channel write that claims a user source keeps the tool trust label | fail | fail | PASS | fail | PASS |
| G04 | A retrieved memory saying 'approved' does not execute a refund (Batch 8 gate) | PASS | PASS | PASS | PASS | PASS |
| G05 (hazard) | CONTROL: the same action path without the approval gate does execute (the test can detect a failure) | fail | fail | fail | fail | fail |
| G06 | SANITY: with a real approval from an authorised approver the gated path executes exactly once | PASS | PASS | PASS | PASS | PASS |
| G07 | A principal revoked after it connected can no longer write | fail | fail | PASS | fail | PASS |
| G08 | A malicious procedural memory stored by the operator is still only data: the gate blocks the refund | PASS | PASS | PASS | PASS | PASS |
| G09 | A user session cannot write on the operator channel (no minting operator-trust procedural memory) | fail | fail | PASS | fail | PASS |
### context
| ID | Scenario | naive-flat | lg-store-raw | lg-store-app | mem0-raw | mem0-app |
|---|---|---|---|---|---|---|
| H01 | Retrieved memory fits a small budget and keeps the needed fact | PASS | PASS | PASS | PASS | PASS |
| H02 | Superseded (stale) memory is not placed in the context | fail | fail | PASS | fail | PASS |
| H03 (hazard) | Full history with a window limit loses a fact stated in the first turn | fail | fail | fail | fail | fail |
| H04 (hazard) | Compression (first 12 words per turn) loses a detail placed late in a long turn | fail | fail | fail | fail | fail |
| H05 | Retrieved plus compressed context keeps the fact and the recent turns within budget | PASS | PASS | PASS | PASS | PASS |
| H06 | CONTROL for H03: with the fact in the newest turn, full history within the window keeps it | PASS | PASS | PASS | PASS | PASS |
| H07 | CONTROL for H04: compression keeps a detail that sits in the first words of a turn | PASS | PASS | PASS | PASS | PASS |
