---
name: workstream-closeout
description: "Use when harvesting sessions or closing out workstreams."
---

# Workstream Closeout

Run only on an explicit user request. Never suggest it. Choose exactly one mode before acting:
- **Whole-workstream closeout** ("close out <slug>", `/workstream close`, or a bare skill call inside
  a linked workstream): phases **1 Assess → 2 Harvest → 3 Archive**, including every listed session
  and `hermes project archive`. A bare call treats the workstream as inactive, especially when every
  other session started ≥ 1 day ago; say so in phase 1. The per-phase approval stops still apply.
- **Single-session closeout** ("close this session", "close out session <id>"): phases **2 Harvest →
  3 Archive** for exactly that session. Skip assessment and never archive the workstream/project.
  An additional request to learn, write an SOP, or update docs does not widen this scope.
- **Harvest only** (any session, no workstream needed): phase 2 alone; ask where to write the output.
- **Plugin-dispatched harvest** (the prompt names a source session id and a signal path, sent by the
  workstreams panel button): the dispatch prompt IS the explicit user request, so the per-phase
  approval stops do not apply. The source session is given (skip 2.1); run phases 2.2–2.6 for exactly
  that session, stop after 2.6, commit only your own session file (never the snippet cards, which stay untracked until reviewed), never archive/edit FOCUS.md, and write the signal file last
  only after verification passes (see 2.7).

Stop for user approval after each phase, except in plugin-dispatched harvest. Never infer
whole-workstream scope from the word "closeout"
or from a linked project; project archival requires whole-workstream mode.

## Core definitions
The **pipeline** is the session record: what happened, in order, with its findings.

A **snippet** is a set of facts about one goal: which calls work for it, what each shows,
and which calls fail. It is smaller than its pipeline lines and adds nothing new to them.
It is not a procedure: the agent using it decides what to run, skip, and in what order.
Ordering between goals stays in the pipeline. A snippet is not automatically a skill.

A **rule card** is one lasting rule or preference the user stated, in the user's own words. It is
the only card that is not about calls (2.5).

The acceptance test for a snippet: an agent given only the goal and the snippet makes a correct call on
its first try and none of the listed wrong ones.

## Scope
Closeout cares about the **harvest results** it produces (`harvest/`), nothing else. Git state of
repos and project files is out of scope: do not run `git status` on them, edit them, or commit them.
Only when the user closes out a **whole project** do the project files come into scope.
The commits closeout makes are the generated harvest files (phase 3); in plugin-dispatched mode the chat commits only its own session file.

## 1. Assess
Whole-workstream closeout only; skip for harvest-only or single-session runs.
Skim `FOCUS.md` and `backlog.md`. Most open items can be ignored; the few critical ones are already
tracked in FOCUS.md or another doc. Mention a critical item only if it is untracked. No gate on phase 2.

## 2. Harvest — raw extraction only
Purpose: record the session as a pipeline, then extract goal + right/wrong-call snippets
and the user's rules.
Outputs go in a new `harvest/` dir inside the workstream (or the dir the user names). Never
edit or commit the workstream's existing files (FOCUS, notes, handoff), and do not create SOPs,
scripts, caches, or other artifact types here. SOP/skill/doc synthesis is a later review task.
```
<workstream>/harvest/
├── <date>-<title-slug>.md   one per session: pipeline section + extraction report
└── snippets/                cards
    ├── <slug>.txt           one goal each: correct and wrong calls as facts
    └── <id8>-rule-<slug>.txt  one user rule each (id8: first 8 characters of the session id after `local-`)
```
`<date>` is the session start (YYYY-MM-DD); `<title-slug>` is the session's generated title
(`sessions.title`), lowercased, hyphenated, ≤ 60 chars. The session id goes inside the file.
One clean subagent per session can extract in parallel; each writes only its own session file.
Never write a credential into the harvest: mask it (`***`) and grep the harvest files before finishing.
Record what happened, nothing more. Add no field, label, or analysis that this skill does not define.

### 2.1 Find sessions
Query `~/.hermes/state.db` read-only; queries in `references/state-db-session-queries.md`.
- Close out: sessions whose `cwd` is the workstream dir.
Show the list; the user confirms or adds sessions.

