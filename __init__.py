"""Hermes entry point for the Workstreams plugin."""
from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The plugin loader evicts this package's own module tree on reload; the top-level
# ``hermes_workstreams`` modules imported below live outside that tree, so drop them
# explicitly or a live plugin reload keeps serving the previous code.
for _name in list(sys.modules):
    if _name == "hermes_workstreams" or _name.startswith("hermes_workstreams."):
        sys.modules.pop(_name, None)

from hermes_workstreams import tool as link_tool
from hermes_workstreams.inject import FocusInjector

logger = logging.getLogger(__name__)
_injector = FocusInjector()


def on_pre_llm_call(**kwargs: Any) -> dict | None:
    try:
        return _injector(**kwargs)
    except Exception:
        logger.exception("Workstreams failed to build focus context")
        return None


def register(ctx: Any) -> None:
    ctx.register_hook("pre_llm_call", on_pre_llm_call)
    ctx.register_tool(name="workstream_link", toolset="workstreams", schema=link_tool.SCHEMA,
                      handler=link_tool.handle, emoji="🎯")
    ctx.register_skill(
        "workstream-focus",
        ROOT / "skills" / "workstream-focus" / "SKILL.md",
        description="Use when a request starts or continues a multi-session workstream. Link and keep FOCUS.md.",
    )
    ctx.register_skill(
        "workstream-closeout",
        ROOT / "skills" / "workstream-closeout" / "SKILL.md",
        description="Use when the user asks to close out a workstream or harvest sessions. Tree + snippets, then archive.",
    )
    ctx.register_skill(
        "workstream-review",
        ROOT / "skills" / "workstream-review" / "SKILL.md",
        description="Use when the user asks to review harvested snippets. Turn them into skill/doc edits.",
    )
