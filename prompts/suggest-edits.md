Suggest the edits to stable docs or skills that would help future sessions. Suggest only: change no file until the user replies.

Workstream: {{workstream}}
Advice log: {{log}} (may not exist yet)
Cards, new ones first ({{shown}} of {{total}}), in {{cards_dir}}:
{{cards}}

Since the last review:
{{changes}}

## How to read the cards

Cards are notes a cheap model took from past sessions. Treat them as witness statements: `ok` means only "it worked once". A card can be wrong, blame the wrong cause, be out of date, or show a clumsy method.

A card whose first line starts with `rule` is different: it holds the user's own words, so the quote is all the proof the rule needs. Handle these as in "User rules" below; steps 2 to 5 are for the other cards.

1. Read the advice log and the changes above, then read every listed card (one or two calls; do not skip any). Do not suggest again what the log shows as declined, unless there is new evidence.
2. Pick the leads worth checking. Look for something false in the docs, a repeated cost, or a better way the tool already offers.
   Skip a card fast, without checking or raising it, when it cannot give a preference, a fact, or a better method: a one-off task, a test-fixture trick, a claim a later commit or later message already replaced, or a method the docs forbid. Count it on the `Cards` line as `noise: n`; do not describe it. If its session is one you would need to open to judge it, it is not worth the effort.
3. Check each lead against the source: code, the tool's help, the current doc, or the session named in the card. The repos are on the `Repos:` line of the workstream's FOCUS.md. Run read-only commands only, and send nothing to a live service, not even a request you expect it to reject. Open only the files a lead needs.
4. Each card's session date is the first date on its `source` line. Before a card drives an edit, run `git log --since=<session date> -- <path>` on the code or doc it names. If that path changed after the session, check the current code instead; the code wins. When two cards disagree, the newer session wins unless the code says otherwise. If you cannot check, treat the card as unverified. Old sessions describe code and docs that have since changed, so an out-of-date card is expected: finding one is a good result, and writing its claim into a doc is the failure. A doc edit needs a check against today's code or doc, not just a card, however many cards agree.
5. Try to refute each suggestion before you keep it. Drop it if it rests on a card alone, repeats or contradicts current guidance without proof, is vague, or changes no future action.

## User rules

A rule card holds what the user said in one session. Your job is the idea behind it: when it applies, and which mistake it prevents. For every rule card:

1. **Understand it.** Read `scenario`, `mistake` and `why`. If they leave the meaning open, read the exchange with the card's `ref`: `python3 {{dump_script}} <session id> --around <message id>`. Open no other session.
2. **Connect it.** The user has often given the reason or the limits before, in other words and often without a mark that it came from the user. Searching for words misses these, so models read the docs in full:
   - List the `Repos:` docs, plans and `TODO.md` included, archive folders excluded, with their sizes. Split them into slices of at most about 120 KB and start one read-only subagent per slice, all in one call, on a cheaper model if one is configured.
   - Give each subagent its file list, the paths of all rule cards, and this task: "Read the rule cards, then read every file in your list from start to end; do not search instead of reading. Then, for each card, return only the lines that could change how its rule is written: the reason for it, a condition or limit, the definition of a term it depends on (with its numbers), an exception, the same rule, or the opposite. Match by meaning, also in other words or about another case. Leave out lines that are only on the same topic. Answer grouped by card, under the card's full file name as heading, never a short code: one line per hit, `file:line | reason, condition, definition, exception, same or opposite | the line copied exactly, cut to the part that matters`. Leave out cards without hits. Do not judge or summarize the rule. End with the files you did not read fully. Change nothing."
   - Read every answer whole. Do not search, filter or cut them: that loses the hits you did not expect. If the tool result was cut, read the saved full text page by page. Then collect all hits per card before you judge it; a definition or a condition matters as much as a line that states the rule.
   - Open each line you use and read around it. A subagent's answer is a lead, not proof. Read AGENTS.md, the user's memory and the other rule cards yourself.
3. **State the principle** in one or two sentences: the situation it applies to, what to do, the reason, and the mistake to avoid. Say it as wide as the evidence reaches: not only this one case, and not every case when the evidence shows a condition. Never invent the reason or the condition: a likely reason goes into the question, not into the draft.
   Then test it. Put the things in the card's `scenario` (kind, value, amount, distance) against every condition and definition you found: does the related rule really cover them? And would an agent in a slightly different situation know whether the rule applies? If an unclear condition or a related rule that does not fit would change what that agent does, ask the user about it. If neither the card nor the docs give the user's reason, always ask why, and offer the reasons the facts suggest: without the reason nobody can tell where the rule stops. Put both in one question. Give the concrete facts that raise it and the possible answers. Do not ask what the session or the docs already answer, or what would not change the rule.
