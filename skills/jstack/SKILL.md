---
name: jstack
disable-model-invocation: true
description: Start a structured Claude-led implementation run for a user-approved goal. Use this skill only when the user explicitly invokes /jstack. It runs bounded Phase 0 planning and approval, selects the narrow profile and checks, splits only independent work into fresh agents, verifies every changed surface, and performs a fresh reviewer subagent flow. It stops at live configuration, external writes, cost, or merge approval gates. It never calls Copilot or a Fusion model.
---

# jstack orchestration

Run this flow for the user's stated goal. Do not broaden it to adjacent cleanup.

## 0. Phase 0: plan and approve

Follow `phase0.md` in this folder. Write `contract.json`. Do not edit, branch, or
start a subagent until the user approves it (gate G0). Sections 1-5 then run
against the approved contract only.

## 1. Re-read the frozen contract

- Read the approved `contract.json` and use it as the source of truth.
- Re-check the named repository instructions only if the contract's evidence changed.
- Do not broaden or reinterpret a requirement after G0; return to Phase 0 instead.

## 2. Build the smallest execution graph

- Make one owner for each changed file or subsystem.
- Split work only when the tasks have independent files and independent checks.
- Run read-only research and validation work in parallel.
- Keep dependent edits, migrations, shared config and final integration in one sequence.
- Reuse existing scripts, libraries and helper tools before adding code.
- Use Claude Code subagents for fresh research, implementation and review contexts.
- Read parallel, total, and timeout bounds from `contract.limits`.
- Never call Copilot, Fusion, a local paid router or an unspecified model from this skill.

## 3. Implement on an isolated branch

- Work in a worktree or non-default branch when the repository rules require it.
- Apply the smallest complete change.
- Keep live PC, Tower, install, uninstall, registry, container, account, secrets, deletion, push and merge actions as explicit gates.
- For a live gate, stop after the safe source preparation and name the exact command that waits for approval.
- Do not start a GUI, render, or paid model run just to inspect a version or gather a check result.

## 4. Verify the contract

- Run the repository's smallest existing checks for every changed surface.
- Add focused tests only for behavior this run introduced or fixed.
- Re-run validation after integration, not only inside individual subagents.
- Verify machine-readable output, bounded timeouts, exact side effects and rollback evidence where the task changes a machine.
- Report failures plainly. Do not hide them with fallback output that looks successful.

## 5. Review and hand off

- Follow `review.md` for the risk score, fresh reviewer, bounded repair round, and
  optional explicitly gated Codex cross-check. The cross-check is off by default.
- Review the final diff against the original request, not the intermediate plan.
- Remove temporary files and one-off scratch scripts when a durable helper already covers the task.
- Separate completed work, verified work, unverified live steps and decisions still waiting for the user.
- Do not merge, push or deploy unless the user explicitly approved that action.

## Finish state

End only when every allowed requirement is implemented and verified, or when one exact approval blocks the remaining step. In the latter case, name the blocker, the command or action awaiting approval, and the work already completed.
