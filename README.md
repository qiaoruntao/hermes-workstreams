# Hermes Workstreams

Keep track of work that spans several Hermes sessions — debugging one issue, shipping one feature —
with a short, always-visible **FOCUS.md** beside the chat.

- **One workstream = one Hermes Project** whose only folder is a docs directory
  (`<workstreams_root>/<slug>/`). Put any notes, logs or backlogs there; the plugin only relies on
  `FOCUS.md`.
- **Side panel** (Hermes Desktop): shows the focused chat's workstream — project icon, name, and
  `FOCUS.md` in a rich editor (headings, todos, lists, tables, links). Edits are written to disk
  within a second, and changes made on disk (by you or the agent) appear live; concurrent edits
  are merged line by line.
- **Agent context**: when a chat belongs to a workstream, its `FOCUS.md` is added to the agent's
  context — once, and again whenever it changes. Unlinked chats get a one-line hint listing
  existing workstreams.
- **Agent linking**: the `workstream_link` tool creates a workstream (folder, starter `FOCUS.md`,
  Project) or picks an existing one; right after that turn, Desktop moves the chat into the
  project — the same operation as the sidebar's **Move to project**. No clicks needed.
- **Close out & archive** (panel button): a separate chat turns the finished chat into a session file
  (`harvest/<date>-<title>.md`, committed by that chat) and cards (`harvest/snippets/*.txt`, left
  uncommitted so git shows them as pending). A card holds either the calls that work for one goal, or one
  lasting rule the user stated: the exact words, what the agent had done before, what changed after, and a
  reference that reopens the exchange. When the chat writes a verified signal file, the plugin
  archives both the source chat and the closeout chat. A harvest run any other way (for example by
  a subagent) writes no signal, so its source session is not archived.
- **Suggest edits** (panel button): opens a chat that reads up to 40 pending cards (git shows them as
  untracked or modified; a committed card is handled), checks its leads against the source and
  suggests doc or skill edits. User rules come first: subagents read the repo docs in full for related
  reasons, limits and definitions, each rule gets a result (add, replace, covered but missed, covered, task
  only), and the chat asks when a missing reason or condition would change the rule. It is told to change nothing until you reply; answers are
  recorded in `harvest/advice-log.md`. At the end it writes the names of the cards it finished to a
  scratch file; the next run commits those cards and deletes the file. No state file is kept.
- **Prune round**: after 3 review rounds (counted from commit subjects) the next scheduled run sends
  `prompts/suggest-prune.md` instead: read-only subagents look for stale, duplicate or contradicted
  text to move to an archive. Pending cards wait for the following round.
- **Scheduled Suggest edits**: `scripts/suggest_edits_cron.py` lets a Hermes cron job deliver the same
  suggestions to the Inbox. It skips the run, at no model cost, until 10 cards are pending.
- **Prompts are files** in `prompts/`. Settings → Plugins → Workstreams links the ones each step
  uses, next to that step's model. Edits to them apply to the next run.
- **Bundled skill** `hermes-workstreams:workstream-focus` tells the agent when to link and how to
  keep `FOCUS.md` short (≈12 lines / 100 words — the panel flags overruns).

## Install

Requires Hermes with Desktop (tested on 0.21.x) and Node.js ≥ 20 for building.

```bash
git clone https://github.com/qiaoruntao/hermes-workstreams ~/.hermes/plugins/hermes-workstreams
cd ~/.hermes/plugins/hermes-workstreams
npm ci && npm run build        # bundles desktop/plugin.js (a prebuilt copy is committed)
hermes plugins enable hermes-workstreams
hermes config set plugins.entries.hermes-workstreams.settings.workstreams_root '~/hermes-workstreams'
```

Then in Hermes Desktop: **Capabilities → Plugins → Hermes Workstreams → turn on Desktop**, and
restart the gateway (`hermes gateway restart`) so the tool and hook load.

## Use

Just describe the issue in a new chat ("this will take a few sessions…"). The agent links the
chat to a new or existing workstream; the **Workstream** pane shows its `FOCUS.md`. You can also
move a chat yourself with the sidebar's **Move to project**.

Settings (`plugins.entries.hermes-workstreams.settings` in `config.yaml`):

| Key | Default | Meaning |
|---|---|---|
| `workstreams_root` | `~/hermes-workstreams` | Where workstream folders live |
| `max_words` / `max_lines` | `100` / `12` | FOCUS.md budget shown in the panel and to the agent |

## Links in FOCUS.md

Clicking a link uses Desktop's system opener. `http(s)` and `mailto` open in your default apps;
local document and media files (`.md`, `.pdf`, `.png`, …) open with their default app; relative
links resolve against `FOCUS.md`'s folder. Folders, executables, app bundles, scripts and files
without an extension are only **revealed in Finder**, never opened, and other URL schemes are
refused — `FOCUS.md` is agent-written, so a link is never one click away from running code.

## Privacy

Everything stays local: workstream files in `workstreams_root`, pending links in Hermes' plugin
data folder. The plugin makes no network requests.

## Known limits

- The rich editor bundles TipTap/ProseMirror, which `hermes plugins validate` flags as prototype
  patching; it loads fine as a local plugin but would need a sandboxed frame for the catalog.
- Linking moves the chat after the turn ends (Hermes refuses a move mid-turn) and needs Desktop
  running; elsewhere use **Move to project**.
- The first panel edit normalizes Markdown spacing (e.g. blank lines between blocks).

## Development

```bash
npm ci && npm run build && npm test                       # editor, merge, link-safety tests
PYTHONPATH=.:<hermes> <hermes>/venv/bin/python -m unittest discover -s tests   # backend tests
hermes plugins validate .
```

Source of the Desktop bundle is `src/`; `desktop/plugin.js` is the built output.

## License

MIT. The Desktop bundle includes MIT-licensed TipTap, ProseMirror, marked, linkifyjs and node-diff3;
see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) (regenerate with `node scripts/licenses.mjs`).
