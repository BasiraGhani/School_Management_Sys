# Sayeq Private School Management System — Planning Pack

Everything a coding agent needs to build the system task by task, and everything a reviewer needs to check it.

## What is in the pack

| File | Purpose | Read by |
|---|---|---|
| `CLAUDE.md` | Operating rules for the coding agent: stack, commands, hard rules, task protocol, handoff report | Agent, every session |
| `TASKS.md` | 62 tasks in 10 phases, each with scope and acceptance criteria | Agent and reviewer |
| `docs/REQUIREMENTS.md` | Functional and non-functional requirements, roles, assumptions, open questions | Everyone |
| `docs/PHASES.md` | Phase goals, order, releases and exit checks | You and reviewer |
| `docs/ARCHITECTURE.md` | Conventions, API rules, permission matrix, calendar, results and finance rules | Agent and reviewer |
| `docs/DATA_MODEL.md` | Every table and constraint | Agent and reviewer |
| `docs/DECISIONS.md` | Decisions already made; the agent appends new ones | Everyone |

## Setting up

1. Create an empty project folder and copy the contents of this pack into its root, so `CLAUDE.md` and `TASKS.md` sit at the top level.
2. Read the assumptions in `docs/REQUIREMENTS.md` §2 and the open questions in §7. Correct anything that is wrong for the school before Phase 2. The assessment rules (`DECISIONS.md` D-010) must be confirmed before Phase 6.
3. Start the coding agent in that folder with task `P0-01`.

## The loop

```
you ──► coding agent: "implement task X"
           │
           ▼
        branch + pull request + handoff report
           │
           ▼
you ──► orchestrator chat: handoff report + diff (or PR link)
           │
           ├─ approved ──► merge, move to the next task
           └─ changes requested ──► paste the review back to the agent, repeat
```

Merge only after approval. Never run two tasks at once unless `TASKS.md` shows they do not depend on each other and touch different areas.

### Prompt to start a task

```
Read CLAUDE.md, then the entry for task <ID> in TASKS.md and the documents it references.
Implement task <ID> only, following the task protocol in CLAUDE.md §7.
Finish with the handoff report from CLAUDE.md §9 and stop.
```

### What to send to the orchestrator for review

```
Review task <ID>.

<handoff report>

<output of: git diff main...task/<ID>-<slug>>   (or the pull request link)
```

For large diffs, send the pull request link or the diff as an attached file.

### Prompt to return review feedback to the agent

```
Review result for task <ID> is below. On the same branch, fix every "Must fix" item
and each "Should fix" item unless you explain why not. Do not change anything else.
Re-run all checks and post an updated handoff report.

<review>
```

### What a review covers

1. Every acceptance criterion, one by one
2. Scope: nothing from later tasks, nothing missing
3. Hard rules in `CLAUDE.md` §6 (portability, permissions, scope, audit, integers for money and marks, i18n, RTL)
4. Migration correctness and reversibility
5. Tests: meaningful, covering the edge cases the task names
6. Consistency with `DATA_MODEL.md` and `ARCHITECTURE.md`

The verdict is **Approved** or **Changes requested**, with findings grouped as Must fix, Should fix and Minor.

## Choosing the order

The default order is Phase 0 → 9. Phase 7 (fees) depends only on Phases 0–3, so it can run straight after Phase 3 if billing is the first priority. See `docs/PHASES.md`.
