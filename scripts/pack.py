"""Build a reproducible blank template. Do not export user records."""

import argparse
import io
import os
from pathlib import Path
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.memocabin import SEEDS
from scripts.release import (MANIFEST, ROOT, checked_path, digest, make_manifest,
                             parse_manifest, read_local, verified_files)


def members(root):
    _, files = parse_manifest(checked_path(root, MANIFEST).read_bytes())
    return sorted([MANIFEST, *files, *SEEDS])


def build(root):
    manifest = checked_path(root, MANIFEST).read_bytes()
    public = verified_files(manifest, lambda name: read_local(root, name))
    public.update({name: text.encode() for name, text in SEEDS.items()})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in sorted(public.items()):
            info = zipfile.ZipInfo("memocabin/" + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()


def refresh(root, approval):
    """Only re-baseline reviewed template bytes, never a working desk."""
    item = checked_path(root, MANIFEST)
    original = item.read_bytes()
    version, files = parse_manifest(original)
    for name in (".local", "environment.local.md", ".env", "daily-notes"):
        if (root / name).is_symlink() or (root / name).exists():
            raise ValueError("检测到个人工作区，请改用独立空白模板")
    for name, text in SEEDS.items():
        path = root / name
        if (path.parent.is_symlink() or path.is_symlink() or not path.is_file()
                or path.read_bytes() != text.encode()):
            raise ValueError(f"初始记录不为空或不完整 {name}，请改用独立空白模板")
    for folder in ("context", ".agents/skills"):
        known = {Path(name).relative_to(folder).parts[0] for name in (*files, *SEEDS)
                 if name.startswith(folder + "/")}
        if any(path.name not in known | {".DS_Store"} for path in (root / folder).iterdir()):
            raise ValueError(f"{folder} 包含模板以外的内容，请改用独立空白模板")
    updated = make_manifest(root, version, files)
    token = digest(original + updated)[:24]
    if approval and approval != token:
        raise ValueError("内容已变化或确认号不符，请重新预览")
    if updated == original:
        print(f"{version} 清单已是最新。")
        return
    if not approval:
        for name, value in parse_manifest(updated)[1].items():
            if value != files[name]:
                print(name)
        print(f"确认变更可公开后使用 --refresh {token}")
        return
    item.write_bytes(updated)
    print(f"{version} 清单已刷新。发布前请复查所有受管文件。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="打印发布清单")
    mode.add_argument("--refresh", nargs="?", const="", metavar="PLAN",
                      help="仅维护者在公开模板中预览变更，传入确认号后刷新清单")
    args = parser.parse_args()
    if args.list:
        print("\n".join(members(ROOT)))
        return
    if args.refresh is not None:
        refresh(ROOT, args.refresh)
        return
    data = build(ROOT)
    output = ROOT / "dist"
    if output.is_symlink():
        raise ValueError("输出目录不能是符号链接")
    output.mkdir(exist_ok=True)
    file = tempfile.NamedTemporaryFile(dir=output, delete=False)
    tmp = Path(file.name)
    try:
        with file:
            file.write(data)
        os.replace(tmp, output / "memocabin.zip")
    finally:
        tmp.unlink(missing_ok=True)
    print(f"dist/memocabin.zip ({len(members(ROOT))} files)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        sys.exit(str(error))
