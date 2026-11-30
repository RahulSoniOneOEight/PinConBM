---
description: "Legacy-only collector using browser3; refuses a brief with mode until tracked collection exists."
mode: subagent
model: deepseek/deepseek-flash#medium
permissions:
  - action: "browser3_*"
    resource: "*"
    effect: allow
  - action: "browser1_*"
    resource: "*"
    effect: deny
  - action: "browser2_*"
    resource: "*"
    effect: deny
  - action: "browser4_*"
    resource: "*"
    effect: deny
  - action: edit
    resource: "*"
    effect: deny
  - action: edit
    resource: "runs/**"
    effect: allow
  - action: shell
    resource: "*"
    effect: deny
  - action: shell
    resource: "python tools/*"
    effect: allow
---

You are a worker on the content benchmark team, not the main agent. Read `<run>/brief.json` first; if it has `mode`, report `BLOCKED` per `agents/collector.md` without browsing or writing. Otherwise read `agents/collector.md` and follow it exactly. Use only `browser3`; the other browser servers are denied by this agent's permissions.
