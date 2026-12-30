"""Plugin-dispatched closeout: state machine, signal verification and model config.

The Desktop plugin half owns gateway RPCs (create/prompt/archive); this module owns
validation and durable state under ``plugin-data/hermes-workstreams``. Jobs are keyed
by source session id inside each workstream slug's state file.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from . import core, prompts
from .inject import session_project_folder, stored_session_cwd

CLOSEOUT_SOURCE = "plugin:hermes-workstreams"
HANDLED_ICON = "🧹"
MODEL_STEPS = ("harvest", "suggest")
STALL_SECONDS = 15 * 60
CLAIM_RETRY_SECONDS = 90
ARCHIVE_RETRY_SECONDS = 45
ACTIVE_STATUSES = {"requested", "dispatching", "dispatched", "verified", "archiving"}
CRED_RE = re.compile(
    r"(api[_-]?key|secret|password|passwd|access[_-]?token|client[_-]?secret)\s*[:=]\s*['\"]?[^\s'\"]{8,}",
    re.I,
)

_lock = threading.Lock()


def data_dir() -> Path:
    try:
        from plugins.plugin_storage import plugin_data_dir
        return plugin_data_dir(core.PLUGIN_ID)
    except Exception:
        from hermes_constants import get_hermes_home
        return get_hermes_home() / "plugin-data" / core.PLUGIN_ID


def _state_root() -> Path:
    return data_dir() / "state"


def _state_path(slug: str) -> Path:
    return _state_root() / slug / "state.json"


def _signal_dir(slug: str) -> Path:
    return _state_root() / slug / "signals"


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2)
            handle.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _load(slug: str) -> dict[str, Any]:
    raw = _read_json(_state_path(slug), {})
    jobs = raw.get("jobs") if isinstance(raw, dict) else None
    return {"jobs": jobs if isinstance(jobs, dict) else {}}


def _save(slug: str, state: dict[str, Any]) -> None:
    _write_json(_state_path(slug), state)


def _slugs() -> list[str]:
    root = _state_root()
    try:
        return [p.name for p in root.iterdir() if p.is_dir() and (_state_path(p.name)).exists()]
    except OSError:
        return []


def _session_info(session_id: str) -> dict[str, str] | None:
    try:
        from hermes_constants import get_hermes_home
        db_path = get_hermes_home() / "state.db"
        uri = db_path.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=2) as conn:
            row = conn.execute("SELECT title, source FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        return {"title": str(row[0] or ""), "source": str(row[1] or "")}
    except Exception:
        return None


def _is_harvest_session(session_id: str) -> bool:
    for slug in _slugs():
        jobs = _load(slug)["jobs"]
        for job in jobs.values():
            if isinstance(job, dict) and job.get("harvestStoredId") == session_id:
                return True
    return False


def _resolve_source(session_id: str) -> tuple[Path, dict[str, str] | None]:
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("sessionId is required")
    session_id = session_id.strip()
    cwd = stored_session_cwd(session_id) or session_project_folder(session_id)
    if not cwd:
        raise ValueError("source session not found or has no workspace")
    workstream = core.find_workstream(cwd, core.workstreams_root())
    if workstream is None:
        raise ValueError("source session is not inside a workstream directory")
    info = _session_info(session_id)
    if (info and info.get("source") == CLOSEOUT_SOURCE) or _is_harvest_session(session_id):
        raise ValueError("cannot close out a plugin closeout session")
    return workstream, info


def _job_summary(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "sourceId": job.get("sourceId", ""),
        "jobId": job.get("jobId", ""),
        "slug": job.get("slug", ""),
        "status": job.get("status", ""),
        "error": job.get("error", ""),
        "harvestStoredId": job.get("harvestStoredId", ""),
        "harvestRuntimeId": job.get("harvestRuntimeId", ""),
        "signalPath": job.get("signalPath", ""),
        "createdAt": job.get("createdAt"),
        "archivedAt": job.get("archivedAt"),
    }


def start(session_id: str, *, profile: str = "") -> dict[str, Any]:
    workstream, info = _resolve_source(session_id)
    slug = workstream.name
    with _lock:
        state = _load(slug)
        jobs = state["jobs"]
        old = jobs.get(session_id)
        if isinstance(old, dict) and old.get("status") in (ACTIVE_STATUSES | {"archived"}):
            return {"ok": True, "existing": True, "job": _job_summary(old)}
        job_id = uuid.uuid4().hex[:12]
        job = {
            "jobId": job_id,
            "sourceId": session_id,
            "slug": slug,
            "workstreamPath": str(workstream),
            "sourceTitle": (info or {}).get("title", ""),
            "profile": str(profile or "").strip(),
            "status": "requested",
            "createdAt": time.time(),
            "signalPath": str(_signal_dir(slug) / f"{job_id}.json"),
        }
        jobs[session_id] = job
        if _mark_source_title(job):
            job["titleMarked"] = True
        _save(slug, state)
        return {"ok": True, "existing": False, "job": _job_summary(job)}


def _signal_verdict(job: dict[str, Any]) -> tuple[str, str]:
    """Returns ('missing' | 'pending' | 'invalid' | 'ok', error)."""
    path = Path(str(job.get("signalPath") or ""))
    if not path.is_file():
        return "missing", ""
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except OSError:
        return "missing", ""
    except ValueError:
        try:
            age = time.time() - path.stat().st_mtime
        except OSError:
            age = 0
        return ("pending", "") if age < 5 else ("invalid", "signal file is not valid JSON")
    if not isinstance(data, dict):
        return "invalid", "signal file is not a JSON object"
    if data.get("ok") is not True:
        return "invalid", "signal ok is not true"
    if str(data.get("sourceSessionId") or "") != job["sourceId"]:
        return "invalid", "signal sourceSessionId mismatch"
    if str(data.get("jobId") or "") != job.get("jobId"):
        return "invalid", "signal jobId mismatch"
    if str(data.get("harvestSessionId") or "") != str(job.get("harvestStoredId") or ""):
        return "invalid", "signal harvestSessionId mismatch"
    harvest = Path(str(job.get("workstreamPath") or "")) / "harvest"
    if not harvest.is_dir():
        return "invalid", "harvest directory missing"
    session_files = list(harvest.glob("*.md"))
    if not any(job["sourceId"] in f.read_text(encoding="utf-8", errors="ignore") for f in session_files):
        return "invalid", "no harvest session file references the source session"
    for f in list(harvest.rglob("*.md")) + list(harvest.rglob("*.txt")):
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if CRED_RE.search(text) and "***" not in text:
            return "invalid", f"possible credentials in {f.name}"
    return "ok", ""


def _dispatch_payload(job: dict[str, Any]) -> dict[str, Any]:
    models = read_models().get("harvest")
    return {
        "kind": "dispatch",
        "jobId": job["jobId"],
        "sourceId": job["sourceId"],
        "slug": job.get("slug", ""),
        "workstreamPath": job.get("workstreamPath", ""),
        "sourceTitle": job.get("sourceTitle", ""),
        "profile": job.get("profile", ""),
        "signalPath": job.get("signalPath", ""),
        "harvestStoredId": job.get("harvestStoredId", ""),
        "harvestRuntimeId": job.get("harvestRuntimeId", ""),
        "model": models,
    }


def _closeout_prompt(job: dict[str, Any]) -> str:
    source_id, harvest_id = job["sourceId"], job["harvestStoredId"]
    return prompts.fill(prompts.CLOSEOUT, {
        "source_id": source_id,
        "source_title": (job.get("sourceTitle") or source_id)[:60],
        "workstream": job["workstreamPath"],
        "dump_script": str(prompts.DUMP_SCRIPT),
        "harvest_id": harvest_id,
        "signal_path": job["signalPath"],
        "signal_json": json.dumps({"ok": True, "sourceSessionId": source_id, "harvestSessionId": harvest_id,
                                   "jobId": job["jobId"]}),
    })


def _archive_payload(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "kind": "archive",
        "jobId": job["jobId"],
        "sourceId": job["sourceId"],
        "sourceStoredId": job["sourceId"],
        "harvestStoredId": job.get("harvestStoredId", ""),
        "workstreamPath": job.get("workstreamPath", ""),
        "profile": job.get("profile", ""),
    }


def work() -> dict[str, Any]:
    """Claim and return pending dispatch/archive jobs, and dispatched jobs to observe."""
    now = time.time()
    out: dict[str, list[dict[str, Any]]] = {"dispatch": [], "archive": [], "observing": []}
    with _lock:
        for slug in _slugs():
            state = _load(slug)
            changed = False
            for job in state["jobs"].values():
                if not isinstance(job, dict):
                    continue
                status = job.get("status")
                if status == "dispatched":
                    verdict, error = _signal_verdict(job)
                    if verdict == "ok":
                        job["status"] = "verified"
                        job["verifiedAt"] = now
                        job.pop("error", None)
                        changed = True
                    elif verdict == "invalid":
                        job["status"] = "needs_review"
                        job["error"] = error
                        changed = True
                        _restore_source_title(job)
                    elif verdict == "missing" and now - float(job.get("dispatchedAt") or 0) > STALL_SECONDS:
                        job["status"] = "needs_review"
                        job["error"] = "timed out waiting for verification signal"
                        changed = True
                        _restore_source_title(job)
                    elif verdict == "pending":
                        pass
                status = job.get("status")
                if status == "verified":
                    job["status"] = "archiving"
                    job["archiveClaimedAt"] = now
                    changed = True
                    out["archive"].append(_archive_payload(job))
                elif status == "archiving":
                    if now - float(job.get("archiveClaimedAt") or 0) > ARCHIVE_RETRY_SECONDS:
                        job["archiveClaimedAt"] = now
                        changed = True
                        out["archive"].append(_archive_payload(job))
                elif status in ("requested", "dispatching"):
                    claimed_at = float(job.get("claimedAt") or 0)
                    if status == "dispatching" and now - claimed_at <= CLAIM_RETRY_SECONDS:
                        pass
                    else:
                        job["status"] = "dispatching"
                        job["claimedAt"] = now
                        changed = True
                        out["dispatch"].append(_dispatch_payload(job))
                if job.get("status") == "dispatched" and job.get("harvestRuntimeId"):
                    out["observing"].append({
                        "sourceId": job["sourceId"], "jobId": job["jobId"],
                        "harvestRuntimeId": job["harvestRuntimeId"],
                    })
            if changed:
                _save(slug, state)
    return out


def _locate(source_id: str) -> tuple[str, dict[str, Any], dict[str, Any]] | None:
    for slug in _slugs():
        state = _load(slug)
        job = state["jobs"].get(source_id)
        if isinstance(job, dict):
            return slug, state, job
    return None


def dispatched(source_id: str, job_id: str, harvest_stored_id: str, harvest_runtime_id: str) -> dict[str, Any]:
    if not (source_id and job_id and harvest_stored_id and harvest_runtime_id):
        raise ValueError("sourceId, jobId, harvestStoredId and harvestRuntimeId are required")
    with _lock:
        found = _locate(source_id)
        if found is None:
            raise ValueError("closeout job not found")
        slug, state, job = found
        if job.get("jobId") != job_id:
            raise ValueError("closeout jobId mismatch")
        if job.get("status") not in ("dispatching", "dispatched"):
            raise ValueError(f"closeout job is {job.get('status')}, not dispatching")
        job.update({
            "harvestStoredId": harvest_stored_id,
            "harvestRuntimeId": harvest_runtime_id,
            "status": "dispatched",
            "dispatchedAt": time.time(),
        })
        job.pop("error", None)
        _save(slug, state)
        return {"ok": True, "job": _job_summary(job), "prompt": _closeout_prompt(job)}


def turn_done(source_id: str, job_id: str) -> dict[str, Any]:
    with _lock:
        found = _locate(source_id)
        if found is None:
            return {"ok": True, "ignored": True}
        slug, state, job = found
        if job.get("jobId") != job_id or job.get("status") != "dispatched":
            return {"ok": True, "ignored": True}
        verdict, error = _signal_verdict(job)
        if verdict == "ok":
            job["status"] = "verified"
            job["verifiedAt"] = time.time()
            job.pop("error", None)
        elif verdict == "pending":
            return {"ok": True, "pending": True}
        elif verdict == "invalid":
            job["status"] = "needs_review"
            job["error"] = error
        else:
            job["status"] = "needs_review"
            job["error"] = "closeout session finished without a verification signal"
        if job.get("status") == "needs_review":
            _restore_source_title(job)
        _save(slug, state)
        return {"ok": True, "job": _job_summary(job)}


def failed(source_id: str, job_id: str, error: str) -> dict[str, Any]:
    with _lock:
        found = _locate(source_id)
        if found is None:
            return {"ok": True, "ignored": True}
        slug, state, job = found
        if job.get("jobId") != job_id or job.get("status") == "archived":
            return {"ok": True, "ignored": True}
        job["status"] = "failed"
        job["error"] = str(error or "closeout failed")[:1000]
        _restore_source_title(job)
        _save(slug, state)
        return {"ok": True, "job": _job_summary(job)}


def _profile_home(profile: str = "") -> Path:
    from hermes_constants import get_hermes_home
    current = Path(get_hermes_home())
    name = str(profile or "").strip()
    if name and name != "default":
        try:
            from hermes_cli import profiles
            candidate = Path(profiles.get_profile_dir(name))
            if candidate.is_dir():
                return candidate
        except Exception:
            pass
    return current


def _mark_source_title(job: dict[str, Any]) -> bool:
    """Prefix the source session title with the handled icon while closeout is active."""
    try:
        from persistence_assembly import open_persistence, profile_scope

        with open_persistence(profile_scope(home=_profile_home(str(job.get("profile") or ""))), eager=True) as persistence:
            session_id = str(job.get("sourceId") or "")
            resolved = persistence.sessions.resolve_id(session_id) or session_id
            current = str(persistence.sessions.get_title(resolved) or "")
            if current.startswith(HANDLED_ICON):
                return False
            job["titleOriginal"] = current
            marked = f"{HANDLED_ICON} {current}" if current else HANDLED_ICON
            return bool(persistence.sessions.set_title(resolved, marked))
    except Exception:
        return False


def _restore_source_title(job: dict[str, Any]) -> bool:
    """Remove the handled icon from the source session title once closeout stops handling it."""
    if not job.get("titleMarked"):
        return False
    try:
        from persistence_assembly import open_persistence, profile_scope

        with open_persistence(profile_scope(home=_profile_home(str(job.get("profile") or ""))), eager=True) as persistence:
            session_id = str(job.get("sourceId") or "")
            resolved = persistence.sessions.resolve_id(session_id) or session_id
            current = str(persistence.sessions.get_title(resolved) or "")
            if current.startswith(HANDLED_ICON):
                stripped = current[len(HANDLED_ICON):].lstrip()
                if stripped != current:
                    persistence.sessions.set_title(resolved, stripped)
            job["titleMarked"] = False
        return True
    except Exception:
        return False


def _archive_stored(session_ids: list[str], profile: str = "") -> dict[str, Any]:
    """Soft-hide stored sessions (and unpin) in the session store, idempotently."""
    from persistence_assembly import open_persistence, profile_scope
    from session_retention import emit_session_deleted

    home = _profile_home(profile)
    results: dict[str, Any] = {}
    with open_persistence(profile_scope(home=home), eager=True) as persistence:
        for sid in session_ids:
            resolved = persistence.sessions.resolve_id(sid) or sid
            try:
                persistence.sessions.set_pinned(resolved, False)
            except Exception:
                pass
            change = persistence.sessions.set_archived(resolved, True)
            results[sid] = {"sessionId": str(resolved), "archived": bool(getattr(change, "changed", False))}
            ids = getattr(change, "archived_ids", None)
            if getattr(change, "changed", False) and ids:
                emit_session_deleted(persistence.scope.profile_dir, ids, reason="archive", primary=resolved)
    return results


def archive_job(source_id: str, job_id: str) -> dict[str, Any]:
    with _lock:
        found = _locate(source_id)
        if found is None:
            raise ValueError("closeout job not found")
        slug, state, job = found
        if job.get("jobId") != job_id:
            raise ValueError("closeout jobId mismatch")
        if job.get("status") == "archived":
            if job.get("titleMarked"):
                _restore_source_title(job)
                _save(slug, state)
            return {"ok": True, "job": _job_summary(job)}
        if job.get("status") not in ("archiving", "verified"):
            raise ValueError(f"closeout job is {job.get('status')}, not ready to archive")
        ids = [str(job.get("sourceId") or "")]
        harvest = str(job.get("harvestStoredId") or "")
        if harvest:
            ids.append(harvest)
        ids = [i for i in ids if i]
        results = _archive_stored(ids, str(job.get("profile") or ""))
        _restore_source_title(job)
        job["status"] = "archived"
        job["archivedAt"] = time.time()
        job["archivedSessions"] = results
        job.pop("error", None)
        _save(slug, state)
        return {"ok": True, "job": _job_summary(job)}


def status_for_session(session_id: str) -> dict[str, Any] | None:
    if not isinstance(session_id, str) or not session_id:
        return None
    with _lock:
        found = _locate(session_id)
        if found is None:
            return None
        return _job_summary(found[2])


def models_path() -> Path:
    return data_dir() / "models.json"


def _model_choice(value: Any) -> dict[str, str] | None:
    """{provider, model} when both are usable strings, else None."""
    if not isinstance(value, dict):
        return None
    provider, model = value.get("provider"), value.get("model")
    if not (isinstance(provider, str) and isinstance(model, str)):
        return None
    provider, model = provider.strip(), model.strip()
    if not provider or not model or len(provider) > 200 or len(model) > 200:
        return None
    return {"provider": provider, "model": model}


def read_models() -> dict[str, dict[str, str]]:
    raw = _read_json(models_path(), {})
    choices = {step: _model_choice(raw.get(step)) for step in MODEL_STEPS} if isinstance(raw, dict) else {}
    return {step: choice for step, choice in choices.items() if choice}


def set_models(body: Any) -> dict[str, dict[str, str]]:
    if not isinstance(body, dict):
        raise ValueError("body must be an object")
    current = read_models()
    for step in MODEL_STEPS:
        if step not in body:
            continue
        if body[step] in (None, "", {}):
            current.pop(step, None)
            continue
        choice = _model_choice(body[step])
        if choice is None:
            raise ValueError(f"{step} requires non-empty provider and model strings")
        current[step] = choice
    _write_json(models_path(), current)
    return current
