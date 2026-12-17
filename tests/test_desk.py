"""Behavioral tests use temporary workspaces, including the CLI checks."""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from scripts.memocabin import Conflict, Desk, in_period


ROOT = Path(__file__).resolve().parents[1]


def version(output):
    return re.search(r"\brev=(\w+)", output).group(1)


class DeskCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.desk = Desk(self.folder)
        self.desk.init()
        self.key = "shelf/search"

    def start(self):
        return version(self.desk.log(self.key, "first", next_step="check spaces", owner="studio"))

    def test_cli_picks_up_plain_markdown_created_without_setup(self):
        root = self.folder / "plain"
        path = root / "daily-notes/2021/01/2021-01-02.md"
        path.parent.mkdir(parents=True)
        text = ('# 2021-01-02 工作记录\n\n<a id="shelf.search"></a>\n## 书名搜索\n\n'
                '- 状态 · active\n- 归属 · 未指定\n- 进展 · extra spaces fail\n'
                '- 下一步 · add test\n- 依据 · sample\n')
        path.write_text(text, encoding="utf-8")
        memo = root / "context/global.md"
        memo.parent.mkdir(parents=True)
        memo.write_text('# 全局上下文\n\n<a id="shelf.rule"></a>\n## 搜索约定\n\ntitles only\n',
                        encoding="utf-8")
        desk = Desk(root)
        desk.init()
        self.assertIn("shelf/search", desk.resume())
        task = desk.resume("shelf/search")
        self.assertIn("titles only", task)
        self.assertIn("extra spaces fail", task)
        desk.log("shelf/search", "passed", state="done", rev=version(task))
        self.assertNotIn("shelf/search", desk.resume())
        self.assertEqual(text, path.read_text(encoding="utf-8"))
        self.assertIn("titles only", desk.resume("shelf/search"))

    def test_init_keeps_manual_notes(self):
        self.desk.write("context/projects.md", "hand edited")
        self.start()
        self.desk.init()
        self.assertIn("hand edited", self.desk.read("context/projects.md"))
        self.assertIn(self.key, self.desk.resume())

    def test_init_warns_about_handwritten_links_without_removing_them(self):
        board = "# 当前工作\n\n- [搜索](daily-notes/2021/01/2021-01-02.md#shelf.search) 手写交接"
        self.desk.write("WORK.md", board)
        self.assertIn("手写看板链接", self.desk.init())
        self.assertEqual(board, self.desk.rebuild())
        self.desk.write("WORK.md", "# 当前工作")
        self.start()
        self.assertNotIn("手写看板链接", self.desk.init())

    def test_one_file_per_day_and_one_section_per_task(self):
        day = date.today()
        path = f"daily-notes/{day:%Y/%m}/{day}.md"
        rev = self.start()
        other = version(self.desk.log("garden/plant", "seeds", next_step="water"))
        before = self.desk.latest("garden/plant")
        self.desk.log(self.key, "ready", next_step="publish", source="test", rev=rev)
        self.assertEqual(before, self.desk.latest("garden/plant"))
        self.assertEqual(other, before[2])
        note = self.desk.read(path)
        self.assertEqual(1, note.count("## shelf/search"))
        self.assertEqual(1, note.count('id="shelf.search"'))
        self.assertIn("first", note)
        self.assertNotIn("check spaces", note)
        self.assertIn("publish", note)
        self.assertNotIn("seeds", self.desk.resume(self.key))
        self.assertIn(f"({path}#shelf.search)", self.desk.resume())
        self.assertEqual(1, self.desk.review(day.isoformat()).count(path))

    def test_manual_markdown_and_board_order_survive_updates(self):
        day = date.today()
        path = f"daily-notes/{day:%Y/%m}/{day}.md"
        manual = f'# {day}\n\n<a id="planning"></a>\n## 方案\n\n等用户确认后再做。'
        self.desk.write(path, manual)
        self.desk.write("WORK.md", "# 当前工作\n\n## 重点事项\n\n手写条目")
        a = self.start()
        self.desk.log("garden/plant", "second", next_step="water")
        self.desk.log(self.key, "third", next_step="test", rev=a)
        self.assertTrue(self.desk.read(path).startswith(manual + "\n\n"))
        self.assertIn("用户确认", self.desk.find("用户确认"))
        board = self.desk.rebuild()
        self.assertIn("手写条目", board)
        self.assertLess(board.index("[shelf/search]"), board.index("[garden/plant]"))
        self.assertEqual(board, self.desk.rebuild())

    def test_duplicate_anchor_does_not_overwrite_journal(self):
        rev = self.start()
        path, text, _ = self.desk.latest(self.key)
        self.desk.write(path, self.desk.read(path) + "\n" + text)
        before = self.desk.read(path)
        with self.assertRaisesRegex(ValueError, "锚点重复"):
            self.desk.log(self.key, "done", state="done", rev=rev)
        self.assertEqual(before, self.desk.read(path))

    def test_only_open_work_on_board(self):
        rev = self.start()
        for state in ("blocked", "paused", "active", "done", "cancelled"):
            rev = version(self.desk.log(self.key, state, state=state, next_step="check", rev=rev))
            visible = self.desk.resume().count("[shelf/search]")
            self.assertEqual(visible, int(state in ("active", "blocked")))
            self.assertIn("studio", self.desk.resume(self.key))
        self.assertNotIn("first", self.desk.resume(self.key))
        self.assertIn("first", self.desk.latest(self.key)[1])

    def test_missing_step_and_bad_text_are_rejected(self):
        for state in ("active", "blocked"):
            with self.assertRaises(ValueError):
                self.desk.log(self.key, "working", state=state)
        with self.assertRaises(ValueError):
            self.desk.log(self.key, "line\n## bad", next_step="wait")
        self.assertEqual([], self.desk.days())

    def test_old_task_version_preserves_both_board_and_journal(self):
        rev = self.start()
        self.desk.log(self.key, "updated", next_step="check", rev=rev)
        before = self.desk.resume(), self.desk.latest(self.key)
        for wrong in (rev, "new"):
            with self.assertRaises(Conflict):
                self.desk.log(self.key, "stale", state="done", rev=wrong)
        self.assertEqual(before, (self.desk.resume(), self.desk.latest(self.key)))

    def test_cross_day_link_and_backdated_write(self):
        yesterday = datetime.now().astimezone() - timedelta(days=1)
        with patch("scripts.memocabin.datetime") as clock:
            clock.now.return_value = yesterday
            rev = self.start()
        previous = self.desk.latest(self.key)[0]
        new_rev = version(self.desk.log(self.key, "done", state="done", rev=rev))
        name, text, _ = self.desk.latest(self.key)
        link = re.search(r"\]\((.+)\)", text).group(1)
        link, fragment = link.split("#")
        self.assertEqual("shelf.search", fragment)
        self.assertNotIn("first", text)
        self.assertEqual((self.desk.path(name).parent / link).resolve(),
                         self.desk.path(previous).resolve())
        self.assertNotIn(self.key, self.desk.resume())
        with patch("scripts.memocabin.datetime") as clock:
            clock.now.return_value = yesterday
            with self.assertRaises(ValueError):
                self.desk.log(self.key, "old", state="done", rev=new_rev)

    def test_new_year_link_and_iso_week(self):
        with patch("scripts.memocabin.datetime") as clock:
            clock.now.return_value = datetime(2020, 12, 31, 12).astimezone()
            old_rev = self.start()
            clock.now.return_value = datetime(2021, 1, 1, 12).astimezone()
            rev = version(self.desk.log(self.key, "improved", next_step="test", rev=old_rev))
            self.desk.log(self.key, "verified", state="done", rev=rev)
        day = self.desk.read("daily-notes/2021/01/2021-01-01.md")
        self.assertEqual(1, day.count("[上次记录](../../2020/12/2020-12-31.md#shelf.search)"))
        self.assertNotIn("first", day)
        rev = version(self.desk.review("2020-W53"))
        path = self.desk.review("2020-W53", save="verified", rev=rev)
        self.assertEqual("context/weekly/2020-12-28.md", path)
        self.assertEqual(2, self.desk.read(path).count("](../../daily-notes/"))

    def test_memory_shares_global_context_without_clobbering_notes(self):
        prefix = "# 全局上下文\n\n## 协作约定\n\n简短回复。"
        self.desk.write("context/global.md", prefix)
        rev = version(self.desk.remember("shelf/rule", "first", source="user"))
        self.desk.remember("garden/plan", "water", source="weather")
        self.desk.remember("shelf/rule", "second", source="revision", rev=rev)
        memory = self.desk.read("context/global.md")
        self.assertTrue(memory.startswith(prefix))
        self.assertIn("water", memory)
        self.assertEqual(1, memory.count("## shelf/rule"))
        self.assertNotIn("first", memory)
        self.assertIn("second", self.desk.recall("shelf"))
        self.assertNotIn("water", self.desk.recall("shelf"))

    def test_memory_is_scoped_and_survives_closure(self):
        self.start()
        self.desk.remember("global/style", "short", source="user")
        self.desk.remember("shelf/rule", "titles", source="spec")
        self.desk.remember("garden/rule", "flowers", source="plan")
        result = self.desk.resume(self.key)
        self.assertIn("short", result)
        self.assertIn("titles", result)
        self.assertNotIn("flowers", result)
        self.assertNotIn("titles", self.desk.resume())
        self.desk.log(self.key, "done", state="done", rev=version(result))
        self.assertIn("titles", self.desk.recall("shelf"))

    def test_heading_in_fact_stays_in_scope_and_keeps_revision(self):
        self.start()
        saved = self.desk.remember("garden/plan", "## flowers", source="garden-only")
        self.assertIn("## flowers", self.desk.recall("garden"))
        for output in (self.desk.recall("shelf"), self.desk.resume(self.key),
                       self.desk.find("flowers", project="shelf")):
            self.assertNotIn("flowers", output)
            self.assertNotIn("garden-only", output)
        self.desk.remember("garden/plan", "fruit", source="update", rev=version(saved))
        self.assertNotIn("flowers", self.desk.recall("garden"))

    def test_existing_fact_can_still_be_corrected(self):
        self.desk.write("context/global.md",
                        '# Memory\n\n<a id="shelf.rule"></a>\n## Rule\n\n'
                        'old\n\n- 依据 · spec\n- 更新 · 2025-01-01\n\nextra note')
        self.desk.remember("shelf/rule", "new", source="update",
                           rev=version(self.desk.recall("shelf")))
        self.assertIn("extra note", self.desk.recall("shelf"))
        self.assertNotIn("old", self.desk.recall("shelf"))

    def test_correction_needs_source_and_current_version(self):
        key = "shelf/rule"
        with self.assertRaises(ValueError):
            self.desk.remember(key, "first", source=" ")
        rev = version(self.desk.remember(key, "old decision", source="spec"))
        self.desk.remember(key, "new decision", source="revision", rev=rev)
        with self.assertRaises(Conflict):
            self.desk.remember(key, "stale", source="elsewhere", rev=rev)
        current = self.desk.recall("shelf")
        self.assertNotIn("old decision", current)
        self.assertIn("new decision", current)

    def test_find_returns_scoped_evidence_even_after_closure(self):
        self.desk.remember("global/theme", "Use blue", source="user")
        self.desk.remember("garden/plan", "Blue flowers", source="sketch")
        self.desk.log("garden/plant", "blue pots", next_step="water")
        rev = version(self.desk.log(self.key, "Blue cover", next_step="compare"))
        self.desk.log(self.key, "done", state="done", rev=rev)
        hits = self.desk.find("BLUE", project="shelf").splitlines()
        self.assertEqual(2, len(hits))
        self.assertIn("context/global.md:", hits[0])
        self.assertRegex(hits[1], r"daily-notes/\d{4}/\d{2}/[\d-]+\.md:\d+")
        name, number, _ = re.split(r":(\d+)  ", hits[1])
        self.assertIn("Blue cover", self.desk.read(name).splitlines()[int(number) - 1])
        self.assertIn("Blue cover", hits[1])
        self.assertEqual(4, len(self.desk.find("blue").splitlines()))
        self.assertEqual(1, len(self.desk.find("blue", limit=1).splitlines()))
        with self.assertRaises(ValueError):
            self.desk.find("blue", project="../other")

    def test_corrupt_record_is_preserved(self):
        self.start()
        name = self.desk.latest(self.key)[0]
        self.desk.write(name, "manual draft")
        with self.assertRaises(ValueError):
            self.desk.log(self.key, "new", state="done", rev=self.desk.latest(self.key)[2])
        self.assertEqual("manual draft\n", self.desk.read(name))

    def test_bad_keys_cannot_escape(self):
        for key in ("../issue", "shelf/../oops", "/escape", "a/b.md", "x/Y", "a/" + "b" * 49):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.desk.remember(key, "test", source="user")

    def test_linked_parent_and_target_are_rejected(self):
        other = self.folder / "other"
        other.mkdir()
        self.desk.path("context/global.md").unlink()
        self.desk.path("context/global.md").symlink_to(other / "global.md")
        self.desk.path("daily-notes").symlink_to(other, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.start()
        with self.assertRaises(ValueError):
            self.desk.remember("global/test", "test", source="user")
        self.assertEqual([], list(other.iterdir()))
        self.desk.path("WORK.md").unlink()
        (self.desk.root / "WORK.md").symlink_to(other / "missing")
        with self.assertRaises(ValueError):
            self.desk.rebuild()
        self.assertFalse((other / "missing").exists())

    def test_rebuild_after_interrupted_board_refresh(self):
        with patch.object(self.desk, "board", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.start()
        self.assertNotIn(self.key, self.desk.resume())
        self.assertIn(self.key, self.desk.rebuild())
        self.assertIn(self.key, self.desk.resume())

    def test_calendar_boundaries_and_invalid_periods(self):
        self.assertTrue(in_period("2020-W53")("2021-01-01"))
        self.assertFalse(in_period("2021-01")("2020-12-31"))
        for period in ("2021-W53", "2021-02-29", "2022-13", "yesterday"):
            with self.assertRaises(ValueError):
                in_period(period)

    def test_review_detects_both_source_and_summary_changes(self):
        rev = self.start()
        month = date.today().strftime("%Y-%m")
        first = version(self.desk.review(month))
        self.desk.log(self.key, "changed", next_step="test", rev=rev)
        with self.assertRaises(Conflict):
            self.desk.review(month, save="stale source", rev=first)
        revised = version(self.desk.review(month))
        target = self.desk.review(month, save="checked", rev=revised)
        with self.assertRaises(Conflict):
            self.desk.review(month, save="stale review", rev=revised)
        self.assertEqual(f"context/monthly/{month}.md", target)
        self.assertIn("checked", self.desk.read(target))
        self.assertIn("](../../daily-notes/", self.desk.read(target))
        self.assertIn(" current", self.desk.review(month))
        self.desk.log("other/new", "extra work", next_step="verify")
        self.assertIn(" stale", self.desk.review(month))

    def test_claim_expires_and_old_owner_cannot_finish(self):
        self.start()
        day = date.today().isoformat()
        first = self.desk.review(day, claim=True)
        old = re.search(r"lease=(\w+)", first).group(1)
        self.assertEqual("busy", self.desk.review(day, claim=True))
        with self.assertRaises(Conflict):
            self.desk.review(day, save="without lease", rev=version(first))
        with patch("scripts.memocabin.time.time", return_value=10**10):
            second = self.desk.review(day, claim=True)
        new = re.search(r"lease=(\w+)", second).group(1)
        self.assertNotEqual(old, new)
        with self.assertRaises(Conflict):
            self.desk.review(day, save="old", rev=version(first), lease=old)
        self.desk.review(day, save="current", rev=version(second), lease=new)
        self.assertEqual("done", self.desk.review(day, claim=True))

    def cli(self, *args):
        scripts = self.folder / "scripts"
        scripts.mkdir(exist_ok=True)
        for name in ("__init__.py", "desk.py", "memocabin.py"):
            if not (scripts / name).is_file():
                shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        return subprocess.Popen([sys.executable, "-B", str(scripts / "desk.py"), *args],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def test_cli_uses_workspace_root_from_another_directory(self):
        proc = self.cli("init")
        out, err = proc.communicate(timeout=15)
        self.assertEqual(0, proc.returncode, err)
        self.assertIn("scripts/desk.py resume", out)
        self.assertFalse((self.folder / "scripts/.local").exists())
        self.assertFalse((self.folder / "scripts/WORK.md").exists())
        self.assertEqual([], list((self.folder / ".agents/skills").iterdir()))

    def test_real_processes_reject_lost_update(self):
        rev = self.start()
        writers = [self.cli("log", self.key, f"writer-{i}", "--rev", rev, "--next", "test")
                   for i in range(4)]
        for proc in writers:
            proc.communicate(timeout=15)
        self.assertEqual([0, 2, 2, 2], sorted(proc.returncode for proc in writers))
        self.assertEqual(1, self.desk.latest(self.key)[1].count("writer-"))

    def test_independent_writes_survive(self):
        writers = [self.cli("log", f"project/task{i}", "added", "--next", "check")
                   for i in range(4)]
        for proc in writers:
            _, err = proc.communicate(timeout=15)
            self.assertEqual(0, proc.returncode, err)
        self.assertEqual(4, self.desk.resume().count("[project/task"))
        files = list(self.desk.path("daily-notes").rglob("*.md"))
        self.assertEqual(1, len(files))
        self.assertEqual(4, files[0].read_text(encoding="utf-8").count("## project/task"))

    def test_demo_does_not_touch_personal_data(self):
        self.desk.remember("global/marker", "private-marker", source="test")
        before = self.desk.recall()
        proc = self.cli("demo")
        out, err = proc.communicate(timeout=15)
        self.assertEqual(0, proc.returncode, err)
        self.assertNotIn("private-marker", out)
        self.assertIn("shelf/matching", out)
        self.assertEqual(before, self.desk.recall())
        self.assertEqual([], self.desk.days())