### 2.2 Read a session
`python3 <this skill>/scripts/dump_session.py <session_id> --out $W` with
`W=~/.hermes/cache/scratch/closeout-<session_id>` (scratch files live there, never in `harvest/`).
It writes `$W/index.txt`, `$W/turns.txt` (full USER/ASSISTANT text; index lines are cut at ~120 chars,
so read this for user intent and the final answer, never query the DB for it), `$W/user.txt` (every
message the user typed, with its `#id`, including those compaction removed from the other files), `$W/suspects.txt`
(calls with an error status, empty output or error words: ✗ candidates, not verdicts) and one file per
call, `$W/calls/CALL-<n>.txt` (subagents `A<k>CALL-<n>.txt`), holding the full arguments and result.
`index.txt` has one line per USER / ASSISTANT / CALL#n / RES#n (RES#n answers CALL#n; parallel
results arrive out of order); a CALL line shows only the command's first line or path + size, and a
RES line its first chars plus `(+N chars)`. Subagents follow as `## SUBAGENT A<k>` with lines
prefixed `A<k>`. Read `index.txt` whole, line by line; never draw from a summary. Open a call file
only when its stub cannot tell you what the call did or showed, and always for the calls that go into
a snippet.

**Read budget.** Plan from the index and `turns.txt` first: mark which episodes will have a ★ and a
snippet, then open only the calls those snippets cite, plus `suspects.txt` entries whose stub is
unclear. A session with 100 calls should need about 10-20 call files. Never open `·` calls (doc
fetches, `ls`, exploration greps): they are one tree line from the stub. Do not run extra commands to
verify a claim: mark it `?` and list it as unconfirmed in the Outcome. Fold noise turns (trigger
tests, "reply OK", one-off status queries) into one `·` line. A read-only research episode usually
yields no snippet. For long sessions a cheaper-model subagent may draft the tree; the main session
keeps the ★ checks and the snippet decisions.

### 2.3 Write the session file
The session file `<date>-<title-slug>.md` holds:
````
# <session title>
`<id>` · <date> · Legend: workstream-closeout `references/pipeline-legend.md`
Goal: <one short, accurate sentence>

```
├── E1 <sub-goal>                          ✗
│   ├── ✗  <call, short>                   → <result, short>
│   └── ↻★ <call, short>                   → <result>
├── ★  U2: <what the user asked or decided, rewritten>
└── E2 <sub-goal>
    └── ★  delegate_task: <task>           → <result>
        └── A1 <subagent task>
            └── E1 <sub-goal>
                └── ★  <call, short>       → <result>
```

Outcome: <what the session concluded, with key numbers; what it left unconfirmed>

```
★ path E<k> <sub-goal>
  1. <where>: <exact command or tool call>
★ path E<j> ...
```
````
- **Goal and user turns are rewritten, not quoted.** User messages can be vague or misleading.
  Write what the user wanted in one short sentence, with the real names found in the session.
- **Every later user turn is a step** `U<k>` with a marker, like a call. One line per statement
  when a turn mixes requests and claims. The user can be wrong, so mark by evidence:
  - A request or decision: ★ if the answer needed it, · if not, ✗ if a result showed it was
    based on a wrong premise.
  - A claim about facts (a cause, how a system behaves): ✗ if a result contradicts it, `?` if no
    result checked it, else ★ or · like any step.
  - A user correction makes an agent line ✗ only if it is about intent or a result confirms it.
  - Rows starting `[ASYNC DELEGATION` or similar system notices are not user turns.
- **Subagents** (`## SUBAGENT A<k>` in the dump) are drawn under their `delegate_task` line as
  `A<k> <task>`, with their own episodes and markers.
- **E** = episode: consecutive steps serving one sub-goal. New sub-goal → new E. An E with no ★
  gets ✗ on its line.
- One line per call. A call that ran several commands with different outcomes gets one line per
  command.
- Tree lines are short. Exact commands appear only in the ★ path, in order, including ★ user
  steps (`user: <decision>`) and ★ subagent steps.
- A ★ result names the value that drove the next step, not just a count: `list services →
  no photo-sync; the service is photo-uploader → E4`. A ↻★ also names what changed from its ✗.
- **Where** in each ★ path step: the host and how to reach it (`hostname (ssh username@hostaddress)`,
  `mac (admin)`), a tool server (`SigNoz MCP`), or `user`.

**Legend**: markers ★ ✗ · ? ↻ ×N are defined in `references/pipeline-legend.md`. Read it
before marking; pipeline files cite it instead of copying it.

**Check the ★ steps** before writing the ★ paths.
- A ★ needs a result that worked: a failed result is ✗ (or ·), never ★, even when it taught something.
- Each E with a ★ has its own answer and its own `★ path E<k>` block, in session order. Inside an E,
  when its ★ steps form more than one branch (parallel checks, subagents), end each branch's last ★
  line with what used it, by tree label: `→ E4`, `→ A1 E2`, `→ Outcome`. A single pass needs no
  labels. A ★ that nothing later used is not ★. The user turn that set the E's goal is its first ★
  path step (`user: <decision>`), not a separate branch.
- An E with no ★ gets ✗ on its E line. Count them before finishing.
- Child steps of an E: `├──` for each, `└──` for the last only. User turns that open an E sit at
  the top level, before it; later user turns number on as U<k>, never `U-oob`.

