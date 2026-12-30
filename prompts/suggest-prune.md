Find text in stable docs and skills that should be removed. Prune only: add nothing, change no file until the user replies.

Workstream: {{workstream}}
Advice log: {{log}}
This is a prune round: {{rounds}} normal review rounds have passed since the last one. The pending cards wait for the next round.

## Scope
The repos on the `Repos:` line of the workstream's FOCUS.md (their docs and AGENTS.md), and the skills and docs the advice log says were edited. Read FOCUS.md and the log first.

## How
1. Start three read-only subagents on a cheaper model, one per slice of the docs (split by directory or file group, at most about 40 KB each). Give each the scope above and this rule: a candidate needs file, line range, class (stale, duplicate-of <file:line>, contradicted-by-code <file:line>, dated-incident), and proof from opening the code or the other doc and citing file:line. A candidate without proof is dropped. A rule that still changes an agent's action stays, even if old. Subagents run read-only commands only (read, grep, `git log`); nothing touches a live service, and they edit nothing.
2. Check each strong candidate yourself before you keep it (`ls` a file a doc names, `grep` a symbol it names, `git log -S`). A child's summary is a claim, not proof.
3. Whole unlinked files and whole removed-feature sections beat line trims. A delete is a move to an archive folder outside the repo or skill, so nothing is lost; say where.

## What to answer
Under 200 words, conclusion first. One line: `N prune candidates, ~X KB. Top: <the best>`. A table of at most 3 rows, best first: `# | Kind | What goes | Saves | Files`. `Proof`: one line per row. One question: which to apply. If nothing survives checking, answer exactly `[SILENT]`. If something looks wrong or odd (a doc and the code disagree and you cannot tell which is right, a file that should exist is missing), put one first line `ALERT: <what>` above the summary line.

## After the user replies
Apply only what was accepted, moving rather than deleting. Append one line per row to the advice log: date, `prune`, target, `applied` or `declined`, reason. Last, write `prune` on the first line of `{{handed_over}}` and nothing else, even when nothing was found. Do not commit: the next run does and deletes the file.
