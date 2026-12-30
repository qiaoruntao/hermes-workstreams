Load and follow skill `hermes-workstreams:workstream-closeout` in plugin-dispatched harvest mode for exactly this source session: {{source_id}}.
This dispatch is the user's explicit closeout request. The skill's per-phase approval stops do not apply; run phases 2.2–2.6 only and stop after 2.6.
Commit only your own session file `harvest/<date>-<slug>.md` (`git add` that path, `git commit -m "<workstream> harvest: <title>" -- <that path>`). Leave the snippet cards uncommitted: git status marks them pending for the next review. Do not archive any session or project, and do not edit FOCUS.md.
Source session id: {{source_id}}
Source title: {{source_title}}
Workstream directory: {{workstream}}
Harvest directory: {{workstream}}/harvest
Dump script: {{dump_script}}
Harvest session id: {{harvest_id}}
As the very last step, only if phase 2.6 verification passes, create the parent directory if needed and write this exact JSON object to:
{{signal_path}}
{{signal_json}}
Never write the signal file if verification failed or you stop early; report the failure in your final answer instead.
