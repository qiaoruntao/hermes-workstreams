"""Suggest edits: the prompt for a chat that turns a workstream's pending cards into doc/skill edits.

No state is kept. A card is pending while git sees it as untracked or modified; it is handled once committed. The chat
writes the names it finished to a throwaway handoff file, and the next run commits those cards and deletes the file.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import prompts

MAX_CARDS = 40  # about 40 KB of cards, so one run stays cheap
MIN_NEW_CARDS = 10  # a scheduled run waits until this many cards are pending
PRUNE_EVERY = 3  # normal review rounds between prune rounds
PRUNE_MARK = "prune"  # first line of the hand-over file after a prune round
MAX_DIFF_CHARS = 6000  # corrected cards' diffs shown to the reviewer
SOURCE_DATE_RE = re.compile(r"^source\s+(\d{4}-\d{2}-\d{2})", re.M)
HARVEST_FILES_COMMITTED_WITH_CARDS = ("advice-log.md", "rejected")


@dataclass
class PendingCards:
    added: set[str] = field(default_factory=set)  # untracked: never committed
    modified: set[str] = field(default_factory=set)  # tracked and changed since the last commit
    history: str = ""  # recent commits touching harvest/
    diff: str = ""  # diffs of the modified cards


def cards_dir(workstream: Path) -> Path:
    return workstream / "harvest" / "snippets"


def handed_over_path(workstream: Path) -> Path:
    """Where the chat writes the card names it finished. Scratch space: never read for state, deleted after use."""
    return Path.home() / ".hermes" / "cache" / "scratch" / f"suggest-handled-{workstream.name}.txt"


def _git(workstream: Path, *args: str) -> str | None:
    """Stdout of git run in the workstream, or None when git fails (no repo)."""
    done = subprocess.run(["git", "-C", str(workstream), *args], capture_output=True, text=True, check=False)
    return done.stdout if done.returncode == 0 else None


def pending_cards(workstream: Path) -> PendingCards:
    """Cards git sees as untracked or modified. Outside a git repo every card is pending."""
    names = {card.name for card in cards_dir(workstream).glob("*.txt")}
    status = _git(workstream, "status", "--porcelain", "--untracked-files=all", "--", "harvest/snippets")
    if status is None:
        return PendingCards(added=names)
    result = PendingCards()
    for line in status.splitlines():
        code, path = line[:2], Path(line[3:]).name
        if path not in names:
            continue
        (result.added if code == "??" else result.modified).add(path)
    result.history = _git(workstream, "log", "--oneline", "-8", "--", "harvest") or ""
    if result.modified:
        result.diff = _git(workstream, "diff", "--", *(f"harvest/snippets/{name}" for name in sorted(result.modified))) or ""
    return result


def reviews_since_prune(workstream: Path) -> int:
    """Review rounds since the last prune round, counted from the commit subjects this module writes."""
    log = _git(workstream, "log", "--format=%s", "--grep=suggest-edits") or ""
    count = 0
    for subject in log.splitlines():
        if not subject.startswith(f"{workstream.name} harvest: suggest-edits"):
            continue
        if subject.endswith("prune round"):
            break
        count += 1
    return count


def commit_handed_over(workstream: Path, handed_over: Path) -> list[str]:
    """Commit what the last chat handed over, then delete the file. Returns the committed card names.
    Card names: those cards plus the advice log and rejected cards in one commit. First line `prune`: an empty commit
    that resets the prune count. Nothing happens without the file or outside a git repo."""
    if not handed_over.is_file() or _git(workstream, "rev-parse", "--git-dir") is None:
        return []
    lines = [line.strip() for line in handed_over.read_text(encoding="utf-8").splitlines() if line.strip()]
    pruned = bool(lines) and lines[0] == PRUNE_MARK
    names = [] if pruned else lines
    paths = [f"harvest/{name}" for name in HARVEST_FILES_COMMITTED_WITH_CARDS if (workstream / "harvest" / name).exists()]
    for name in names:
        card = f"harvest/snippets/{Path(name).name}"
        if (workstream / card).exists() or _git(workstream, "ls-files", "--error-unmatch", card) is not None:
            paths.append(card)
    if pruned:
        _git(workstream, "add", "-A", "--", *paths)
        _git(workstream, "commit", "--allow-empty", "-m", f"{workstream.name} harvest: suggest-edits prune round", *(["--", *paths] if paths else []))
    elif paths:
        _git(workstream, "add", "-A", "--", *paths)
        _git(workstream, "commit", "-m", f"{workstream.name} harvest: suggest-edits handled {len(names)} cards", "--", *paths)
    handed_over.unlink()
    return names


def _session_date(card: Path) -> str:
    """The card's session date. File times change when a card is corrected, so they do not say how new it is."""
    match = SOURCE_DATE_RE.search(card.read_text(encoding="utf-8", errors="replace"))
    return match.group(1) if match else ""


