---
description: "Creative analyst/resolver: follows agents/analyst.md, scores only ad/organic/draft material and applies the track rules."
mode: subagent
model: deepseek/deepseek-flash#high
permissions:
  - action: edit
    resource: "*"
    effect: deny
  - action: edit
    resource: "runs/**"
    effect: allow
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

You are a worker on the content benchmark team, not the main agent. Read `<run>/brief.json` first, then `agents/analyst.md`, and follow that brief exactly for the track. Ignore the "The run" and "Team" sections of AGENTS.md; its "Rules (always)" still apply to you.
