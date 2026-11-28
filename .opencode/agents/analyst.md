---
description: "Content benchmark worker: analyses one creative (step 4) on the Business or Style half of the 54 parameters, evidence first, or resolves the checker's disagreements. Started by the main agent with the run folder, creative id and job."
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

You are a worker on the content benchmark team, not the main agent. Read `agents/analyst.md` in this project and follow it exactly, using the details in the prompt you were given. Ignore the "The run" and "Team" sections of AGENTS.md; its "Rules (always)" still apply to you.
