"""The prompt files each step sends, and the files a user reviews to see what a step does."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLOSEOUT = ROOT / "prompts" / "closeout.md"
SUGGEST_EDITS = ROOT / "prompts" / "suggest-edits.md"
SUGGEST_PRUNE = ROOT / "prompts" / "suggest-prune.md"
DUMP_SCRIPT = ROOT / "skills" / "workstream-closeout" / "scripts" / "dump_session.py"
STEP_FILES = {
    "harvest": [CLOSEOUT, ROOT / "skills" / "workstream-closeout" / "SKILL.md"],
    "suggest": [SUGGEST_EDITS, SUGGEST_PRUNE],
}


def fill(path: Path, values: dict[str, str]) -> str:
    """The prompt file with every ``{{key}}`` replaced."""
    text = path.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text.strip()


def step_files() -> dict[str, list[dict[str, str]]]:
    return {step: [{"label": path.relative_to(ROOT).as_posix(), "path": str(path)} for path in files]
            for step, files in STEP_FILES.items()}
