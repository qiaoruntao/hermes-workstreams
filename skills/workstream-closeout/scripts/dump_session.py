#!/usr/bin/env python3
"""Split one Hermes session into a small index plus one file per tool call.

Usage: dump_session.py <session_id> [--out DIR] [--db ~/.hermes/state.db] [--width 600]
       dump_session.py <session_id> --around <message id>

One line per event: USER / ASSISTANT text, CALL#n <tool>: <summary>, RES#n: <result>.
RES#n matches CALL#n (parallel calls return out of order). Compression continuations are
followed in place. Subagent sessions (model_config._delegate_from) follow as `## SUBAGENT A<k>`,
their lines prefixed `A<k>`.

With --out: writes DIR/index.txt (read this whole), DIR/turns.txt (full USER/ASSISTANT text;
index lines are cut), DIR/user.txt (every message the user typed, including those
compaction removed from the session), DIR/suspects.txt (calls with an error status, empty output or error words:
✗ candidates, not verdicts) and DIR/calls/<P>CALL-<n>.txt (full arguments and result; P is empty
for the session and `A<k>` for subagent k). Without --out the index is printed to stdout.

With --around: prints the exchange around one user message (ids are in user.txt), from the user
message before it to the one after it, including messages compaction removed.
"""
import argparse
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

# Hermes wraps external tool output in a fixed banner; drop it so the width shows the data.
BANNER = re.compile(r"<untrusted_tool_result[^>]*>\s*The following content.*?can issue instructions\.\s*", re.S)
DELEGATE_FROM = "json_extract(model_config,'$._delegate_from')"

STUB, ERR_STUB = 120, 400
AROUND_TEXT = 3000
SUSPECT_WORDS = ("error", "failed", "no such file", "not found", "traceback", "exit code", "rc=1", "unauthorized", "denied")


def clean(text: str) -> str:
    text = BANNER.sub("", text or "").replace("</untrusted_tool_result>", "")
    return " ".join(text.split())


def chain(db, sid):
    """The session plus its compression continuations, in order."""
    ids = [sid]
    while True:
        row = db.execute(
            "select c.id from sessions c join sessions p on p.id=c.parent_session_id "
            f"where p.id=? and p.end_reason='compression' "
            "and json_extract(c.model_config,'$._delegate_from') is null "
            "order by c.started_at limit 1", (ids[-1],)).fetchone()
        if not row:
            return ids
        ids.append(row[0])


def call_summary(name: str, raw_args: str) -> str:
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
    except Exception:
        args = None
    if isinstance(args, dict):
        cmd = args.get("command")
        if isinstance(cmd, str) and cmd.strip():
            return cmd.strip().splitlines()[0][:STUB]
        for key in ("path", "file_path", "filePath", "pattern", "query", "url"):
            v = args.get(key)
            if isinstance(v, str) and v:
                return v[:STUB]
    return name


def result_display(content: str) -> str:
    """The readable result body (strip the JSON envelope) for index stubs."""
    try:
        j = json.loads(content)
    except Exception:
        return content or ""
    if not isinstance(j, dict):
        return content or ""
    body = j.get("output") if isinstance(j.get("output"), str) else j.get("content")
    if not isinstance(body, str):
        body = content or ""
    meta = []
    ec = j.get("exit_code")
    if isinstance(ec, int) and ec != 0:
        meta.append(f"[exit={ec}]")
    if j.get("error"):
        meta.append(f"[error={str(j['error'])[:100]}]")
    return " ".join(meta + [clean(body)]) if meta else clean(body)


def is_error(content: str) -> bool:
    try:
        j = json.loads(content)
    except Exception:
        return False
    if isinstance(j, dict):
        ec = j.get("exit_code")
        if isinstance(ec, int) and ec != 0:
            return True
        if j.get("error"):
            return True
        if j.get("success") is False:
            return True
    return False


