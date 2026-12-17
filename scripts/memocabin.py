"""Local, plain-text workspace. Python 3.9+ on macOS or Linux."""

import fcntl
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path


SEEDS = {
    "WORK.md": "# 当前工作\n\n暂无进行中的任务。\n",
    "context/projects.md": "# 项目索引\n\n按项目简称记录用途、入口和验收方式。设备路径写在本机配置中。\n",
    "context/global.md": "# 全局上下文\n",
}


class Conflict(ValueError):
    """The requested change was based on an older snapshot."""


SLUG = r"[a-z0-9][a-z0-9_-]{0,47}"


def slug(value):
    if not re.fullmatch(SLUG, value):
        raise ValueError("标识需用小写字母或数字开头，最多 48 位，可含 - 和 _")
    return value


def key_parts(key):
    parts = key.split("/")
    if len(parts) != 2:
        raise ValueError("请用 project/name，如 shelf/search")
    return slug(parts[0]), slug(parts[1])


def line(value):
    value = value.strip()
    if not value or not value.isprintable():
        raise ValueError("请提供非空的单行文字")
    return value


def revision(*items):
    text = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:20]


def check(actual, expected):
    if actual != expected:
        raise Conflict("版本已变化，请重新读取并合并改动，再带上对应的 --rev")


def in_period(period):
    if re.fullmatch(r"\d{4}-W\d{2}", period):
        year, week = int(period[:4]), int(period[-2:])
        date.fromisocalendar(year, week, 1)
        return lambda day: date.fromisoformat(day).isocalendar()[:2] == (year, week)
    if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", period):
        date.fromisoformat(period if len(period) == 10 else period + "-01")
        return lambda day: day.startswith(period)
    raise ValueError("周期格式为 YYYY-MM-DD、YYYY-Www 或 YYYY-MM")


OPEN = ("active", "blocked")
STATES = OPEN + ("paused", "done", "cancelled")
HEADING = re.compile(r'^(?:<a id="([^"\n]+)"></a>\n\n?)?## [^\n]+$', re.M)
BOARD_ITEM = re.compile(
    r"^- \[([^\]\n]+)\]\(daily-notes/[^)\n]+#[^)\n]+\) · (?:active|blocked) · [^\n]+\n"
    r"  - 进展 · [^\n]+\n  - 下一步 · [^\n]+\n?", re.M)
FIELDS = ("状态", "归属", "进展", "下一步", "依据")


def day_path(day):
    return f"daily-notes/{day[:4]}/{day[5:7]}/{day}.md"


def anchor(key):
    return key.replace("/", ".")


def sections(text):
    """Keep ordinary Markdown sections readable without assigning them a CLI key."""
    headings = list(HEADING.finditer(text))
    first = headings[0].start() if headings else len(text)
    if first:
        yield None, 1, text[:first].rstrip()
    seen = set()
    for index, heading in enumerate(headings):
        value = heading.group(1) or ""
        key = None
        if re.fullmatch(rf"{SLUG}\.{SLUG}", value):
            key = value.replace(".", "/")
            if key in seen:
                raise ValueError("文档中锚点重复 " + key)
            seen.add(key)
        stop = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        yield key, text.count("\n", 0, heading.start()) + 1, text[heading.start():stop].rstrip()


def merge_section(document, key, old, body):
    """Edit one anchored section without regenerating its siblings."""
    marker = f'<a id="{anchor(key)}"></a>'
    heading = HEADING.match(old)[0] if old else f"{marker}\n## {key}"
    entry = f"{heading}\n\n{body}"
    if old:
        if document.count(old) != 1:
            raise Conflict("小节已变化，请重新读取")
        return document.replace(old, entry, 1), entry
    if marker in document:
        raise ValueError("请先核对已有锚点 " + key)
    return document.rstrip() + "\n\n" + entry, entry


def review_path(period):
    if "-W" in period:
        year, week = period.split("-W")
        monday = date.fromisocalendar(int(year), int(week), 1)
        return f"context/weekly/{monday}.md"
    if len(period) == 7:
        return f"context/monthly/{period}.md"
    return f"context/reviews/{period}.md"


def task_parts(section):
    """Only the CLI's own summary is structured. Preserve free text and links."""
    heading = HEADING.match(section)
    body = section[heading.end():].lstrip("\n") if heading else section
    if not body.startswith("- 状态 · "):
        return {}, body
    rows = body.split("\n", len(FIELDS))
    fields = {}
    for label, row in zip(FIELDS, rows):
        prefix = f"- {label} · "
        if not row.startswith(prefix):
            raise ValueError("命令行任务摘要不完整，请核对日记录")
        fields[label] = row[len(prefix):]
    if len(fields) != len(FIELDS) or fields["状态"] not in STATES:
        raise ValueError("请核对日记录中的任务状态和摘要")
    return fields, rows[-1].lstrip("\n") if len(rows) > len(FIELDS) else ""


