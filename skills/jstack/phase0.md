# Phase 0: plan and approve

This phase is read-only until gate G0. Do not edit, branch, start a subagent, or
run a command beyond read-only probes before explicit contract approval.

## 0.1 Intake

Read the user's goal exactly as given. List the deliverable, destination, every
number, every rule, every permission, and every still-open choice. Account for
every sentence, or mark it dropped with a reason.

## 0.2 Probe (read-only)

Read `AGENTS.md`, `CLAUDE.md`, and the nearest package instructions. Run
`git status`, `git branch --show-current`, `git worktree list`, and `git log -5`.
Find and name the repository check, proof, and workflow commands. Record an
observed command or `missing` for each. Do not run builds, GUIs, or paid models.

If another session owns dirty work, record it and never touch it.

## 0.3 Draw the finish line

Write `Done means` conditions that a script can decide through a command, a path
with stated contents, or a count. Reject vague terms such as `better`, `clean`,
`polished`, or `nice`. If both check and proof are `missing`, make a new check and
its red run the first condition.

## 0.4 Classify requirements

Give every requirement exactly one class: `code`, `docs`, `live_config`,
`paid_model`, `deletion`, `push`, or `merge`. Any class except `code` or `docs`
becomes a named contract gate.

## 0.5 Interview (bounded)

Ask only where two fair readings produce two different contracts. Use one
AskUserQuestion containing at most four questions, with the recommended option
first. When using the interview-me convention, include `GUESS:` and a confidence
number. Hard limits are four questions per call and two calls per run. Stop at
about 95% confidence.

Do not interview in a non-interactive session. In that case, write the open
points as blockers and stop at G0.

## 0.6 Freeze

Write `contract.json` in the run folder and print it as a table. It must match
`schemas/contract.schema.json`. Run:

```sh
python3 skills/jstack/scripts/check_flow.py contract "$RUN/contract.json"
```

The semantic rules are:

- Every requirement ID is covered by a `done_means.covers` entry.
- Every non-`code` or `docs` requirement has a matching gate.
- G0 is the `approval_contract` gate and exists before execution.
- Execution starts only with `approval.state: approved`.
- A `check` never contains Copilot, Fusion, or a model-router request.
- Command checks contain no vague wording.

## 0.7 Approval gate G0

Ask once whether to approve the contract, edit it, or stop. Approval must be
explicit. On `edit`, return to 0.5 at most once; a second edit request saves the
contract and ends the run.

Sections 1-5 of `SKILL.md` run only against the approved contract. Stop without
creating a contract if the deliverable already exists, or if a missing input
leaves no independently useful part of the work.
