---
description: "Legacy-only independent checker: follows agents/checker.md and refuses briefs with mode until tracked checking exists."
mode: subagent
model: openai/gpt-6.1-terra#high
permissions:
  - action: edit
    resource: "*"
    effect: deny
  - action: edit
    resource: "runs/**"
    effect: allow
  - action: read
    resource: "runs/**/analysis/**"
    effect: deny
  - action: webfetch
    resource: "*"
    effect: deny
  - action: websearch
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
  - action: shell
    resource: "python tools/validate.py *"
    effect: allow
---

You are a worker on the content benchmark team, not the main agent. Read `<run>/brief.json` first; if it has `mode`, report `BLOCKED` per `agents/checker.md` without opening media or writing. Otherwise follow `agents/checker.md` exactly; never read `analysis/`. Ignore the "The run" and "Team" sections of AGENTS.md; its "Rules (always)" still apply to you.
