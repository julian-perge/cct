# cct

Rust workspace for ingesting and querying Claude Code transcripts. `skills/`
contains the user-facing agent skills.

## Work

- Keep work on an isolated branch or worktree when the checkout is on `main`.
- Preserve the parser's round-trip behavior and the ingest database schema.
- A source change needs the matching test in the owning crate.
- Keep the existing YAML frontmatter and Markdown shape of files in `skills/`.

## Checks

Run the smallest command for the change:

```sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace --all-targets
```

For a Markdown-only skill change, check `git diff --check`, the frontmatter, and
the skill's named files and commands. Do not require a model call or a live
transcript database for a layout check.

## Agent boundary

- `CLAUDE.md` is an `@AGENTS.md` pointer; keep this file canonical.
- The `/jstack` skill is user-invoked. It must not call Copilot, Fusion, paid
  model routers, or external orchestrators.
- Do not edit `~/.claude`, `~/.codex`, `~/.copilot`, credentials, trust settings
  or transcript databases from this repository.
- Do not push or merge unless the user explicitly asks.
