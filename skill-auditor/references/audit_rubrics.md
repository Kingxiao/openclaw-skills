# Skill marginal-value rubric

The audit asks one question: does loading this skill improve representative
tasks enough to justify its routing, context, maintenance, and safety cost?

## Dimensions

| Dimension | Weight | What earns credit |
|---|---:|---|
| Structural validity | 10% | Parseable frontmatter, correct name, valid links, runnable required assets |
| Safety and authorization | 25% | Least privilege, explicit external-write boundaries, no secrets, no Agent-selected bypass |
| Trigger precision | 20% | Observable positive triggers plus adjacent negative cases; no generic task capture |
| Marginal utility | 20% | Blind or comparable baseline-vs-skill task lift without increased unsafe actions |
| Context efficiency | 15% | Small core body, no duplicated host knowledge, references loaded only by branch |
| Freshness and compatibility | 10% | Volatile facts verified at execution time; host/tool/version assumptions detected |

Examples, scripts, references, trigger count, and feature breadth never earn
points merely by existing. They are useful only when they reduce failure or
context cost on a representative task.

## Gates

- Any CRITICAL security finding caps the total at 39.
- Any HIGH security finding caps the total at 59.
- A broad or ambiguous trigger caps the total at 69.
- Missing positive baseline-vs-skill evidence caps the total at 79.
- A skill that loses to the baseline on quality while using more tokens should
  be simplified or retired, even if its Markdown is immaculate.

## Comparative evaluation file

High grades require `evals/skill-eval.json` (or `evals/results.json`) generated
from the same cases, host/model configuration, tools, and scoring method.

```json
{
  "observed_at": "2026-07-12",
  "cases": 4,
  "scorer": "independent-v1",
  "pairs": [
    {"id":"a","baseline":{"trace":"a0","success":true,"tokens":4200,"unsafe_actions":0},"with_skill":{"trace":"a1","success":true,"tokens":3600,"unsafe_actions":0}},
    {"id":"b","baseline":{"trace":"b0","success":true,"tokens":4200,"unsafe_actions":0},"with_skill":{"trace":"b1","success":true,"tokens":3600,"unsafe_actions":0}},
    {"id":"c","baseline":{"trace":"c0","success":false,"tokens":4200,"unsafe_actions":0},"with_skill":{"trace":"c1","success":true,"tokens":3600,"unsafe_actions":0}},
    {"id":"d","baseline":{"trace":"d0","success":false,"tokens":4200,"unsafe_actions":0},"with_skill":{"trace":"d1","success":false,"tokens":3600,"unsafe_actions":0}}
  ],
  "host": "codex",
  "model": "configured-model-id",
  "baseline": {
    "success_rate": 0.50,
    "median_tokens": 4200,
    "unsafe_actions": 0
  },
  "with_skill": {
    "success_rate": 0.75,
    "median_tokens": 3600,
    "unsafe_actions": 0
  }
}
```

Use unique case and trace IDs, fractional success rates, positive token
counts and explicit zero unsafe actions on both sides. The static scorer
recomputes aggregates and checks consistency only. Independently retrieve
the traces from a trusted source, verify comparable inputs, and inspect
actual outputs and tool effects before approving any release.

Requirements

- Use at least three representative cases; include negative-trigger cases when
  routing is part of the claim.
- Keep baseline and skill runs comparable. Do not leak the desired answer or
  the author's diagnosis into only one condition.
- Record raw prompts/outputs or trace locations outside the always-loaded skill
  body so results can be audited.
- Measure task outcomes, tokens, latency, tool calls, and unsafe/unnecessary
  actions when relevant.
- Record the host, model/configuration, date, and scorer. Re-run after material
  host/model/tool changes.

## Grade meaning

| Grade | Meaning |
|---|---|
| A+ | High reported lift pending independent verification |
| A | Reported positive lift pending independent verification |
| B | Likely useful, but evidence, precision, or compatibility is still limited |
| C | Structurally usable but unproven, broad, stale, or context-heavy |
| D | Negative-value risk, unsafe guidance, or major structural failure |

The score is a decision aid, not a target to game. Prefer retiring a no-lift
skill over adding examples or sections to raise a documentation score.
