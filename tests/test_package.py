"""Release checks keep the public template separate from personal work."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import re
import shutil
import tempfile
import unittest
import zipfile

from scripts.memocabin import Desk, SEEDS
from scripts.pack import build, members, refresh
from scripts.release import MANIFEST, ROOT, UPGRADER, digest, make_manifest, parse_manifest


FILES = members(ROOT)


class PackageCase(unittest.TestCase):
    def copy_template(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name in FILES:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if name in SEEDS:
                target.write_text(SEEDS[name], encoding="utf-8")
            else:
                shutil.copyfile(ROOT / name, target)
        manifest = root / MANIFEST
        version, files = parse_manifest(manifest.read_bytes())
        manifest.write_bytes(make_manifest(root, version, files))
        return root

    def test_public_members_and_metadata(self):
        root = self.copy_template()
        data = build(root)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(b"", archive.comment)
            self.assertEqual(["memocabin/" + name for name in sorted(set(FILES))],
                             archive.namelist())
            for member in archive.infolist():
                self.assertEqual((1980, 1, 1, 0, 0, 0), member.date_time)
                self.assertEqual(0o100644, member.external_attr >> 16)
                self.assertFalse(member.extra or member.comment)
                content = archive.read(member)
                name = member.filename.split("/", 1)[1]
                self.assertEqual((root / name).read_bytes(), content)
                self.assertTrue(content.decode("utf-8").endswith("\n"))

    def test_full_release_contains_the_routes_and_updater(self):
        root = self.copy_template()
        with zipfile.ZipFile(io.BytesIO(build(root))) as archive:
            paths = {p.split("/", 1)[1] for p in archive.namelist()}
            required = {MANIFEST, UPGRADER, "scripts/release.py", "scripts/pack.py",
                        "scripts/memocabin.py", "scripts/desk.py", "docs/upgrade.md",
                        "assets/memo.svg", "LICENSE"}
            self.assertFalse(required - paths, required - paths)
            self.assertFalse({p for p in paths if "/" not in p and p.endswith(".py")})
            version, files = parse_manifest(archive.read("memocabin/" + MANIFEST))
            self.assertEqual({MANIFEST, *files, *SEEDS}, paths)
            self.assertNotIn(MANIFEST, files)
            self.assertEqual(files[UPGRADER], digest(archive.read("memocabin/" + UPGRADER)))
            entry = archive.read("memocabin/AGENTS.md")
            expected, official = parse_manifest((ROOT / MANIFEST).read_bytes())
            self.assertEqual(expected, version)
            prefix = ".agents/skills/"
            skills = {"memocabin-review", "workspace-sync", "workspace-upgrade"}
            self.assertEqual(skills, {p[len(prefix):].split("/", 1)[0]
                                      for p in paths if p.startswith(prefix)})
            for skill in skills:
                path = prefix + skill + "/SKILL.md"
                self.assertIn(path, paths)
                if digest(entry) == official["AGENTS.md"]:
                    self.assertIn("](" + path + ")", entry.decode("utf-8"))

    def test_license_is_verified_and_only_allowed_at_the_root(self):
        root = self.copy_template()
        version, files = parse_manifest((root / MANIFEST).read_bytes())
        with zipfile.ZipFile(io.BytesIO(build(root))) as archive:
            notice = archive.read("memocabin/LICENSE")
            self.assertEqual(files["LICENSE"], digest(notice))
            self.assertEqual((root / "LICENSE").read_bytes(), notice)
        (root / "LICENSE").write_text("Local notice\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "LICENSE"):
            build(root)
        for name in ("LICENSE.local", "context/LICENSE", "docs/LICENSE"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                make_manifest(root, version, [*files, name])

    def test_personal_use_does_not_change_archive(self):
        root = self.copy_template()
        clean = build(root)
        desk = Desk(root)
        desk.init()
        desk.log("personal/example", "private-marker", next_step="check")
        desk.remember("global/private", "private-marker", source="test")
        for name in (".git/config", ".env", "notes.md", "out/cache", ".agents/local.md",
                     "docs/draft.md", "environment.local.md", "context/projects.md",
                     "context/global.md", ".agents/skills/demo/SKILL.md",
                     ".agents/skills/demo/agents/openai.yaml", ".agents/skills/workspace-sync/private.md"):
            item = root / name
            item.parent.mkdir(parents=True, exist_ok=True)
            item.write_text("private-marker", encoding="utf-8")
        self.assertEqual(clean, build(root))

    def test_customized_official_file_blocks_public_export(self):
        root = self.copy_template()
        (root / "AGENTS.md").write_text("private-marker\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            build(root)

    def test_refresh_rejects_used_desks_even_without_init(self):
        for name in [*SEEDS, "daily-notes/day.md", "context/weekly/week.md",
                     ".local/state", "environment.local.md", ".agents/skills/custom/SKILL.md"]:
            with self.subTest(name=name):
                root = self.copy_template()
                before = (root / MANIFEST).read_bytes()
                item = root / name
                item.parent.mkdir(parents=True, exist_ok=True)
                item.write_text("personal\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    refresh(root, "")
                self.assertEqual(before, (root / MANIFEST).read_bytes())

    def test_refresh_requires_review_of_exact_changes(self):
        root = self.copy_template()
        before = (root / MANIFEST).read_bytes()
        entry = root / "AGENTS.md"

        def preview():
            with redirect_stdout(io.StringIO()) as output:
                refresh(root, "")
            self.assertIn("AGENTS.md", output.getvalue())
            self.assertNotIn("personal", output.getvalue())
            return output.getvalue().split()[-1]

        entry.write_text("personal\n", encoding="utf-8")
        plan = preview()
        self.assertEqual(before, (root / MANIFEST).read_bytes())
        with self.assertRaises(ValueError):
            build(root)
        entry.write_text("public\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            refresh(root, plan)
        self.assertEqual(before, (root / MANIFEST).read_bytes())
        with redirect_stdout(io.StringIO()):
            refresh(root, preview())
        self.assertTrue(build(root))

    def test_symlinked_file_is_refused(self):
        root = self.copy_template()
        member = root / "README.md"
        member.unlink()
        member.symlink_to(root / "scripts/desk.py")
        with self.assertRaises(ValueError):
            build(root)

    def test_symlinked_directory_is_refused(self):
        root = self.copy_template()
        docs = root / "docs"
        docs.rename(root / "renamed")
        docs.symlink_to(root / "renamed", target_is_directory=True)
        with self.assertRaises(ValueError):
            build(root)

    def test_hard_link_is_refused(self):
        root = self.copy_template()
        os.link(root / "README.md", root / "another-name")
        with self.assertRaises(ValueError):
            build(root)

    def check_links(self, root):
        public = {(root / name).resolve() for name in FILES}
        _, official = parse_manifest((root / MANIFEST).read_bytes())
        for name, checksum in official.items():
            item = root / name
            if item.suffix != ".md" or digest(item.read_bytes()) != checksum:
                # A customized entry point may reference private files outside the release.
                continue
            body = item.read_text(encoding="utf-8")
            links = re.findall(r"\]\(([^)]+)\)", body)
            links.extend(re.findall(r'<img\s+[^>]*?src="([^"]+)"', body))
            for url in links:
                file, _, anchor = url.partition("#")
                target = (item.parent / file).resolve() if file else item
                self.assertIn(target, public, f"{item.name} -> {url}")
                if anchor:
                    self.assertIn(f'id="{anchor}"', target.read_text(encoding="utf-8"))
            if item.name == "SKILL.md":
                name = item.parent.name
                self.assertTrue(body.startswith(f"---\nname: {name}\ndescription: "))
                ui = item.parent / "agents/openai.yaml"
                self.assertIn(ui.resolve(), public)
                self.assertIn("$" + name, ui.read_text(encoding="utf-8"))

    def test_markdown_links_and_skill_metadata(self):
        self.check_links(ROOT)

    def test_private_links_are_not_required_by_template_tests(self):
        root = self.copy_template()
        guide = root / "AGENTS.md"
        guide.write_text("[custom](.agents/skills/local/SKILL.md)\n", encoding="utf-8")
        self.check_links(root)