class Desk:
    def __init__(self, root):
        self.root = Path(root)

    def path(self, name):
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("路径超出工作台")
        target = self.root
        if target.is_symlink():
            raise ValueError("工作台目录不能是符号链接")
        for part in relative.parts:
            target = target / part
            if target.is_symlink():
                raise ValueError("工作台内不接受符号链接")
        return target

    def read(self, name):
        path = self.path(name)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def write(self, name, text):
        target = self.path(name)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".tmp",
                                          dir=target.parent, delete=False)
        try:
            with tmp:
                tmp.write(text.rstrip() + "\n")
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)

    @contextmanager
    def lock(self, *, create=False):
        state = self.path(".local")
        if create:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            state.mkdir(mode=0o700, exist_ok=True)
        if not state.is_dir():
            raise ValueError("请先执行 python3 scripts/desk.py init")
        with self.path(".local/lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield

    def init(self):
        with self.lock(create=True):
            defaults = dict(SEEDS)
            defaults["environment.local.md"] = self.read("environment.example.md") or "# 本机配置"
            for name, text in defaults.items():
                if not self.path(name).exists():
                    self.write(name, self.board() if name == "WORK.md" else text)
            self.path(".agents/skills").mkdir(parents=True, exist_ok=True)
            manual = BOARD_ITEM.sub("", self.read("WORK.md"))
        notice = "工作台已就绪。运行 python3 scripts/desk.py resume 查看进度。"
        if re.search(r"\]\((?:\./)?daily-notes/", manual):
            notice += "\n发现手写看板链接。完成任务后这些条目仍会保留，请按 docs/guide.md 逐项核对。"
        return notice

    def days(self):
        directory = self.path("daily-notes")
        days = []
        for path in directory.glob("????/??/????-??-??.md"):
            day = path.stem
            if (re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)
                    and self.path(day_path(day)) == path and path.is_file()):
                date.fromisoformat(day)
                days.append(day)
        return sorted(days, reverse=True)

    def latest(self, key):
        key_parts(key)
        for day in self.days():
            name = day_path(day)
            entries = {k: section for k, _, section in sections(self.read(name)) if k}
            if key in entries:
                text = entries[key]
                return name, text, revision(name, text)
        return None, "", "new"

    def board(self):
        items = {}
        seen = set()
        for day in self.days():
            name = day_path(day)
            for key, _, section in sections(self.read(name)):
                if not key or key in seen:
                    continue
                seen.add(key)
                fields, _ = task_parts(section)
                if fields.get("状态") in OPEN:
                    items[key] = (
                        f"- [{key}]({name}#{anchor(key)}) · {fields['状态']} · {day} · 归属 · {fields['归属']}\n"
                        f"  - 进展 · {fields['进展']}\n  - 下一步 · {fields['下一步']}\n")

        # Replace existing items in place to keep the user's ordering and hand-written notes.
        previous = self.read("WORK.md")
        if not previous.strip() or previous.strip() == SEEDS["WORK.md"].strip():
            previous = "# 当前工作\n"
        board = BOARD_ITEM.sub(lambda m: items.pop(m[1], ""), previous).rstrip()
        if items:
            board += "\n\n" + "".join(items.values()).rstrip()
        return SEEDS["WORK.md"].strip() if board == "# 当前工作" else board

    def rebuild(self):
        with self.lock():
            content = self.board()
            self.write("WORK.md", content)
            return content

    def log(self, key, progress, *, state="active", next_step=None,
            source="尚未核验", owner=None, rev="new"):
        key_parts(key)
        if state not in STATES or (state in OPEN and not next_step):
            raise ValueError("进行中或受阻的任务需要 --next")
        with self.lock():
            old_path, old, current = self.latest(key)
            check(current, rev)
            day = datetime.now().astimezone().date().isoformat()
            name = day_path(day)
            if old_path and old_path > name:
                raise ValueError("记录日期晚于本机日期，请检查时钟")
            journal = self.read(name) or f"# {day} 工作记录\n"
            if not journal.startswith("# "):
                raise ValueError("请先核对日记录的标题和内容 " + name)
            fields, notes = task_parts(old)
            if owner is None:
                owner = fields.get("归属", "待核对")
            values = (state, owner, progress, next_step or "无", source)
            summary = "\n".join(f"- {label} · {line(value)}" for label, value in zip(FIELDS, values))
            if old_path == name:
                if fields and (fields["进展"], fields["依据"]) != (line(progress), line(source)):
                    evidence = f"- 此前 · {fields['进展']}（{fields['依据']}）"
                    if evidence not in notes.splitlines():
                        notes = (notes + "\n" + evidence).strip()
            elif old_path:
                link = os.path.relpath(old_path, Path(name).parent)
                notes = f"[上次记录]({link}#{anchor(key)})"
            if notes:
                summary += "\n\n" + notes
            journal, entry = merge_section(journal, key, old if old_path == name else "", summary)
            self.write(name, journal)
            self.write("WORK.md", self.board())
            return f"{name}#{anchor(key)}  rev={revision(name, entry)}"

    def memory(self, project):
        if project:
            slug(project)
        result = []
        for key, _, section in sections(self.read("context/global.md")):
            if not key:
                if section and section != SEEDS["context/global.md"].strip():
                    result.append(section)
            elif key.split("/")[0] in ("global", project):
                result.append(f"{section}\ncontext/global.md#{anchor(key)}  rev={revision(section)}")
        return "\n\n".join(result) or "尚无相关记忆。"

    def find(self, query, *, project=None, limit=12):
        """Find the first matching line in each memory or daily section, including closed tasks."""
        needle = line(query).casefold()
        if project is not None:
            slug(project)
        if not 1 <= limit <= 100:
            raise ValueError("返回条数需在 1 到 100 之间")

        def candidates():
            for key, start, section in sections(self.read("context/global.md")):
                if project is None or not key or key.split("/")[0] in ("global", project):
                    yield "context/global.md", start, section
            for day in self.days():
                name = day_path(day)
                for key, start, section in sections(self.read(name)):
                    if project is None or (key and key.startswith(project + "/")):
                        yield name, start, section

        hits = []
        with self.lock():
            for name, start, text in candidates():
                for number, row in enumerate(text.splitlines(), start):
                    if needle in row.casefold():
                        hits.append(f"{name}:{number}  {row}")
                        break
                if len(hits) == limit:
                    break
        return "\n".join(hits) or "未找到匹配的记忆或任务。"

    def recall(self, project=None):
        with self.lock():
            return self.memory(project)

    def remember(self, key, fact, *, source, rev="new"):
        key_parts(key)
        with self.lock():
            name = "context/global.md"
            document = self.read(name) or SEEDS[name]
            entries = {k: text for k, _, text in sections(document) if k}
            old = entries.get(key, "")
            check(revision(old) if old else "new", rev)
            # A list item keeps a fact starting with "## " inside its project section.
            content = f"- 记忆 · {line(fact)}\n\n- 依据 · {line(source)}\n- 更新 · {date.today()}"
            if old:
                # Only replace the prior fact. Keep any hand-written context below it.
                body = old[HEADING.match(old).end():].lstrip("\n")
                previous = re.match(r"[^\n]+\n\n- 依据 · [^\n]+\n- 更新 · \d{4}-\d{2}-\d{2}(?=\n|$)", body)
                if not previous:
                    raise ValueError("该小节由手工维护，请先核对原文 " + key)
                content += body[previous.end():]
            document, entry = merge_section(document, key, old, content)
            self.write(name, document)
            return f"{name}#{anchor(key)}  rev={revision(entry)}"

    def resume(self, key=None):
        with self.lock():
            if key is None:
                return self.read("WORK.md").strip() + "\n\n" + self.memory(None)
            name, text, rev = self.latest(key)
            if not name:
                raise ValueError("未找到任务 " + key)
            current = text.split("\n- 此前 · ", 1)[0].strip()
            return (f"{current}\n{name}#{anchor(key)}  rev={rev}\n\n"
                    + self.memory(key_parts(key)[0]))

    def review(self, period, *, save=None, rev=None, claim=False, lease=None):
        """Review a bounded journal snapshot. A lease avoids duplicate drafting."""
        matches = in_period(period)
        if claim and save is not None:
            raise ValueError("领取和保存需要分开执行")
        with self.lock():
            sources = {day_path(day): self.read(day_path(day)) for day in self.days() if matches(day)}
            if not sources:
                raise ValueError("该周期没有工作记录")
            target = review_path(period)
            old = self.read(target)
            current = revision(period, sources, old)
            marker = f"<!-- inputs {revision(sources)} -->"
            fresh = old.rstrip().endswith(marker)
            ticket = f".local/{period}.json"
            pending = json.loads(self.read(ticket) or "{}")
            active = pending.get("until", 0) > time.time()
            if save is None:
                prefix = ""
                if claim:
                    if fresh:
                        return "done"
                    if active:
                        return "busy"
                    identity = secrets.token_hex(12)
                    self.write(ticket, json.dumps({"id": identity, "until": time.time() + 1200}))
                    prefix = "lease=" + identity + "\n"
                docs = [f"{path}\n{body}" for path, body in sources.items()]
                status = "current" if fresh else ("stale" if old else "new")
                return prefix + f"rev={current}  {status}\n" + old + "\n".join(docs)
            check(current, rev)
            if active or lease is not None:
                if not active or not lease or pending["id"] != lease:
                    raise Conflict("领取已失效或由其他会话持有，请重新读取")
            if not save.strip():
                raise ValueError("回顾不能为空")
            links = [f"- [{path}](../../{path})" for path in sources]
            self.write(target, "\n".join([f"# {period}", "", save.strip(), "",
                                         "## 工作记录", "", *links, "", marker]))
            self.path(ticket).unlink(missing_ok=True)
            return target