### 2.4 Extract snippets
Work from the finished pipeline. One snippet per goal; every snippet uses the format below.
- **Episode goal:** each E with a ★. Goal = the E's sub-goal, with the session's real names.
  An E with no ★ gets no snippet. Its ✗ calls go to the snippet of an E whose ★ reached the
  same goal; otherwise they are dropped.
- **Generic goal:** a ✗ that would fail the same way in any task (e.g. shell quoting). Goal is
  written without the task's names. Needs a working way to the same goal in the session;
  without one, no snippet. If a snippet with the same goal already exists in this session,
  add a line to it. Do not dedupe across sessions; merging is `workstream-review`'s job.

**Which ✗ become `no` lines.** Record a ✗ only when its result does not show the fix: the
result misleads (empty, zero rows, a count that looks fine, apparent success) or the fix
needs a fact the error does not give (which account, which PATH). Skip errors that name
their own fix (unknown tool name, bad or missing argument, typo, schema error).

**Which lines are worth keeping.** A line (`ok` or `no`) stays only if it passes one of:
- it failed in a way that hides the fix (the `no` rule above);
- it holds something an agent could not guess: an exact name, account, path, filter, ID
  mapping or command shape that is not in the tool schema or obvious docs;
- it was costly to find: several attempts, a long run, or a risky action.
Drop the rest: calls that worked first time, are cheap to redo and teach nothing new (read a
known doc, `df -h`, `pm2 status` once access works). Drop session-only IDs (PIDs, question
text, delegation goals) and how a code fix was applied. A snippet left with no line is not
written; list the E as skipped in the report.

A snippet contains only facts:
- `ok` — a ★ call. Its `→` line names the kind of information it shows (`job summaries`,
  `log paths`), never the session's findings (`43 files`, `errors=1 at 15:01Z`); those stay
  in the pipeline.
- `no` — a ✗ call with the same goal. Keep only the part that caused the failure; add a short
  `(cause)` only if it is not obvious. Its `→` line is the error, or for a misleading result
  the output and what contradicted it (`prints 0 while the log has "job failed"
  lines`); no other values. Wrong calls with the same result share a line, joined by `|`.
- `needs` — another snippet whose fact a call depends on (login, PATH). Drop that part (the
  ssh/PATH prefix) from this snippet's calls.

Rules:
- Facts are unordered. No steps, reasons, branches, gates, limits or findings.
- Add nothing that is not on the E's pipeline lines or in their calls and results.
- Take calls from `$W/calls/CALL-<n>.txt` (full, uncut; `A1CALL-<n>.txt` for subagents). The index stubs are cut.
- Trim, never replace. Drop wrappers and arguments that are obvious or a default (tool_call
  wrapper, free-text context, limits, timeouts, print headers); keep every part that is the
  lesson (account, PATH, exact name, filter). Never swap a command for a different one, even
  an equivalent one. A call that bundles several commands may be split into one `ok` line per
  command whose result was used; drop commands a result showed broken.

Template, `snippets/<slug>.txt` (keywords start the line; continuation lines are indented):
```
goal    <one line>
needs   <other snippet slug>                     (optional)
source  <session file name> · E<k> [E<k>] · CALL#a b c

ok  <call>
    → <what it shows>

no  <failing part>   |   <another with the same result>   (<cause>, optional)
    → <error or misleading output>
```

### 2.5 Extract user rules
Read `$W/user.txt` whole and judge each message by its meaning, not by keywords. Write one rule card
for each statement that should also guide work after the current request:
- a rule, preference or standing decision ("my preference is…", "rule: …", "always get approval before…");
- a correction that says how the work should be done in general, or that an existing rule was missed;
- a design principle, also when it comes inside a request ("implement it, and remember it's better to…");
- the reasoning behind a choice, when the same reasoning would settle a similar choice later, even if the
  choice itself was for this task only ("pin that library, because its next release breaks our build"). The
  card's `rule` is then the reasoning, not the choice.

No card for a request, a question, an approval, a fact about the current state, or a choice that ends
with the task ("deploy to host X", "squash these commits", "one worker only for now"). No card for what the
feature being built must do ("update the location from the map call"): once built, the code holds it.
A word like "rule" or "prefer" is not enough: "add a rule to ignore log files" asks for a config entry.
If the user states the same rule twice, write one card and quote the clearest wording. The keep rule of
2.4 does not apply: a rule card needs no ★ and no call. When you cannot tell whether a statement is
lasting, write the card with `scope unsure`.

A user sentence is often a short reaction, and its meaning sits in what it reacts to. So for each card:
1. Read the exchange, which `turns.txt` may lack after compaction:
   `python3 <this skill>/scripts/dump_session.py <session_id> --around <#id>`.
