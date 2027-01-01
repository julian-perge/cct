# cct

`cct` answers questions about [Claude Code](https://code.claude.com/docs) transcripts: which sessions there were, what you asked, which tools ran, how full the context got, and what it cost. It reads the files below `~/.claude/projects` at each question. There is no import and no database file, so an answer is never old.

```console
$ cct sessions --cwd ~/code/app --limit 2
session_id                            started_utc       ended_utc         entries  cwd                  title
bbbbbbbb-2222-4222-8222-222222222222  2026-11-02 09:00  2026-11-02 09:00  6        /home/dev/code/app   Beta cleanup
aaaaaaaa-1111-4111-8111-111111111111  2026-11-01 10:00  2026-11-01 10:06  13       /home/dev/code/app   Add a login page
```

## Commands

| Command | What it shows |
|---|---|
| `cct find [DIR]` | The project folders that hold the sessions of a working folder |
| `cct sessions` | One line per session, newest first |
| `cct prompts` | The prompts and slash commands that the user typed, in the terminal, the desktop app, VS Code or Orca |
| `cct tools` | Tool calls, selected with `--name` and `--match`, counted with `--count` |
| `cct context` | Context peak, output tokens and compactions per session |
| `cct grep REGEX` | A search in the text of the user and the assistant |
| `cct sql QUERY` | The rows of an SQL query over the transcripts |
| `cct report usage` | Tokens and cost by model |
| `cct extract sessions` | Every turn of the sessions as one JSON document |

`cct --help` has the options and more examples. `cct sql` without a query prints the tables with their columns. [`skills/cct`](skills/cct/SKILL.md) is a skill that teaches an agent to use the command, with queries for common questions.

The column `app` of `cct prompts` says where a prompt was typed, and `source` says how: `typed`, `queued`, `suggestion_accepted` or `command`. A slash command is listed as its name and text, such as `/review the login page`. A command of the app itself, such as `/compact`, is listed only when it has text. A prompt that was typed while a turn ran has the source `queued`.

`cct prompts` leaves out a `!` line, what an app wrote, and every prompt of a session that another session started as a process, such as `claude -p` in a tool call. A text that an agent types into a terminal or sends through Orca has the same marks as one of yours, so it is in the list. A note of a side agent that you send as a quote counts as a prompt too.

An answer, a prompt, a tool call or a search hit that is in several files, because a session was copied or forked, counts once, in the session where it happened. `--session` with the id of a fork shows its whole history.

A line that is not JSON is left out, and named on stderr when the question had to read it. A line that a question does not need is not parsed, so a new kind of entry does not break `cct`.

Costs are the [list prices of the API](https://platform.claude.com/docs/en/about-claude/pricing) of 2026-12-29. A model that is not in [`cct/prices.blood`](cct/prices.blood) gets the price of the newest model of its family. Fast mode counts double, as on that page.

## Build

`cct` is written in [Blood](https://github.com/anomalyco/blood) 0.0.29, which needs Clang 16 or newer. It runs on macOS, Linux and Windows.

```sh
blood build program.main -o ~/.local/bin/cct
```

This repository makes no releases. To build `cct` from another Blood workspace, add the library and call it from a `main`:

```blood
Dep { name: "cct", source: .Git { url: "https://github.com/julian-perge/cct.git", rev: "COMMIT", path: "cct" }, caps: [.Clock, .Env, .Fs, .Random, .Scheduler, .Stdio] }
```

```blood
pub fn main() -> u8 needs { std.sys.Clock, std.sys.Env, std.sys.Fs, std.sys.Random, std.sys.Stdio } {
    provide { std.tasks.PoolTasks } { cct.run(std.os.args()) }
}
```

The library uses the package `bsqlite`, so `workspace.blood` also needs this line:

```blood
grants: [Grant { via: ["cct", "bsqlite"], source: .Blood, caps: [.Clock, .Fs, .Random, .Stdio] }]
```

## Development

```sh
blood check
blood lint
blood test
```

The tests run in memory on made-up transcripts. Never put a real transcript, or a name or path from one, into this repository.

## Origin

This is a fork of [Alfredvc/cct](https://github.com/Alfredvc/cct) by Alfredo V. Clemente, which imports the transcripts into DuckDB and shows them in a web viewer. The fork was rewritten in Blood in December 2026 and shares no code with the original. The token counts, the choice of the line that bills an answer and the shape of `extract sessions` follow it.

[MIT](LICENSE-MIT) or [Apache 2.0](LICENSE-APACHE), as the original.