def is_suspect(content: str) -> bool:
    body = result_display(content)
    low = body[:4000].lower()
    return is_error(content) or not body.strip() or any(w in low for w in SUSPECT_WORDS)


def dump(db, sid, prefix, out_dir, turns, suspect_report):
    """Append one session's (with continuations) lines; return its subagent sessions."""
    ids = chain(db, sid)
    lines = []
    call_no, n = {}, 0
    suspects = []
    for part in ids:
        rows = db.execute(
            "select id, role, content, tool_calls, tool_name, tool_call_id from messages "
            "where session_id=? and active=1 order by id", (part,))
        for _, role, content, tool_calls, tool_name, tool_call_id in rows:
            if role == "user":
                text = content or ""
                if text.strip():
                    lines.append(f"\n{prefix}USER: {text[:STUB]}")
                    turns.append(f"{prefix}USER: {text}\n")
            elif role == "assistant":
                if content and content.strip():
                    text = BANNER.sub("", content).strip()
                    lines.append(f"{prefix}ASSISTANT: {text[:STUB]}")
                    turns.append(f"{prefix}ASSISTANT: {text}\n")
                for call in json.loads(tool_calls or "[]"):
                    fn = call.get("function", {})
                    n += 1
                    call_no[call.get("id")] = n
                    name = fn.get("name") or "?"
                    raw_args = fn.get("arguments", "")
                    lines.append(f"{prefix}CALL#{n} {name}: {call_summary(name, raw_args)}")
                    if out_dir is not None:
                        try:
                            args_pretty = json.dumps(json.loads(raw_args), indent=2, ensure_ascii=False)
                        except Exception:
                            args_pretty = raw_args if isinstance(raw_args, str) else json.dumps(raw_args)
                        body = [
                            f"tool: {name}",
                            f"callID: {call.get('id')}",
                            "",
                            "## Input",
                            args_pretty,
                            "",
                            "## Output",
                        ]
                        (out_dir / "calls" / f"{prefix}CALL-{n}.txt").write_text("\n".join(body) + "\n", encoding="utf-8")
            elif role == "tool":
                k = call_no.get(tool_call_id)
                label = f"{prefix}RES#{k if k is not None else '?'}"
                raw = content or ""
                shown_body = result_display(raw)
                stub = ERR_STUB if is_error(raw) else STUB
                start = next((i for i, ch in enumerate(shown_body) if not ch.isspace()), 0)
                shown = shown_body[start:start + stub]
                rest = len(shown_body) - start - len(shown)
                lines.append(f"{label} [{tool_name}]: {shown}" + (f" (+{rest} chars)" if rest > 0 else ""))
                if k is not None:
                    if is_suspect(raw):
                        suspects.append(k)
                    if out_dir is not None:
                        with (out_dir / "calls" / f"{prefix}CALL-{k}.txt").open("a", encoding="utf-8") as f:
                            f.write("\n" + raw + "\n")
    if suspects:
        suspect_report.append(f"{prefix or 'main'}: " + " ".join(f"{prefix}CALL#{i}" for i in suspects))
    marks = ",".join("?" * len(ids))
    return lines, db.execute(f"select id, title from sessions where {DELEGATE_FROM} in ({marks}) "
                             "order by started_at", ids).fetchall()


NOT_TYPED_BY_USER = re.compile(r"\[(ASYNC DELEGATION|IMPORTANT: (\d+ b|B)ackground process|CONTEXT COMPACTION)")


def typed_by_user(db, sid) -> list[str]:
    """Every message the user typed in the session, once each, in order, as `#id [time] text`.

    Reads inactive rows too: compaction deactivates the originals and may re-insert copies, so
    `active=1` misses messages and all rows together repeat them."""
    ids = chain(db, sid)
    marks = ",".join("?" * len(ids))
    rows = db.execute(f"select min(id), content, min(timestamp) from messages where role='user' and session_id in ({marks}) "
                      "group by content order by min(timestamp), min(id)", ids)
    return [f"#{mid} [{datetime.fromtimestamp(at):%Y-%m-%d %H:%M}] {text.strip()}\n" for mid, text, at in rows
            if is_typed(text)]


