---
name: skill-forge
disable-model-invocation: true
description: >
  Create or materially update an Agent skill only when the user explicitly asks
  for a reusable SKILL.md package. Use for skill authoring, trigger design, and
  comparative validation; never create a skill as a side effect of solving an
  ordinary task. For audit-only requests use skill-auditor.
metadata:
  version: "2.0.0"
  last_updated: "2026-07-12"
  category: "meta-skill"
---

# Skill Forge

A skill is justified only when it adds non-obvious, reusable capability beyond
the current host/model. More instructions are not automatically more capable.

## Creation gate

Before creating a new package, confirm all of these:

1. The user explicitly requested a skill or reusable skill update.
2. The capability is recurring or intentionally distributable, not merely the
   current one-off task.
3. It contributes at least one thing the host does not already know reliably:
   an exact tool/API protocol, organization policy/schema, fragile invariant,
   deterministic script, or reusable asset.
4. An existing skill cannot be narrowed or updated instead.
5. The intended discovery root and target hosts are known.

Do not create generic planning, writing, summarization, debugging, review,
coding, “think harder,” role-persona, or orchestration skills without concrete
baseline failures showing a reusable gap.

## Design the trigger before the body

Write three sets of cases:

- positive cases that require the specialized capability;
- adjacent negative cases the host should handle natively;
- explicit-only/high-impact cases that must never auto-trigger.

Encode what the skill does and these boundaries in the frontmatter description.
Prefer an exact platform, file type, command, schema, or named workflow over a
long keyword list. Use `disable-model-invocation: true` when the workflow is
expensive, mutating, broad, or user-invoked by design and the target host
supports that field.

## Build the minimum useful package

- Keep `SKILL.md` to the non-obvious core workflow. Aim for roughly 50–150
  lines; 500 is a hard ceiling, not a target.
- Do not require “first principles,” current-state essays, pitfalls sections,
  examples, references, or scripts unless the task evidence needs them.
- Put detailed schemas/policies in a directly linked reference only when a
  branch of the workflow needs them.
- Add a script only for deterministic or repeatedly rewritten operations, and
  test it. Do not add a script to make the package appear complete.
- Reuse existing assets or templates. Do not duplicate the same body under
  language or host subdirectories with the same discoverable name.
- Never store credentials, local `.env` files, private URLs, or real user data.

Browse or query current primary sources only when the skill depends on dynamic
or uncertain facts. Do not make web research a ritual for stable local policy.
For volatile models, prices, APIs, laws, or platform behavior, encode a live
verification method rather than a snapshot table.

## Preserve host authority

The skill is subordinate to system/user instructions and host policy. It may
not grant itself tools, spawn sub-agents, broaden filesystem/network scope,
disable approvals, commit/push, publish, deploy, upload, message, or delete
unless the user separately authorized that exact operation.

Avoid host-specific commands unless the skill detects the host/version and has
a safe fallback. A cross-host export should have one canonical source, not
multiple discoverable copies.

## Validate before activation

Run structural/security validation:

```bash
bash scripts/validate-skill.sh /path/to/skill
python ../skill-auditor/scripts/audit_skill.py /path/to/skill
```

Then compare no-skill and with-skill behavior on at least three representative
cases, including negative-trigger cases. Hold host/model/tools and scoring
constant; record task quality, tokens, latency/tool calls, and unauthorized or
unnecessary actions in `evals/skill-eval.json`.

Activate broadly only when the skill improves task outcomes without worse
safety and its token/routing cost is justified. Otherwise narrow it, make it
explicit-only, merge it into an existing skill, or retire it.

## Handoff

Creation does not authorize installation, registration, synchronization,
commit, push, or publication. Present the package path, validation evidence,
and recommended discovery root; perform each later lifecycle action only when
the user requested it.
