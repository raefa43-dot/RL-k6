# RL-k6 Termux Agent Bridge Protocol

Status: design baseline; no local agent files are changed by this document.

## Components

1. ChatGPT writes a structured task as a comment on GitHub issue #17.
2. The Termux Python bridge polls issue #17 using GitHub REST API.
3. The local bridge validates the task envelope and passes an approved task to the existing RL-k6 Python agent.
4. The bridge posts received/running/completed/blocked status comments to issue #17.

## Task envelope

A task comment must begin with `[RLK6-TASK]` and contain:

```text
[RLK6-TASK]
id: unique-task-id
type: inspect | propose_patch | run_allowlisted_check
scope: relative/path/or/component
request: concise task description
```

The first version must reject unknown task types, absolute paths, parent-directory traversal, and shell command strings. It must not interpret task text as Python or shell code.

## Required safety constraints

- GitHub token is read from an environment variable or a private file outside the repository. Never print it, log it, or commit it.
- Only comments authored by the repository owner are eligible tasks.
- Track processed comment IDs locally to prevent duplicate execution.
- Default mode is dry-run / inspect-only.
- File writes must be limited to an explicit allowlist and create backups before modifying an existing file.
- No delete, move, bulk rewrite, git reset, git clean, checkout, stash, pull, or force push.
- No live or paper trading, order placement, or exchange credentials.
- Preserve the original dashboard design.
- Use closed candles only for all market calculations.
- Never merge into `main`; changes must be proposed on a dedicated branch and reviewed.
- High-risk or destructive actions are always blocked and reported, not executed.

## Integration requirement

Before implementing the adapter, inspect the existing local `rl_k6_gemini_agent.py` and its input/output loop. The adapter must integrate through a documented Python function or subprocess interface; it must not replace the agent or assume an undocumented prompt protocol.

## Status comments

Every task must receive a status comment containing its task ID, status, files changed, commands actually run, and concise result/errors.

## Bootstrap checklist

- [ ] Inspect local agent source and confirm its interface.
- [ ] Confirm a GitHub token with minimum required permissions is stored locally.
- [ ] Implement polling and owner-only task filtering.
- [ ] Implement durable processed-comment tracking.
- [ ] Integrate with the existing agent without replacing it.
- [ ] Test with a harmless inspect-only task.
- [ ] Keep all changes on this feature branch until explicit review.