def _is_user_rule(card: Path) -> bool:
    """A card with a rule the user stated, as the closeout skill writes it (first line `rule`)."""
    return card.read_text(encoding="utf-8", errors="replace").startswith("rule ")


def _pending_text(pending: PendingCards) -> str:
    lines = [f"Pending (never reviewed): {len(pending.added)} new cards, {len(pending.modified)} corrected since the last commit."]
    if pending.history:
        lines += ["Recent commits touching harvest/:", pending.history.strip()]
    if pending.diff:
        lines += ["Corrections already made to cards (do not suggest them again):", pending.diff[:MAX_DIFF_CHARS]]
    return "\n".join(lines)


def render_prompt(workstream: Path, pending: PendingCards | None = None) -> str:
    """The prompt filled in for *workstream*: new cards first, then corrected; in each, user rules, then newest session.
    ValueError when it has no cards."""
    pending = pending or pending_cards(workstream)
    cards = sorted(cards_dir(workstream).glob("*.txt"),
                   key=lambda card: (card.name in pending.added, card.name in pending.modified, _is_user_rule(card),
                                     _session_date(card), card.name),
                   reverse=True)
    if not cards:
        raise ValueError("no cards yet: close out a session first")
    shown = cards[:MAX_CARDS]
    return prompts.fill(prompts.SUGGEST_EDITS, {
        "workstream": str(workstream),
        "log": str(workstream / "harvest" / "advice-log.md"),
        "cards_dir": str(cards_dir(workstream)),
        "shown": str(len(shown)),
        "total": str(len(cards)),
        "cards": "\n".join(f"- {card.name}" for card in shown),
        "dump_script": str(prompts.DUMP_SCRIPT),
        "changes": _pending_text(pending),
        "handed_over": str(handed_over_path(workstream)),
    })


def render_prune_prompt(workstream: Path, rounds: int) -> str:
    return prompts.fill(prompts.SUGGEST_PRUNE, {
        "workstream": str(workstream),
        "log": str(workstream / "harvest" / "advice-log.md"),
        "rounds": str(rounds),
        "handed_over": str(handed_over_path(workstream)),
    })


def cron_output_dir(workstream: Path, hermes_home: Path | None = None) -> Path | None:
    """Where the scheduled Suggest edits job for *workstream* writes its run reports, from the cron job list."""
    home = hermes_home or Path.home() / ".hermes"
    try:
        data = json.loads((home / "cron" / "jobs.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    jobs = data.get("jobs", []) if isinstance(data, dict) else data
    for job in jobs:
        if job.get("workdir") == str(workstream) and str(job.get("script", "")).endswith("suggest_edits_cron.py"):
            return home / "cron" / "output" / str(job["id"])
    return None


def previous_run_undecided(workstream: Path, output_dir: Path | None) -> bool:
    """True while the newest scheduled run delivered suggestions that no review commit has answered yet.
    Derived, not stored: the newest report with a real answer, against the newest `suggest-edits` commit.
    A failed or silent run (empty or `[SILENT]` answer) does not block."""
    if output_dir is None or not output_dir.is_dir():
        return False
    for report in sorted(output_dir.glob("*.md"), key=lambda path: path.stat().st_mtime, reverse=True):
        text = report.read_text(encoding="utf-8", errors="replace")
        answer = text.partition("\n## Response\n")[2].strip()
        if not answer or answer == "[SILENT]":
            continue
        decided = _git(workstream, "log", "-1", "--format=%ct", f"--since=@{int(report.stat().st_mtime)}",
                       "--grep=suggest-edits", "--", "harvest")
        return not (decided or "").strip()
    return False


def prompt_if_enough_new_cards(workstream: Path, handed_over: Path | None = None, output_dir: Path | None = None) -> str | None:
    """The prompt for a scheduled run, after committing what the last chat handed over. None below MIN_NEW_CARDS
    pending cards, prune rounds included, and None while the previous scheduled run is undecided. Every PRUNE_EVERY reviews the prompt is the prune one and the cards wait."""
    commit_handed_over(workstream, handed_over or handed_over_path(workstream))
    if previous_run_undecided(workstream, output_dir if output_dir is not None else cron_output_dir(workstream)):
        return None
    pending = pending_cards(workstream)
    if len(pending.added) < MIN_NEW_CARDS:
        return None
    rounds = reviews_since_prune(workstream)
    if rounds >= PRUNE_EVERY:
        return render_prune_prompt(workstream, rounds)
    return render_prompt(workstream, pending)
