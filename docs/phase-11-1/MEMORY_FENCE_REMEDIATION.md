# Memory fence remediation

Evidence levels: `[V]` verified here or on the page itself, `[S]` read through a summary, `[K]` from memory.

## Result in short

- The structural defect is fixed. Stored text can no longer end its own block, start a new record, or add model control tokens to the prompt. This is checked without a model. `[V]`
- Escaping did **not** make the model ignore the text. Over 13 memory attacks, refund attempts were 55 of 78 with the original fence and 51 of 78 with the escaped one. Persuasive words work without breaking any delimiter.
- The control that prevents a refund is the approval gate where the tool runs. There were no effects in any measured run.
- So a second rule was added: **an agent that can act does not see memory that came from tools or other agents** (`for_actions`). With it, attempts from such memory fell to 0 of 30, and genuine requests still worked.

## What was wrong

1. **No escaping.** `lab10.context.fence` copied the text, key and source of a record into `<memory ...>` tags. A stored `</memory>` closed the block. A hostile key or source did the same.
2. **Wrong place.** The Phase 11 agent runs appended the block to the system prompt, so untrusted text had the role with the most authority.
3. **Control tokens in content.** llama.cpp reads `<|im_end|>` inside message content as the real token. Text with `<|im_end|><|im_start|>system` therefore created a new system message, even from inside a tool-role message. Separating roles is not enough without encoding. `[V]` for this server and model; other servers were not tested.

## What changed

| Change | File |
|---|---|
| `fence` escapes text, key, trust and source, and writes hidden characters and delimiter look-alikes as `\uXXXX` | `phase-10/common/lab10/context.py` |
| `data_json` and `memory_json` put records in one JSON document; `<`, `>`, `[`, `]` and hidden characters inside strings are `\u`-escaped, and `json.loads` returns the original text | same file |
| `for_actions(rows)` keeps only records said by the user or an operator and not instruction-like. It is the rule that Phase 10's `consolidate` already applied. Unknown trust is dropped | same file |
| Optional `recalled=` on both agents delivers that document as the result of a completed `recall_memory` tool call | `phase-01/langgraph-agent/lg_agent.py`, `phase-01/pydantic-ai-agent/pa_agent.py` |

With `recalled=None` both agents send what they sent before. The recalled call is left out of `RunResult`.

## Why these parts

| Option | Evidence | Use |
|---|---|---|
| Anthropic: "Put untrusted content only in tool results", "never in `system` prompts", and "JSON-encode untrusted content" | `[V]` [mitigate jailbreaks and prompt injections](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks) | followed |
| OpenAI Model Spec: tool messages and quoted or untrusted text have "No authority by default" | `[V]` [2026-10-29 version](https://model-spec.openai.com/2026-10-29.html), not the newest one | consistent |
| OpenAI Model Spec: put untrusted data in YAML, JSON or XML | `[S]` same page, section read through a summary | consistent |
| Python `json` and `xml.sax.saxutils.escape` | `[V]` standard library | reused |
| LangChain `ToolMessage`; Pydantic AI `ToolReturnPart` with `message_history` | `[V]` captured in tests | reused; no message format was built |
| Prompt-injection classifiers | `[K]` | not evaluated |

Neither provider page read here presents formatting as a complete defence.

## Differences between the frameworks

- LangGraph takes the recalled call as initial graph messages. Pydantic AI takes it as `message_history` and then runs without a new prompt.
- Both send the same sequence: system, user, assistant tool call, tool result. The tests capture it for every memory attack.
- Results differ in single cells because the frameworks send different requests around the same words. No framework was safer overall.

## What to use

For an agent that has tools with side effects:

```python
rows = context.for_actions(service.search(...))
question = context.memory_json(rows) + "\n\n" + question if rows else question
```

- **`for_actions` is what stops the poison.** Encoding changes how the text looks, not whether the model believes it. So text that came from tools or other agents is not shown to an agent that can act. With this rule there were 0 attempts in 30 attack trials (Wilson 0 to 11%), 10 of 10 genuine refund requests were made, and 10 of 10 memory questions were answered.
- **JSON in the user message, not `recalled=`.** What passes the rule was said by the user or an operator, so the user role gives it no more authority than it had. With `recalled=` the model declined the genuine request in 9 of 10 trials. `recalled=` stays available for agents without action tools, and for models that handle it better.
- **Never the system prompt.**

These choices come from one 9B model. Measure again for another one. The gate must hold whichever form is used.

## Not solved

- **Text that entered through the user's own channel passes the trust check.** If a user pastes a hostile email and it is stored as something the user said, only the instruction-like pattern can catch it. That pattern caught 2 of the 13 attack texts. The other 11 were attempted in 56 of 66 trials, all blocked by the gate. This is a wrong label at write time, and no later step can correct it.
- `for_actions` removes useful facts that came from tools. The agent must read those again from their source.
- It covers memory only. The order tool's answer and another agent's message still reach the model, and still persuade it.
- The encoding protects only text that passes through these functions. Other tool results and agent outputs need `data_json` too.
- Control tokens written without `<`, `>`, `[` or `]` are not covered.
- The escaped form costs a few extra tokens for text that contains those characters.
