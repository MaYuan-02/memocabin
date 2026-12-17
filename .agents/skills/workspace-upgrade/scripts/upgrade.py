"""Preview a template update, then apply the exact reviewed plan locally."""

import argparse
from dataclasses import dataclass, field
import difflib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
# This script lives in .agents/skills/workspace-upgrade/scripts/.
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from scripts.memocabin import Desk, SEEDS
from scripts.release import (MANIFEST, ROOT, VERSION_RE, checked_path, digest,
                             parse_manifest, read_local, text_bytes, verified_files)


def git(folder, *args):
    command = ["git", "--no-optional-locks", "-C", str(folder), *args]
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        result = subprocess.run(command, env=env, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        # The exception includes the full argv, which can contain private locations.
        raise ValueError(f"Git {args[0]} 超时，请检查连接和仓库配置") from None
    if result.returncode:
        raise ValueError(f"Git {args[0]} 失败（退出码 {result.returncode}），请检查仓库配置和访问权限")
    return result.stdout


def source_location(root, source):
    if not source:
        try:
            source = git(root, "config", "--local", "--get", "memocabin.source").decode().strip()
        except ValueError:
            raise ValueError("请用 --source 指定可信模板的 HTTPS 地址或本地 Git 目录")
    source = str(source)
    try:
        url = urlsplit(source)
    except ValueError:
        raise ValueError("模板来源地址格式无效") from None
    if not url.scheme and Path(source).is_dir():
        return str(Path(source).resolve())
    if (url.scheme == "https" and url.hostname
            and url.username is None and url.password is None
            and not url.query and not url.fragment):
        return source
    raise ValueError("只接受无凭据的 HTTPS 地址或本地 Git 目录")


def version_number(label):
    match = VERSION_RE.fullmatch(label)
    if not match:
        raise ValueError("版本需为 vX.Y.Z")
    return tuple(map(int, match.groups()))


def snapshot(repo, tag):
    ref = f"refs/tags/{tag}^{{commit}}"
    tree = git(repo, "ls-tree", "-r", "-z", ref)
    blobs = {}
    for row in tree.split(b"\0"):
        if row.startswith(b"100644 blob ") or row.startswith(b"100755 blob "):
            meta, name = row.split(b"\t", 1)
            blobs[name.decode()] = meta.split()[-1].decode()

    def read(name):
        if name not in blobs:
            raise ValueError(f"{tag} 缺少普通文件 {name}")
        return git(repo, "cat-file", "blob", blobs[name])

    return verified_files(read(MANIFEST), read, tag=tag)


def releases(root, source, target):
    """Fetch tags into a disposable repository. Never use the private remote."""
    current, _ = parse_manifest(checked_path(root, MANIFEST).read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        git(tmp, "init", "--quiet", "--bare", "--template=")
        refs = git(tmp, "ls-remote", "--refs", "--tags", "--", source).decode()
        tags = {row.split("refs/tags/", 1)[1] for row in refs.splitlines()
                if "refs/tags/" in row}
        stable = {t for t in tags if VERSION_RE.fullmatch(t)}
        if current not in stable:
            raise ValueError(f"模板缺少基准标签 {current}，请核对来源")
        target = target or max(stable, key=version_number)
        if target not in stable or version_number(target) < version_number(current):
            raise ValueError("请选择存在且不低于当前版本的稳定标签")
        specs = [f"refs/tags/{tag}:refs/tags/{tag}" for tag in sorted({current, target})]
        git(tmp, "fetch", "--quiet", "--no-tags", "--depth=1", "--", source, *specs)
        base = snapshot(tmp, current)
        if read_local(root, MANIFEST) != base[MANIFEST]:
            raise ValueError("本地清单与基准标签不一致，请核对版本和来源")
        new = snapshot(tmp, target) if target != current else base
        return current, target, base, new


def merge_text(local, base, new):
    with tempfile.TemporaryDirectory() as tmp:
        paths = [Path(tmp) / name for name in ("local", "base", "template")]
        for item, data in zip(paths, (local, base, new)):
            item.write_bytes(data)
        result = subprocess.run(
            ["git", "merge-file", "-p", "--diff3", "-L", "local", "-L", "base",
             "-L", "template", *paths], cwd=tmp, capture_output=True)
        if not 0 <= result.returncode <= 127:
            raise ValueError("Git 无法合并该文件")
        return result.stdout, result.returncode != 0


@dataclass
class Plan:
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)
    conflicts: dict = field(default_factory=dict)

    @property
    def changes(self):
        return [name for name in self.after if self.before[name] != self.after[name]]

    @property
    def fingerprint(self):
        def hashes(data):
            return {k: digest(v) if v is not None else None for k, v in data.items()}
        payload = [hashes(self.before), hashes(self.after), self.actions]
        return digest(json.dumps(payload, sort_keys=True).encode())[:24]


def make_plan(root, base, new, choices):
    plan = Plan()
    unused = set(choices)
    for name in sorted(set(base) | set(new)):
        old, updated = base.get(name), new.get(name)
        local = read_local(root, name)
        plan.before[name] = local
        plan.after[name] = local
        if name == MANIFEST and local != old:
            raise ValueError("本地发行清单已改变，请核对来源并重新预览")
        if old == updated or local == updated:
            continue
        if local == old:
            plan.after[name] = updated
            plan.actions[name] = "add" if old is None else "delete" if updated is None else "update"
            continue
        details = "新增同名文件或一方删除，另一方修改"
        if None not in (local, old, updated):
            merged, conflict = merge_text(local, old, updated)
            if not conflict:
                plan.actions[name], plan.after[name] = "merge", merged
                continue
            details = merged.decode()
        if name not in choices:
            plan.conflicts[name] = details
            continue
        unused.remove(name)
        choice = choices[name]
        if choice == "resolved":
            result = Desk(root).path(".local/resolved/" + name).read_bytes()
            text_bytes(result, name)
            if any(row.startswith((b"<<<<<<<", b"|||||||", b"=======", b">>>>>>>"))
                   for row in result.splitlines()):
                raise ValueError(f"{name} 仍有冲突标记")
        else:
            result = local if choice == "local" else updated
        plan.after[name] = result
        plan.actions[name] = choice
    if unused:
        raise ValueError("只能处理当前冲突清单中的文件 " + ", ".join(sorted(unused)))
    return plan


def show_plan(plan, verbose):
    for name, action in plan.actions.items():
        print(f"{action:10} {name}")
        if verbose and name != MANIFEST:
            lines = [(values[name] or b"").decode().splitlines(keepends=True)
                     for values in (plan.before, plan.after)]
            print("".join(difflib.unified_diff(*lines, "local/" + name, "new/" + name)))
    for name, detail in plan.conflicts.items():
        print(f"conflict   {name}")
        if verbose:
            print(detail)
    if not plan.conflicts and plan.changes:
        print("plan=" + plan.fingerprint)


def validate(files):
    """Exercise the merged template on blank records before replacing anything."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in files.items():
            if data is not None:
                path = checked_path(Path(tmp), name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        for name, body in SEEDS.items():
            item = Path(tmp) / name
            item.parent.mkdir(parents=True, exist_ok=True)
            item.write_text(body, encoding="utf-8")
        if not list((Path(tmp) / "tests").glob("test_*.py")):
            raise ValueError("候选版本缺少测试")
        run = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
                             cwd=tmp, timeout=180, capture_output=True, text=True)
        if run.returncode:
            raise ValueError(run.stdout + run.stderr + "候选版本测试未通过，未写入工作区")
        return run.stderr.strip()


def require_clean(root):
    if Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root.resolve():
        raise ValueError("请在独立的私有 Git 仓库中应用升级")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("请先保存本地改动，在干净的工作区执行升级")


def replace(root, name, data):
    target = checked_path(root, name)
    if data is None:
        target.unlink(missing_ok=True)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False)
    try:
        with tmp:
            tmp.write(data)
        if target.exists():
            os.chmod(tmp.name, target.stat().st_mode & 0o777)
        os.replace(tmp.name, target)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def apply_plan(root, plan, expected, commit_message=None):
    if plan.conflicts or not plan.changes or expected != plan.fingerprint:
        raise ValueError("预览已变化或存在冲突，请重新检查")
    require_clean(root)
    report = validate(plan.after)
    with Desk(root).lock(create=True):
        require_clean(root)
        if any(read_local(root, k) != v for k, v in plan.before.items()):
            raise ValueError("测试期间文件发生变化，请重新预览")
        written = []
        try:
            # Advance the release baseline only after all managed writes succeed.
            for name in sorted(plan.changes, key=lambda path: path == MANIFEST):
                replace(root, name, plan.after[name])
                written.append(name)
        except Exception:
            for name in reversed(written):
                replace(root, name, plan.before[name])
            raise
        commit = None
        if commit_message:
            try:
                added = [k for k in written if plan.before[k] is None]
                if added:
                    git(root, "add", "--intent-to-add", "--", *added)
                git(root, "commit", "--only", "-m", commit_message, "--", *written)
                commit = git(root, "rev-parse", "--short", "HEAD").decode().strip()
            except (ValueError, OSError, subprocess.SubprocessError) as error:
                raise ValueError(f"升级文件已写入，请核对本地提交状态。{error}") from error
        return report, commit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", help="可信模板的 HTTPS 地址或本地 Git 目录")
    parser.add_argument("--to", help="目标稳定标签，默认选择最新稳定版")
    parser.add_argument("--diff", action="store_true", help="显示本地差异和冲突内容")
    parser.add_argument("--apply", metavar="PLAN", help="按已预览的计划编号测试并写入")
    parser.add_argument("--commit", action="store_true", help="仅提交本次升级的文件，不推送")
    for flag in ("local", "template", "resolved"):
        parser.add_argument("--" + flag, action="append", default=[], metavar="PATH",
                            help="冲突时采用本地、模板或人工合并的文件，可重复")
    args = parser.parse_args()
    if args.commit and not args.apply:
        parser.error("--commit 需要 --apply PLAN")
    choices = {}
    for flag in ("local", "template", "resolved"):
        for name in getattr(args, flag):
            if name in choices:
                parser.error("同一文件只能选择一次")
            choices[name] = flag
    root = ROOT
    source = source_location(root, args.source)
    current, target, base, new = releases(root, source, args.to)
    print(f"{current} -> {target}")
    if current == target:
        print("已是目标版本。")
        return 0
    plan = make_plan(root, base, new, choices)
    show_plan(plan, args.diff)
    if plan.conflicts:
        print("存在冲突，工作区未改变。请用 --diff 检查并为每个冲突选择处理方式。")
        return 2
    if args.apply:
        message = f"Update MemoCabin template to {target}" if args.commit else None
        report, commit = apply_plan(root, plan, args.apply, message)
        print(report)
        print("已应用到本机，未推送。")
        if commit:
            print("本地提交 " + commit)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
