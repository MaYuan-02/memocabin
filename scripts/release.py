"""Rules shared by the release packer and the private workspace updater."""

import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
UPGRADE_SKILL = ".agents/skills/workspace-upgrade"
MANIFEST = f"{UPGRADE_SKILL}/manifest.json"
UPGRADER = f"{UPGRADE_SKILL}/scripts/upgrade.py"
VERSION_RE = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
ALLOWED = re.compile(
    r"(?:\.gitignore|AGENTS\.md|LICENSE|README(?:\.en)?\.md|environment\.example\.md|"
    r"assets/memo\.svg|"
    rf"{re.escape(UPGRADER)}|"
    r"(?:scripts|tests)/[a-z_][a-z0-9_]*\.py|"
    r"docs/[a-z0-9_-]+\.md|"
    r"\.agents/skills/(?:memocabin-review|workspace-sync|workspace-upgrade)/"
    r"(?:SKILL\.md|agents/openai\.yaml))"
)


def validate_manifest(version, names):
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise ValueError("模板版本需为 vX.Y.Z")
    if "AGENTS.md" not in names:
        raise ValueError("发布清单缺少助手入口")
    for name in names:
        if not ALLOWED.fullmatch(name):
            raise ValueError(f"不允许由模板管理的路径 {name!r}")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def text_bytes(data, name):
    text = data.decode("utf-8")
    if "\0" in text or "\r" in text or not text.endswith("\n"):
        raise ValueError(f"需要 UTF-8 纯文本和 LF 换行 {name}")
    return data


def checked_path(root, name):
    if not (name == MANIFEST or ALLOWED.fullmatch(name)):
        raise ValueError(f"路径不属于模板 {name!r}")
    item = root
    for part in Path(name).parts:
        item = item / part
        if item.is_symlink():
            raise ValueError(f"拒绝符号链接 {name}")
    if item.exists() and (not item.is_file() or item.stat().st_nlink != 1):
        raise ValueError(f"需要独立的普通文件 {name}")
    return item


def read_local(root, name):
    item = checked_path(root, name)
    return item.read_bytes() if item.exists() else None


def parse_manifest(data):
    result = json.loads(data)
    if not isinstance(result, dict) or set(result) != {"version", "files"}:
        raise ValueError("升级清单需要 version 和 files")
    version, files = result["version"], result["files"]
    if not isinstance(files, dict):
        raise ValueError("files 应为文件与摘要的映射")
    validate_manifest(version, files)
    return version, files


def make_manifest(root, version, names):
    validate_manifest(version, names)
    hashes = {}
    for name in sorted(names):
        data = checked_path(root, name).read_bytes()
        hashes[name] = digest(text_bytes(data, name))
    return (json.dumps({"version": version, "files": hashes}, indent=2) + "\n").encode()


def verified_files(manifest, reader, *, tag=None):
    version, expected_files = parse_manifest(manifest)
    if tag is not None and version != tag:
        raise ValueError(f"{tag} 与清单版本 {version} 不一致")
    files = {MANIFEST: manifest}
    for name, expected in expected_files.items():
        data = reader(name)
        if data is None or digest(data) != expected:
            raise ValueError(f"文件与发行清单不符 {name}")
        files[name] = text_bytes(data, name)
    return files