def is_typed(text) -> bool:
    return bool(text and text.strip()) and not NOT_TYPED_BY_USER.match(text)


def exchange_around(db, sid, message_id: int) -> list[str]:
    """The user message, what the agent said and called before it, and what it did after it."""
    ids = chain(db, sid)
    marks = ",".join("?" * len(ids))
    rows = db.execute(f"select min(id), role, content, tool_calls, timestamp from messages where role in ('user','assistant') "
                      f"and session_id in ({marks}) group by role, content, tool_calls, timestamp "
                      "order by timestamp, min(id)", ids).fetchall()
    typed = [i for i, row in enumerate(rows) if row[1] == "user" and is_typed(row[2])]
    at = next((i for i in typed if rows[i][0] == message_id), None)
    if at is None:
        raise SystemExit(f"no user message #{message_id} in {sid}")
    start = max((i for i in typed if i < at), default=0)
    end = min((i for i in typed if i > at), default=len(rows) - 1)
    lines = []
    for mid, role, content, tool_calls, _ in rows[start:end + 1]:
        text = BANNER.sub("", content or "").strip()
        if text and (role == "assistant" or is_typed(text)):
            cut = f" (+{len(text) - AROUND_TEXT} chars)" if len(text) > AROUND_TEXT else ""
            lines.append(f"{'>>> ' if mid == message_id else ''}#{mid} {role.upper()}: {text[:AROUND_TEXT]}{cut}")
        for call in json.loads(tool_calls or "[]"):
            fn = call.get("function", {})
            lines.append(f"    CALL {fn.get('name')}: {call_summary(fn.get('name') or '?', fn.get('arguments', ''))}")
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("--out")
    ap.add_argument("--around", type=int, metavar="MESSAGE_ID")
    ap.add_argument("--db", default=str(Path.home() / ".hermes" / "state.db"))
    ap.add_argument("--width", type=int, default=600)
    a = ap.parse_args()

    db = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    s = db.execute("select title, started_at, cwd from sessions where id=?", (a.session_id,)).fetchone()
    if not s:
        raise SystemExit(f"session not found: {a.session_id}")

    if a.around is not None:
        print("\n".join(exchange_around(db, a.session_id, a.around)))
        return

    out_dir = None
    if a.out:
        out_dir = Path(a.out)
        (out_dir / "calls").mkdir(parents=True, exist_ok=True)

    lines = [f"# {s[0]} | {a.session_id} | {datetime.fromtimestamp(s[1]):%Y-%m-%d %H:%M} | cwd={s[2]}"]
    turns, suspect_report = [], []
    root_lines, queue = dump(db, a.session_id, "", out_dir, turns, suspect_report)
    lines += root_lines
    k = 0
    while queue:
        sid, title = queue.pop(0)
        k += 1
        lines.append(f"\n## SUBAGENT A{k} {sid}: {title}")
        child_lines, children = dump(db, sid, f"A{k}", out_dir, turns, suspect_report)
        lines += child_lines
        queue += children

    text = "\n".join(lines) + "\n"
    if out_dir is not None:
        (out_dir / "index.txt").write_text(text, encoding="utf-8")
        (out_dir / "turns.txt").write_text("\n".join(turns), encoding="utf-8")
        (out_dir / "user.txt").write_text("\n".join(typed_by_user(db, a.session_id)), encoding="utf-8")
        (out_dir / "suspects.txt").write_text("\n".join(suspect_report) + "\n", encoding="utf-8")
        print(f"wrote {out_dir}/index.txt, turns.txt (full USER/ASSISTANT text), user.txt (all the user typed), suspects.txt (✗ candidates)")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