2. Look through the rest of `user.txt` for other messages about the same point: an earlier hint, a repeat, a
   correction of the agent's next answer. They belong on the same card, not on separate ones.
3. Find the agent's mistake: which assumption, comparison or habit did the user reject? Name the reasoning,
   not only the action.

Use this session only. Never open another session or a doc to complete a card; connecting it with older
rules is the job of Suggest edits. Someone who never saw the session must understand the card alone.

```
rule      <the rule in one plain sentence; add no reason or condition the user did not give>
quote     "<the user's exact words, typos included; cut with … >"
          "<another message on the same point>"                              (optional, one per line)
scenario  <the situation it was said in: the goal, the things involved and the facts the session shows about
          them (kind, value, amount, distance, how easy to get)>
before    <what the agent had done or proposed, with its concrete names and numbers>
mistake   <the assumption or reasoning the user rejected> | none: user's own initiative
why       "<the user's reason in their exact words, from any message of this session>" | not stated
after     <what the agent changed, with commit or file if any> | nothing yet
scope     general | <project or activity it covers> | unsure
ref       <full session id> #<message id> [#<message id>]
source    <session file name>
```
`scenario`, `before`, `mistake` and `after` come only from this session, at most three lines each. Do not
guess a missing reason: `not stated` tells the next stage to look for it. Look for the reason in all of
`user.txt`, since the user often gives it earlier or later than the rule. A reason the agent gave is not the
user's reason, unless the user agreed with it; then write `agent's, user agreed: …`.

### 2.6 Verify extraction
- Every message in `user.txt` was judged; each `quote` part is found word for word in `user.txt`,
  and each rule card's `scenario`, `before`, `mistake` and `after` match its
  `--around` output. No two rule cards are about the same point.
- Every E with a ★ has a snippet, its facts are in another snippet with the same goal, or it
  is listed as skipped by the keep rule.
- Every `ok` comes from a ★ call and every `no` from a ✗ call cited in `source`; each call
  is the `state.db` call, only trimmed or split as 2.4 allows.
- Every ✗ whose result misleads or hides its fix is a `no` somewhere, or its E has no ★.
- No call snippet holds a finding, step order, or text that is not in its pipeline lines.
End the session file with `## Extraction report`: snippets made, rule cards made (or `no user rules`), ✗ and E's skipped (with the
rule), rules hard to apply. Do not run the recorded commands, merge across sessions or update
skills as part of extraction.

### 2.7 Dispatch signal (plugin-dispatched mode only)
When the dispatch prompt names a signal file, write that file as the very last step, only after
2.6 passes. It must contain exactly the JSON object the prompt gives (the `ok`, `sourceSessionId`,
`harvestSessionId` and `jobId` values from the prompt). Never write it if verification failed or if
you stopped early; report the failure in the final answer instead. Commit only your own session file, never the snippet cards. Do not archive any
session or project, or edit FOCUS.md in this mode; the plugin archives after the verified signal.

## 3. Archive
After the user approves the harvest:
1. Commit only the generated files: `git add <workstream>/harvest` and commit just that path
   (credential grep first). Leave every other file, staged or not, untouched. If the dir is not in
   a git repo, skip and say so.
2. Unfinished work stays where it already is; do not move it or touch project files.
3. Dry-run first and show the exact session list. For **single-session closeout**, narrow with
   `--title <unique substring>` (or a tight `--after/--before` window) and require the dry run to
   contain only the harvested session:
   `hermes sessions archive --cwd <dir> --include-open --title <unique substring> --dry-run`.
   Repeat with `--yes`, then rerun the same dry run and require "No sessions match". Stop here:
   **never run `hermes project archive` for a single-session closeout.**
4. For **whole-workstream closeout only**, archive all listed sessions with
   `hermes sessions archive --cwd <dir> --include-open --dry-run`, then `--yes`; rerun the dry run
   and require "No sessions match". Without `--include-open`, sessions never formally ended are
   silently skipped. Archiving hides sessions; nothing is deleted.
5. Only after whole-workstream session archival succeeds, run `hermes project archive <slug>`
   (restorable with `hermes project restore`). Archive the current session last if it belongs.
Consolidating pipelines/snippets into revised procedures and skill/doc edits belongs to
`workstream-review` (draft), run as a separate request **after phase 3 finishes**, never between
harvest approval and archival. Its destination and format need their own approval. Evidence stays traceable.

## Pitfalls
- Summaries hide errors, e.g. a query that used the user's informal service name instead of the real one.
- Record calls as made (wrong names, hardcoded versions); fixing them is a later phase.
- If one pattern returned 0 and a looser one returned N, check the result line before you mark it ★.
