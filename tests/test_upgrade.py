"""Use unrelated local Git histories. No network or personal repository is needed."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.memocabin import Desk
from scripts.release import (MANIFEST, ROOT, UPGRADER, make_manifest,
                             parse_manifest, read_local, verified_files)

with patch.object(sys, "path", [str((ROOT / UPGRADER).parent), *sys.path]):
    import upgrade


def write(folder, name, data):
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def release(folder, version, files):
    for name, data in files.items():
        write(folder, name, data)
    manifest = make_manifest(folder, version, files)
    write(folder, MANIFEST, manifest)
    return {**files, MANIFEST: manifest}


def init_repo(root):
    root.mkdir()
    run = upgrade.git
    run(root, "init", "--quiet", "--template=")
    for key, value in [("user.name", "Demo"), ("user.email", "demo"),
                       ("commit.gpgsign", "false"), ("core.hooksPath", ".no-hooks"),
                       ("core.excludesFile", ".no-excludes")]:
        run(root, "config", "--local", key, value)


def commit(root, title):
    upgrade.git(root, "add", "-A")
    upgrade.git(root, "commit", "-qm", title)


class UpgradeCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = release(self.root, "v1.0.0", {"AGENTS.md": b"first\nunchanged\nlast\n"})
        self.new = release(self.root / "next", "v1.1.0", {"AGENTS.md": b"new\nunchanged\nlast\n"})

    def plan(self, choices=None):
        return upgrade.make_plan(self.root, self.base, self.new, choices or {})

    def test_source_refuses_all_userinfo(self):
        host = "example.invalid/template"
        clean = "https://" + host
        self.assertEqual(clean, upgrade.source_location(self.root, clean))
        for info in ("demo", "demo:sample", ":sample", ":", ""):
            with self.subTest(info=info), self.assertRaises(ValueError):
                upgrade.source_location(self.root, "https://" + info + "@" + host)

    def test_remote_errors_never_repeat_location(self):
        detail = "private-location"
        with patch.object(upgrade.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 1, stderr=detail.encode())
            with self.assertRaises(ValueError) as failure:
                upgrade.git(self.root, "ls-remote", detail)
            self.assertNotIn(detail, str(failure.exception))
            run.side_effect = subprocess.TimeoutExpired(["git", detail], 1)
            with self.assertRaises(ValueError) as timeout:
                upgrade.git(self.root, "fetch", detail)
            self.assertNotIn(detail, str(timeout.exception))

    def test_merge_preserves_independent_user_edits(self):
        write(self.root, "AGENTS.md", b"first\nunchanged\nmine\n")
        plan = self.plan()
        self.assertEqual("merge", plan.actions["AGENTS.md"])
        self.assertEqual(b"new\nunchanged\nmine\n", plan.after["AGENTS.md"])
        self.assertEqual(b"first\nunchanged\nmine\n", read_local(self.root, "AGENTS.md"))

    def test_conflict_blocks_all_writes_and_can_be_resolved(self):
        write(self.root, "AGENTS.md", b"mine\nunchanged\nlast\n")
        plan = self.plan()
        self.assertIn("<<<<<<< local", plan.conflicts["AGENTS.md"])
        with self.assertRaises(ValueError):
            upgrade.apply_plan(self.root, plan, plan.fingerprint)
        self.assertEqual(self.base[MANIFEST], read_local(self.root, MANIFEST))
        self.assertTrue(self.plan({"AGENTS.md": "local"}).after["AGENTS.md"].startswith(b"mine"))
        theirs = self.plan({"AGENTS.md": "template"})
        self.assertEqual(self.new["AGENTS.md"], theirs.after["AGENTS.md"])
        write(self.root, ".local/resolved/AGENTS.md", b"merged\n")
        merged = self.plan({"AGENTS.md": "resolved"})
        self.assertEqual(b"merged\n", merged.after["AGENTS.md"])
        self.assertNotEqual(merged.fingerprint, theirs.fingerprint)
        write(self.root, ".local/resolved/AGENTS.md", b"<<<<<<< local\n")
        with self.assertRaises(ValueError):
            self.plan({"AGENTS.md": "resolved"})

    def test_add_add_and_modify_delete_require_a_choice(self):
        self.base["docs/old.md"] = b"before\n"
        self.new["docs/new.md"] = b"created\n"
        for name in ("docs/old.md", "docs/new.md"):
            write(self.root, name, b"mine\n")
        self.assertEqual({"docs/old.md", "docs/new.md"}, set(self.plan().conflicts))
        (self.root / "AGENTS.md").unlink()
        self.assertIn("AGENTS.md", self.plan().conflicts)

    def test_stale_preview_and_spurious_choice_are_rejected(self):
        old = self.plan().fingerprint
        write(self.root, "AGENTS.md", b"first\nunchanged\nmine\n")
        with self.assertRaisesRegex(ValueError, "预览"):
            upgrade.apply_plan(self.root, self.plan(), old)
        with self.assertRaises(ValueError):
            self.plan({"AGENTS.md": "local"})

    def test_private_paths_cannot_enter_manifest(self):
        for name in ("WORK.md", "daily-notes/sample.md", "context/global.md",
                     ".agents/skills/notes/SKILL.md", ".agents/skills/notes/agents/openai.yaml",
                     "environment.local.md", "desk.py", "memocabin.py",
                     ".git/config", "../AGENTS.md", "docs/../WORK.md", "/AGENTS.md",
                     MANIFEST, "docs/local.env", "assets/private.svg",
                     ".agents/skills/workspace-upgrade/scripts/private.py"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                make_manifest(self.root, "v1.0.0", ["AGENTS.md", name])

    def test_manifest_version_and_tag_must_agree(self):
        with self.assertRaisesRegex(ValueError, "清单版本"):
            verified_files(self.base[MANIFEST], self.base.get, tag="v1.0.1")
        for data in (b'{}', b'{"files":{}}', b'{"version":"v2","files":{"AGENTS.md":""}}',
                     b'{"version":"v1.0.0","files":[]}'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_manifest(data)

    def test_changed_manifest_cannot_be_merged(self):
        write(self.root, MANIFEST, self.base[MANIFEST] + b"\n")
        with self.assertRaisesRegex(ValueError, "清单已改变"):
            self.plan()

    def test_bad_checksum_or_symlink_is_refused(self):
        manifest = self.base[MANIFEST]
        write(self.root, "AGENTS.md", b"modified\n")
        with self.assertRaises(ValueError):
            verified_files(manifest, lambda name: read_local(self.root, name))
        (self.root / "docs").symlink_to((self.root / MANIFEST).parent, target_is_directory=True)
        self.new["docs/bad.md"] = b"not allowed\n"
        with self.assertRaises(ValueError):
            self.plan()

    def test_io_failure_restores_previous_bytes(self):
        plan = self.plan()
        original = upgrade.replace

        def interrupt(root, name, data):
            if name == MANIFEST:
                self.assertEqual(self.new["AGENTS.md"], read_local(root, "AGENTS.md"))
                raise OSError("write interrupted")
            original(root, name, data)

        with patch.object(upgrade, "validate"), patch.object(upgrade, "require_clean"), \
                patch.object(upgrade, "replace", side_effect=interrupt):
            with self.assertRaises(OSError):
                upgrade.apply_plan(self.root, plan, plan.fingerprint)
        self.assertEqual(self.base["AGENTS.md"], read_local(self.root, "AGENTS.md"))
        self.assertEqual(self.base[MANIFEST], read_local(self.root, MANIFEST))

    def test_candidate_failure_precedes_all_writes(self):
        self.new["tests/test_check.py"] = b"raise ValueError('fail')\n"
        plan = self.plan()
        with patch.object(upgrade, "require_clean"):
            with self.assertRaisesRegex(ValueError, "候选版本测试未通过"):
                upgrade.apply_plan(self.root, plan, plan.fingerprint)
        for name, original in self.base.items():
            self.assertEqual(original, read_local(self.root, name))

    def test_private_repository_tracks_notes_and_excludes_device_files(self):
        repo = self.root / "personal"
        init_repo(repo)
        write(repo, ".gitignore", (ROOT / ".gitignore").read_bytes())
        desk = Desk(repo)
        desk.init()
        desk.log("books/index", "indexed", next_step="verify")
        desk.remember("books/rule", "use titles", source="sample")
        work = desk.latest("books/index")[0]
        review = desk.review(desk.days()[0])
        digest_id = review.split()[0].split("=")[1]
        summary = desk.review(desk.days()[0], save="tested", rev=digest_id)
        skill = ".agents/skills/sample/SKILL.md"
        write(repo, skill, b"custom\n")
        write(repo, ".local/resolved/AGENTS.md", b"private\n")
        write(repo, ".env", b"private\n")
        files = set(upgrade.git(repo, "ls-files", "--others", "--exclude-standard").decode().splitlines())
        self.assertEqual(files, {".gitignore", "WORK.md", "context/global.md",
                                 "context/projects.md", work, summary, skill})

    def test_real_tag_upgrade_and_private_commit(self):
        source, private = self.root / "source", self.root / "personal"
        init_repo(source)
        init_repo(private)
        first = {"AGENTS.md": self.base["AGENTS.md"], ".gitignore": b"/.local/\n/environment.local.md\n",
                 "docs/old.md": b"remove this\n",
                 "tests/test_sample.py": (b"import unittest\nclass TestExample(unittest.TestCase):\n"
                                          b"    def test_ok(self): self.assertTrue(True)\n")}
        for folder in (source, private):
            release(folder, "v1.0.0", first)
        commit(source, "first release")
        upgrade.git(source, "tag", "v1.0.0")
        upgrade.git(source, "tag", "v1.9.0")
        upgrade.git(source, "tag", "v9.0.0-beta")
        second = {**first, "AGENTS.md": self.new["AGENTS.md"], "docs/new.md": b"feature\n"}
        del second["docs/old.md"]
        (source / "docs/old.md").unlink()
        release(source, "v1.10.0", second)
        write(source, "WORK.md", b"template board\n")
        commit(source, "release")
        upgrade.git(source, "tag", "-a", "v1.10.0", "-m", "stable")
        personal = ["WORK.md", "daily-notes/today.md", "context/global.md", "environment.local.md",
                    ".agents/skills/notes/SKILL.md", ".agents/skills/notes/agents/openai.yaml",
                    ".agents/skills/workspace-sync/private.md", ".local/claim"]
        for name in personal:
            write(private, name, b"user data\n")
        write(private, "AGENTS.md", b"first\nunchanged\nmine\n")
        commit(private, "independent workspace")
        upgrade.git(private, "config", "memocabin.source", str(source))
        origin = upgrade.source_location(private, None)
        current, target, old, new = upgrade.releases(private, origin, None)
        self.assertEqual(("v1.0.0", "v1.10.0"), (current, target))
        self.assertNotIn("WORK.md", new)
        self.assertEqual(b"", upgrade.git(private, "tag", "-l"))
        plan = upgrade.make_plan(private, old, new, {})
        write(private, "WORK.md", b"pending\n")
        with self.assertRaisesRegex(ValueError, "工作区"):
            upgrade.apply_plan(private, plan, plan.fingerprint)
        write(private, "WORK.md", b"user data\n")
        report, actual = upgrade.apply_plan(private, plan, plan.fingerprint, "local upgrade")
        self.assertIn("OK", report)
        self.assertEqual(upgrade.git(private, "rev-parse", "--short", "HEAD").decode().strip(),
                         actual)
        self.assertEqual(b"new\nunchanged\nmine\n", (private / "AGENTS.md").read_bytes())
        self.assertEqual(b"", upgrade.git(private, "status", "--porcelain"))
        self.assertEqual(b"2", upgrade.git(private, "rev-list", "--count", "HEAD").strip())
        self.assertFalse((private / "docs/old.md").exists())
        self.assertTrue((private / "docs/new.md").exists())
        for name in personal:
            self.assertEqual(b"user data\n", (private / name).read_bytes())
        self.assertEqual("v1.10.0", upgrade.releases(private, origin, None)[0])
        with self.assertRaises(ValueError):
            upgrade.releases(private, origin, "v1.0.0")