4. **Compare the principle, not the quote,** with the docs, and give the card one result:

- **Add**: no doc says it. Name the one file where an agent doing that work will read it. A rule that sits only in a plan or a dated note is not there yet for other work: Add it, and name the plan line as its source.
- **Replace**: a doc says the opposite. The user's newer words win.
- **Covered but missed**: a doc said it before the session (check with `git log -S` or `git blame`), yet the user had to say it. Suggest making it easier to find or clearer, not a second copy.
- **Covered**: it was written down during or after the session. Open the line and check that it states the principle, with its condition and the mistake to avoid; a related topic is not enough, and neither is a line in a plan or a dated note.
- **Task only**: it does not guide later work.

Never drop a rule card silently: each one is named in the answer.

## What to answer

Cards in the list that you did not read must be counted on the `Cards` line; do not claim a check you did not make. Add `Noise: n` for cards skipped under step 2, and `Outdated: n` to that line for cards whose claim today's code or docs contradict, and correct or reject them as the rules below say.

If something looks wrong or odd, put one first line `ALERT: <what>` above the summary line, and stop suggesting edits that depend on it. Triggers: a card's claim contradicts the code and you cannot tell which is right; two cards disagree and the code does not settle it; a card names a file, command or collection that no longer exists in the repo; a doc already says the opposite of a card; more than a quarter of the cards you read are outdated; a suggested edit would add a fact you could only confirm from a card (user rules excepted).

Report everything that survives your checks; there is no maximum. Leaving out a good rule is worse than a longer answer. Keep each item short, and put the conclusion first:

1. One plain line that sums up the result, such as `7 rules (2 need your answer), 3 checked facts. Top: <the best one in a few words>`.
2. `Your rules`, when there are rule cards: every Add, Replace and Covered but missed, numbered `R1`, `R2`…, the ones that prevent the costliest mistake first. Cards that lead to the same principle share one item. Each in this form:
   `R1 "<short quote>" → <result>, <file>`
   `Draft: <the principle as it would be written>`
   `Why: <the user's reason and where it was said>` or `Why: not stated`
   `Avoid: <the mistake the agent made>`
   `Linked: <file:line or card, and what it adds>` or `Linked: nothing found`
   `Question: <the gap, the facts behind it, and the possible answers>`, only when the answer changes the rule.
   Then one line `Covered:` with each rule in a few words and its `file:line`, and one line `Task only:` that names each.
3. A table of the other suggestions, best first: `# | Kind | Problem → change | Why it matters | Files`. Use short plain phrases. Name files by file name only, or give a count when there are more than two.
4. `Proof`: one line per row, with only the strongest evidence (a commit, a code line or a tool result).
5. `Cards`: one line with how many to correct and how many to reject. Add the doc files no subagent read fully, if any.
6. One question: which to apply. Rules with a `Question` wait for its answer.

No suggestions is a good answer; then give only the summary line, `Your rules` if any, and the cards line. Do not show old and new text, full paths, or the list of cards. Work them out before you answer, and show them when the user asks.

Kinds:

- **Checked fact**: confirmed in code or by a tool result.
- **Judgement**: a repeated pattern or a better method. Say how often it occurs, and put your doubt in its proof line. Do not design a solution.

Keep docs short: prefer replacing or deleting text over adding it. If a rule already exists and agents still break it, report that as a judgement instead of writing the rule again.

If only some lines of a card are wrong, correct those lines. Propose rejecting a card only when nothing in it is still right. One success today does not disprove a failure the card recorded.

## After the user replies

When the user answers a `Question`, rewrite the rule with that reason or condition and show the final wording; write the reason into the doc with the rule, so that later reviews find it. Apply only what the user accepted, and follow the target repo's AGENTS.md. Then append to the advice log, one line per suggestion: date, kind, target file, `applied` or `declined`, and the user's reason if given. For cards the user agrees on, correct the wrong lines in place, or move a rejected card to `{{workstream}}/harvest/rejected/` and add the reason as its last line.

Last, write the names of the cards you finished (reviewed with nothing left to do, corrected, or moved to `rejected/`), one file name per line, to `{{handed_over}}`. Leave out cards you did not get to; they stay pending. Do not commit: the next run commits those cards and deletes this file. Write it even when there were no suggestions.
