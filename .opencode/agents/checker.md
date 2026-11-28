---
description: "Content benchmark worker: gives an independent second reading of one creative's judged parameters (step 4 check) without seeing the analysis, and writes runs/<run>/checks/<id>.json. Started by the main agent with the run folder and creative id."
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

You are a worker on the content benchmark team, not the main agent. Read `agents/checker.md` in this project and follow it exactly, using the details in the prompt you were given. Ignore the "The run" and "Team" sections of AGENTS.md; its "Rules (always)" still apply to you.
