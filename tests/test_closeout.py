from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from hermes_workstreams import closeout, core
from hermes_workstreams.inject import stored_session_cwd


class _FakeSessions:
    def __init__(self, titles):
        self.titles = titles

    def resolve_id(self, session_id):
        return session_id

    def get_title(self, session_id):
        return self.titles.get(session_id)

    def set_title(self, session_id, title):
        self.titles[session_id] = title or ""
        return True


class _FakePersistence:
    def __init__(self, titles):
        self.sessions = _FakeSessions(titles)
        self.scope = type("Scope", (), {"profile_dir": "/tmp/fake-profile"})()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class CloseoutTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.root = base / "workstreams"
        self.ws = self.root / "demo"
        (self.ws / "harvest").mkdir(parents=True)
        (self.ws / core.FOCUS_FILE).write_text("# Demo\n- [ ] task\n", encoding="utf-8")
        self.data = base / "plugin-data"
        self.source_id = "20261222_demo_source"
        self.titles = {self.source_id: "Original title"}
        fake = _FakePersistence(self.titles)
        patches = [
            patch.object(closeout, "data_dir", return_value=self.data),
            patch.object(core, "settings", return_value={"workstreams_root": str(self.root)}),
            patch.object(closeout, "stored_session_cwd", return_value=str(self.ws)),
            patch.object(closeout, "_session_info", return_value={"title": "Original title", "source": "desktop"}),
            patch("persistence_assembly.open_persistence", return_value=fake),
            patch("persistence_assembly.profile_scope", side_effect=lambda **kw: kw),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def _start_and_dispatch(self):
        started = closeout.start(self.source_id, profile="default")
        job = started["job"]
        dispatched = closeout.work()["dispatch"]
        self.assertEqual(len(dispatched), 1)
        d = dispatched[0]
        closeout.dispatched(self.source_id, job["jobId"], "harvest-stored-1", "harvest-runtime-1")
        return job, d

    def _write_harvest(self, text=None):
        path = self.ws / "harvest" / "2026-12-22-demo-session.md"
        path.write_text(text if text is not None else f"# Demo\n`{self.source_id}` · 2026-12-22\n", encoding="utf-8")
        return path

    def _write_signal(self, job, *, ok=True, harvest_id="harvest-stored-1"):
        path = Path(job["signalPath"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "ok": ok,
            "sourceSessionId": self.source_id,
            "harvestSessionId": harvest_id,
            "jobId": job["jobId"],
        }), encoding="utf-8")

    def test_start_requires_workstream_cwd(self) -> None:
        with patch.object(closeout, "stored_session_cwd", return_value=""):
            with self.assertRaises(ValueError):
                closeout.start(self.source_id)
        with patch.object(closeout, "stored_session_cwd", return_value=str(self.root.parent)):
            with self.assertRaises(ValueError):
                closeout.start(self.source_id)

    def test_start_uses_project_folder_when_session_has_no_cwd(self) -> None:
        from hermes_cli import projects_db
        home = self.root.parent / "hermes-home"
        home.mkdir()
        with patch.dict(os.environ, {"HERMES_HOME": str(home)}), \
                patch.object(closeout, "stored_session_cwd", stored_session_cwd):
            with projects_db.connect_closing() as conn:
                project_id = projects_db.create_project(
                    conn, name="Demo", slug="demo", folders=[str(self.ws)], primary_path=str(self.ws))
            with contextlib.closing(sqlite3.connect(home / "state.db")) as conn:
                conn.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, cwd TEXT, project_id TEXT)")
                conn.execute("INSERT INTO sessions VALUES (?, NULL, ?)", (self.source_id, project_id))
                conn.commit()
            self.assertEqual(closeout.start(self.source_id)["job"]["slug"], "demo")

    def test_start_rejects_plugin_closeout_session(self) -> None:
        with patch.object(closeout, "_session_info", return_value={"title": "x", "source": closeout.CLOSEOUT_SOURCE}):
            with self.assertRaises(ValueError):
                closeout.start(self.source_id)

    def test_dispatch_claim_and_dispatch_payload(self) -> None:
        closeout.set_models({"harvest": {"provider": "opencode-go", "model": "glm-5.3"}})
        started = closeout.start(self.source_id, profile="work")
        job = started["job"]
        self.assertEqual(job["status"], "requested")
        self.assertEqual(self.titles[self.source_id], "🧹 Original title")
        first = closeout.work()
        self.assertEqual(first["dispatch"][0]["kind"], "dispatch")
        self.assertEqual(first["dispatch"][0]["model"], {"provider": "opencode-go", "model": "glm-5.3"})
        # A live claim is not handed out again.
        self.assertEqual(closeout.work()["dispatch"], [])
        closeout.dispatched(self.source_id, job["jobId"], "harvest-stored-1", "harvest-runtime-1")
        observing = closeout.work()["observing"]
        self.assertEqual(observing[0]["harvestRuntimeId"], "harvest-runtime-1")

    def test_no_signal_never_archives(self) -> None:
        self._write_harvest()
        job, _ = self._start_and_dispatch()
        out = closeout.work()
        self.assertEqual(out["archive"], [])
        self.assertEqual(closeout.status_for_session(self.source_id)["status"], "dispatched")
        # Turn completion without a signal marks needs_review, still no archive.
        done = closeout.turn_done(self.source_id, job["jobId"])
        self.assertEqual(done["job"]["status"], "needs_review")
        self.assertEqual(self.titles[self.source_id], "Original title")
        self.assertEqual(closeout.work()["archive"], [])

    def test_valid_signal_requires_source_reference_and_credentials(self) -> None:
        self._write_harvest()
        job, _ = self._start_and_dispatch()
        self._write_signal(job)
        out = closeout.work()
        self.assertEqual(len(out["archive"]), 1)
        self.assertEqual(out["archive"][0]["harvestStoredId"], "harvest-stored-1")
        self.assertEqual(closeout.status_for_session(self.source_id)["status"], "archiving")
        with patch.object(closeout, "_archive_stored", return_value={"ok": True}) as archive:
            done = closeout.archive_job(self.source_id, job["jobId"])
        self.assertTrue(done["ok"])
        self.assertEqual(archive.call_args.args[0], [self.source_id, "harvest-stored-1"])
        self.assertEqual(closeout.status_for_session(self.source_id)["status"], "archived")
        self.assertEqual(self.titles[self.source_id], "Original title")

    def test_signal_mismatches_are_needs_review(self) -> None:
        self._write_harvest()
        job, _ = self._start_and_dispatch()
        self._write_signal(job, harvest_id="wrong")
        out = closeout.work()
        self.assertEqual(out["archive"], [])
        self.assertEqual(closeout.status_for_session(self.source_id)["status"], "needs_review")

    def test_missing_source_file_is_needs_review(self) -> None:
        (self.ws / "harvest" / "2026-12-22-other.md").write_text("unrelated harvest\n", encoding="utf-8")
        job, _ = self._start_and_dispatch()
        self._write_signal(job)
        out = closeout.work()
        self.assertEqual(out["archive"], [])
        self.assertIn("references the source session", closeout.status_for_session(self.source_id)["error"])

    def test_possible_credentials_block_archive(self) -> None:
        self._write_harvest("session source " + self.source_id + "\napi_key: super_secret_value\n")
        job, _ = self._start_and_dispatch()
        self._write_signal(job)
        out = closeout.work()
        self.assertEqual(out["archive"], [])
        self.assertIn("credentials", closeout.status_for_session(self.source_id)["error"])

    def test_retry_after_needs_review_creates_new_job(self) -> None:
        job, _ = self._start_and_dispatch()
        closeout.turn_done(self.source_id, job["jobId"])
        self.assertEqual(self.titles[self.source_id], "Original title")
        retry = closeout.start(self.source_id)
        self.assertFalse(retry["existing"])
        self.assertNotEqual(retry["job"]["jobId"], job["jobId"])
        self.assertEqual(self.titles[self.source_id], "🧹 Original title")

    def test_failed_restores_title_and_untitled_session_roundtrips(self) -> None:
        self.titles[self.source_id] = ""
        job, _ = self._start_and_dispatch()
        self.assertEqual(self.titles[self.source_id], "🧹")
        closeout.failed(self.source_id, job["jobId"], "boom")
        self.assertEqual(closeout.status_for_session(self.source_id)["status"], "failed")
        self.assertEqual(self.titles[self.source_id], "")

    def test_model_config_validation_and_clear(self) -> None:
        self.assertEqual(closeout.read_models(), {})
        saved = closeout.set_models({"harvest": {"provider": "opencode-go", "model": "glm-5.3"}})
        self.assertEqual(saved["harvest"], {"provider": "opencode-go", "model": "glm-5.3"})
        self.assertEqual(closeout.read_models()["harvest"]["model"], "glm-5.3")
        self.assertEqual(closeout.set_models({"harvest": None}), {})
        with self.assertRaises(ValueError):
            closeout.set_models({"harvest": {"provider": "", "model": "x"}})


if __name__ == "__main__":
    unittest.main()
