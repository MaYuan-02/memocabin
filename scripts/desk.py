"""MemoCabin command line."""

import argparse
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.memocabin import STATES, Conflict, Desk


def demo():
    """Use an isolated directory even if a real desk already exists."""
    with tempfile.TemporaryDirectory() as tmp:
        sample = Desk(Path(tmp) / "desk")
        sample.init()
        sample.remember("shelf/matching", "搜索只匹配书名，暂不搜索作者。",
                        source="示例需求第 2 条，书名与作者重名时只返回书名命中项")
        sample.log("shelf/search", "书名精确匹配已通过，首尾空格还会影响结果。",
                   next_step="用带空格的书名补一个回归测试。", owner="studio",
                   source="示例测试中「星图」命中，「 星图 」未命中")
        return "虚构示例 · 临时工作台\n\n" + sample.resume("shelf/search")


def parser():
    cli = argparse.ArgumentParser(description="MemoCabin · 记忆小木屋")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="体验一次续接，不读写个人工作台")
    commands.add_parser("init", help="初始化私有工作区，保留已有记录")
    commands.add_parser("rebuild", help="从工作记录重新生成 WORK.md")
    resume = commands.add_parser("resume", help="看当前任务，或恢复某一项及相关记忆")
    resume.add_argument("key", nargs="?", metavar="PROJECT/TASK")
    recall = commands.add_parser("recall", help="查看全局和指定项目的记忆")
    recall.add_argument("project", nargs="?")
    find = commands.add_parser("find", help="按关键词找回记忆和任务，包括已退出看板的工作")
    find.add_argument("query", help="关键词或片段")
    find.add_argument("--project", help="只看指定项目及全局约定")
    find.add_argument("--limit", type=int, default=12, help="最多返回多少条匹配，默认 12")
    remember = commands.add_parser("remember", help="保存一条偏好、决定或更正")
    remember.add_argument("key", metavar="SCOPE/TOPIC")
    remember.add_argument("fact", help="记忆内容，使用单行文字")
    remember.add_argument("--source", required=True, help="确认来源或可复查依据")
    remember.add_argument("--rev", default="new", help="更正时提供该记忆的版本")
    log = commands.add_parser("log", help="保存工作进展并刷新看板")
    log.add_argument("key", metavar="PROJECT/TASK")
    log.add_argument("progress", help="当前进展，使用单行文字")
    log.add_argument("--state", choices=STATES, default="active")
    log.add_argument("--next", dest="next_step", help="下一步，进行中和受阻时必填")
    log.add_argument("--source", default="尚未核验", help="出处、证据或验证范围")
    log.add_argument("--owner", help="自选设备别名，省略时沿用上次记录")
    log.add_argument("--rev", default="new", help="更新时提供该任务的版本")
    review = commands.add_parser("review", help="看日、周或月记录，保存带来源的回顾")
    review.add_argument("period", help="YYYY-MM-DD、YYYY-Www 或 YYYY-MM")
    review.add_argument("--claim", action="store_true", help="可选，领取 20 分钟的整理资格")
    review.add_argument("--save", help="回顾正文，用 - 从标准输入读取")
    review.add_argument("--rev", help="首次读取该周期时返回的版本")
    review.add_argument("--lease", help="领取时获得的临时标识")
    return cli


def main():
    args = vars(parser().parse_args())
    command = args.pop("command")
    if command == "demo":
        print(demo())
        return 0
    if command == "review" and args.get("save") == "-":
        args["save"] = sys.stdin.read()
    desk = Desk(ROOT)
    try:
        print(getattr(desk, command)(**args))
        return 0
    except Conflict as error:
        print(error, file=sys.stderr)
        return 2
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
