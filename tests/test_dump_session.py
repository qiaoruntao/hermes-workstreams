from __future__ import annotations

import importlib.util
import sqlite3
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "workstream-closeout" / "scripts" / "dump_session.py"
spec = importlib.util.spec_from_file_location("dump_session", SCRIPT)
dump_session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dump_session)


class TypedByUserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = db = sqlite3.connect(":memory:")
        db.execute("create table sessions (id, parent_session_id, end_reason, model_config, started_at)")
        db.execute("create table messages (id integer primary key, session_id, role, content, timestamp, active, tool_calls)")
        db.execute("insert into sessions values ('s', null, null, '{}', 1)")
        db.executemany("insert into messages (session_id, role, content, timestamp, active) values ('s', ?, ?, ?, ?)", [
            ("user", "find logs", 50, 0),
            ("assistant", "I will copy them", 60, 0),
            ("user", "rule: stream over copy", 100, 0),
            ("assistant", "Streaming instead", 110, 0),
            ("user", "do it", 200, 0),
            ("user", "[CONTEXT COMPACTION \u2014 REFERENCE ONLY] summary", 200, 1),
            ("user", "do it", 200, 1),
            ("user", "[ASYNC DELEGATION BATCH COMPLETE]", 300, 1),
            ("user", "[IMPORTANT: 2 background process results arrived]", 310, 1),
            ("assistant", "ok", 400, 1),
        ])

    def test_compacted_messages_are_kept_once_and_system_rows_dropped(self) -> None:
        texts = [line.split("] ", 1)[1].strip() for line in dump_session.typed_by_user(self.db, "s")]
        self.assertEqual(texts, ["find logs", "rule: stream over copy", "do it"])

    def test_around_shows_the_compacted_exchange_between_neighbouring_user_messages(self) -> None:
        self.assertEqual(dump_session.exchange_around(self.db, "s", 3), [
            "#1 USER: find logs", "#2 ASSISTANT: I will copy them", ">>> #3 USER: rule: stream over copy",
            "#4 ASSISTANT: Streaming instead", "#5 USER: do it"])


if __name__ == "__main__":
    unittest.main()
