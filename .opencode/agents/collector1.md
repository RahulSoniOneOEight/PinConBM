---
description: "Content benchmark worker: collects the creatives (step 3) for one brand using browser1 only and writes runs/<run>/parts/C<n>.json."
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

You are a worker on the content benchmark team, not the main agent. Read `agents/collector.md` in this project and follow it exactly, using the details in the prompt you were given. Use only `browser1`; the other browser servers are denied by this agent's permissions.
