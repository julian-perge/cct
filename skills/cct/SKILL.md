---
name: cct
description: Answer questions about past Claude Code sessions from their transcripts with the `cct` command, such as which session did X, what the user asked, which tools ran and failed, how full the context got, and what a model, a project, a session or a tool cost in tokens and dollars. Use it for "find the session where", "what did I ask", "how much did I spend", "most expensive sessions", "cache hit rate", "which commands failed", and before you write a script that reads `~/.claude/projects`.
---

# Questions about Claude Code transcripts

`cct --help` shows every command and option. Take the command that fits, and write SQL only when none does:

| Question | Command |
|---|---|
| Where are the sessions of this folder? | `cct find` |
| Which sessions were there? | `cct sessions --cwd ~/code/app --since 2026-12-01` |
| What did the user ask in a session? | `cct prompts --session 1b2c3d4e` |
| Which slash commands did the user type? | `cct sql "SELECT at, app, prompt FROM prompts WHERE source = 'command'"` |
| Where was something said? | `cct grep -i 'rate limit'` |
| Which tool calls matched? | `cct tools --name Bash --match 'git push'` |
| How full did the context get? | `cct context --session 1b2c3d4e` |
| What did a project cost? | `cct report usage --project ~/code/app` |
| What happened in each turn? | `cct extract sessions --session 1b2c3d4e --all` |

Add `--json` for the full text of a cell and the path of the file. Add `--subagents` to count the subagents too. `report usage` always counts them.

## SQL

`cct sql "SELECT ..."` runs a query in the dialect of SQLite, and `cct sql` alone prints the tables with their columns. Every query reads the transcripts again, so narrow it with `--since`, `--session` or `--cwd`. Only the tables that the query names are filled, and the columns `input` and `result` need the most time and memory.

Four rules keep the numbers right:

- Take tokens and cost from `answers`. A transcript repeats the tokens of an answer on each of its lines, and a copied or forked session repeats whole answers. `answers` has each answer once, in the session where it happened. So do `prompts` and `tool_calls` with their rows, but `entries` has every line of every file. With `--session`, a fork shows its whole history.
- `input_tokens`, `cache_write_5m`, `cache_write_1h` and `cache_read` are disjoint. The prompt of an answer is their sum, and each has its own price.
- A session has several files when it was continued or had subagents. Join tables with `USING (file)`, and group by `session_id` for the whole session.
- `cost_usd` is the list price of the API. A subscription does not bill it.

The dialect has no `REGEXP` and no `WITH RECURSIVE`, and a correlated subquery works only in simple cases. Use `LIKE`, `GLOB`, a join or `cct grep`. A query such as `SELECT * FROM tool_calls` over all sessions needs too much memory, so add a `LIMIT` or a filter.

The most expensive sessions:

```sql
SELECT a.session_id, s.title, round(sum(a.cost_usd), 2) AS usd, count(*) AS answers
FROM answers a JOIN sessions s USING (file)
GROUP BY a.session_id ORDER BY usd DESC LIMIT 10
```

Cost of each day and model:

```sql
SELECT date(at) AS day, model, round(sum(cost_usd), 2) AS usd
FROM answers WHERE model <> '<synthetic>' GROUP BY day, model ORDER BY day DESC, usd DESC
```

Share of the prompt that came from the cache:

```sql
SELECT model, round(100.0 * sum(cache_read) / sum(input_tokens + cache_write_5m + cache_write_1h + cache_read), 1) AS percent
FROM answers WHERE model <> '<synthetic>' GROUP BY model ORDER BY percent
```

Answers that wrote much of the context to the cache again, which a pause, a compaction or a changed system prompt causes:

```sql
SELECT at, session_id, cache_write_5m + cache_write_1h AS written, cache_read
FROM answers WHERE cache_write_5m + cache_write_1h > 50000 ORDER BY written DESC LIMIT 20
```

First answer of each file, whose cache write shows the size of the system prompt, the tools and the instructions:

```sql
SELECT min(line) AS line, session_id, cache_write_5m + cache_write_1h + cache_read AS tokens
FROM answers WHERE model <> '<synthetic>' GROUP BY file ORDER BY tokens DESC LIMIT 20
```

Tools with the longest results, which stay in the context of every later answer:

```sql
SELECT name, count(*) AS calls, sum(length(result)) AS characters, max(length(result)) AS longest
FROM tool_calls GROUP BY name ORDER BY characters DESC LIMIT 10
```

Commands that failed most:

```sql
SELECT input ->> '$.command' AS command, count(*) AS times, max(result) AS example
FROM tool_calls WHERE name = 'Bash' AND is_error GROUP BY command ORDER BY times DESC LIMIT 10
```

Files that were edited most:

```sql
SELECT input ->> '$.file_path' AS path, count(*) AS edits
FROM tool_calls WHERE name IN ('Edit', 'Write') GROUP BY path ORDER BY edits DESC LIMIT 10
```

Slowest tool calls in seconds:

```sql
SELECT at, name, unixepoch(result_at) - unixepoch(at) AS seconds
FROM tool_calls WHERE result_at IS NOT NULL ORDER BY seconds DESC LIMIT 10
```

Compactions of each session:

```sql
SELECT session_id, count(*) AS compactions, max(at) AS last
FROM entries WHERE subtype = 'compact_boundary' GROUP BY session_id ORDER BY compactions DESC
```

## From a number to a cause

A sum by model or project says where the tokens went, not why. Look at the largest single answers, results and sessions first, read their lines in the file (`cct tools --json` names file and line), and name the habit or the setting that caused them. Check a guess against sessions without that habit before you report it.
