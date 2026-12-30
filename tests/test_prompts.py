from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from hermes_workstreams import closeout, prompts, suggest


class PromptTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name) / "demo"
        self.cards = self.ws / "harvest" / "snippets"
        self.cards.mkdir(parents=True)

    def test_suggest_lists_only_the_newest_cards(self) -> None:
        for n in range(suggest.MAX_CARDS + 1):
            card = self.cards / f"card-{n:02}.txt"
            card.write_text(f"goal x\nsource  2026-{1 + n // 28:02}-{1 + n % 28:02}-demo.md · E1\n", encoding="utf-8")
        text = suggest.render_prompt(self.ws)
        self.assertIn(f"({suggest.MAX_CARDS} of {suggest.MAX_CARDS + 1})", text)
        self.assertNotIn("card-00.txt", text)
        self.assertLess(text.index(f"card-{suggest.MAX_CARDS:02}.txt"), text.index("card-01.txt"))
        self.assertIsNone(re.search(r"{{\w+}}", text))

    def _git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.ws), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                       capture_output=True)

    def _add_cards(self, prefix: str, count: int) -> None:
        for n in range(count):
            (self.cards / f"{prefix}-{n:02}.txt").write_text("goal x\nsource  2026-01-01-demo.md\n", encoding="utf-8")

    def test_scheduled_run_lists_cards_git_sees_as_pending_and_commits_the_handed_over_ones(self) -> None:
        self._git("init")
        self._add_cards("old", 3)
        self._git("add", "-A")
        self._git("commit", "-m", "base")
        self._add_cards("new", suggest.MIN_NEW_CARDS - 1)
        handed = self.ws / "handed.txt"
        self.assertIsNone(suggest.prompt_if_enough_new_cards(self.ws, handed))
        self._add_cards("new", suggest.MIN_NEW_CARDS + 2)  # untracked cards count
        (self.cards / "old-00.txt").write_text("goal x\nsource  2026-01-01-demo.md\nok fixed line\n", encoding="utf-8")
        text = suggest.prompt_if_enough_new_cards(self.ws, handed)
        self.assertEqual(text.count("- new-"), suggest.MIN_NEW_CARDS + 2)
        self.assertLess(text.index("- new-00.txt"), text.index("- old-00.txt"))
        self.assertLess(text.index("- old-00.txt"), text.index("- old-01.txt"))  # corrected before untouched
        self.assertIn("+ok fixed line", text)
        handed.write_text("old-00.txt\n" + "".join(f"new-{n:02}.txt\n" for n in range(suggest.MIN_NEW_CARDS)), encoding="utf-8")
        self.assertIsNone(suggest.prompt_if_enough_new_cards(self.ws, handed))  # 2 cards left pending: below the minimum
        self.assertFalse(handed.exists())
        pending = suggest.pending_cards(self.ws)
        self.assertEqual(pending.added, {f"new-{suggest.MIN_NEW_CARDS}.txt", f"new-{suggest.MIN_NEW_CARDS + 1}.txt"})
        self.assertEqual(pending.modified, set())

    def test_every_fourth_round_is_a_prune_round_and_needs_new_cards(self) -> None:
        self._git("init")
        self._add_cards("old", 1)
        (self.ws / "harvest" / "advice-log.md").write_text("log\n", encoding="utf-8")
        self._git("add", "-A")
        self._git("commit", "-m", "base")
        handed = self.ws / "handed.txt"

        def names(prefix: str) -> str:
            return "".join(f"{prefix}-{n:02}.txt\n" for n in range(suggest.MIN_NEW_CARDS))

        for prefix in "abc":  # three normal rounds, each handing over its cards
            self._add_cards(prefix, suggest.MIN_NEW_CARDS)
            self.assertNotIn("prune round", suggest.prompt_if_enough_new_cards(self.ws, handed))
            handed.write_text(names(prefix), encoding="utf-8")
        self.assertIsNone(suggest.prompt_if_enough_new_cards(self.ws, handed))  # due, but no new cards: skipped
        self.assertEqual(suggest.reviews_since_prune(self.ws), 3)
        self._add_cards("d", suggest.MIN_NEW_CARDS)
        text = suggest.prompt_if_enough_new_cards(self.ws, handed)
        self.assertIn("This is a prune round", text)
        self.assertIsNone(re.search(r"{{\w+}}", text))
        handed.write_text("prune\n", encoding="utf-8")
        self._add_cards("e", 0)
        text = suggest.prompt_if_enough_new_cards(self.ws, handed)  # the prune resets the count; d cards still pending
        self.assertNotIn("prune round", text)
        self.assertEqual(suggest.reviews_since_prune(self.ws), 0)
        self.assertEqual(suggest.pending_cards(self.ws).added, {f"d-{n:02}.txt" for n in range(suggest.MIN_NEW_CARDS)})

    def test_a_scheduled_run_waits_until_the_previous_one_is_decided(self) -> None:
        self._git("init")
        self._add_cards("old", 1)
        self._git("add", "-A")
        self._git("commit", "-m", "base")
        out = self.ws / "cron-output"
        out.mkdir()
        handed = self.ws / "handed.txt"
        self._add_cards("new", suggest.MIN_NEW_CARDS)
        self.assertIsNotNone(suggest.prompt_if_enough_new_cards(self.ws, handed, out))  # no report yet
        report = out / "run1.md"
        report.write_text("# Cron\n## Response\n\n3 suggestions\n", encoding="utf-8")
        os.utime(report, (time.time() - 100, time.time() - 100))
        self.assertIsNone(suggest.prompt_if_enough_new_cards(self.ws, handed, out))  # delivered, not decided
        failed = out / "run2.md"
        failed.write_text("# Cron\n## Response\n\n", encoding="utf-8")  # a failed run does not hide run1
        self.assertIsNone(suggest.prompt_if_enough_new_cards(self.ws, handed, out))
        handed.write_text("new-00.txt\n", encoding="utf-8")  # the chat decided: the next run commits it first
        text = suggest.prompt_if_enough_new_cards(self.ws, handed, out)
        self.assertIsNone(text)  # 9 cards left pending: below the minimum, but no longer blocked
        self.assertFalse(suggest.previous_run_undecided(self.ws, out))
        silent = out / "run3.md"
        silent.write_text("# Cron\n## Response\n\n[SILENT]\n", encoding="utf-8")
        self.assertFalse(suggest.previous_run_undecided(self.ws, out))

    def test_a_new_user_rule_is_listed_even_when_newer_cards_fill_the_prompt(self) -> None:
        self._add_cards("card", suggest.MAX_CARDS)
        (self.cards / "a-rule.txt").write_text("rule     x\nsource   2025-01-01-demo.md\n", encoding="utf-8")
        text = suggest.render_prompt(self.ws)
        self.assertLess(text.index("- a-rule.txt"), text.index("- card-"))

    def test_outside_git_every_card_is_pending(self) -> None:
        self._add_cards("card", suggest.MIN_NEW_CARDS)
        self.assertEqual(len(suggest.pending_cards(self.ws).added), suggest.MIN_NEW_CARDS)

    def test_suggest_without_cards_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            suggest.render_prompt(self.ws)

    def test_closeout_prompt_fills_every_placeholder(self) -> None:
        text = closeout._closeout_prompt({"sourceId": "src-1", "harvestStoredId": "har-1", "jobId": "job-1",
                                          "workstreamPath": str(self.ws), "signalPath": "/tmp/signal.json"})
        self.assertIsNone(re.search(r"{{\w+}}", text))
        self.assertIn('{"ok": true, "sourceSessionId": "src-1", "harvestSessionId": "har-1", "jobId": "job-1"}', text)

    def test_linked_step_files_exist(self) -> None:
        for files in prompts.step_files().values():
            for file in files:
                self.assertTrue(Path(file["path"]).is_file(), file["path"])


if __name__ == "__main__":
    unittest.main()
