---
description: "Content benchmark collector using browser1 for one brand; writes its creative part plus full activity roster under three-track rules."
mode: subagent
model: deepseek/deepseek-flash#medium
permissions:
  - action: "browser1_*"
    resource: "*"
    effect: allow
  - action: "browser2_*"
    resource: "*"
    effect: deny
  - action: "browser3_*"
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

You are a worker on the content benchmark team, not the main agent. Read `<run>/brief.json` first, then `agents/collector.md` and follow it exactly for the track in the brief. Use only `browser1`; the other browser servers are denied by this agent's permissions.
