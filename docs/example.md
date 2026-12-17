# 两次会话，接着做同一件事

「小书架」是一个虚构的家庭图书目录。打开一个新会话，你只想说“接着做搜索”。下面用一条决定和一次失败的测试，演示助手需要找回什么。

直接把下面的两段对话交给 Agent 即可。代码块演示同一流程的可选命令行操作。想快速体验，运行 `python3 scripts/desk.py demo` 即可。以下分步命令会实际写入当前工作区，建议在一份新的私有副本中练习。所有测试结果均为示例。

## 第一次会话

**你**　搜索先按书名做。作者可能跟别人重名，需求第 2 条说只返回书名匹配的书。记住这个决定。

```sh
python3 scripts/desk.py init
python3 scripts/desk.py remember shelf/matching '只按书名搜索，避免作者重名造成误匹配。' --source '搜索需求第 2 条'
```

**你**　「星图」搜得出来，「 星图 」却没有结果。今天先到这里，下次先写测试。

```sh
python3 scripts/desk.py log shelf/search '书名精确匹配通过，首尾有空格时失败。' --source '手动对比「星图」与「 星图 」' --next '把带空格的输入写成失败测试。' --owner studio
```

**助手**　搜索规则已记在 `context/global.md`。看板上保留了待补的测试，点开就能看到失败样例。

假设今天是 2026 年 4 月 8 日。直接用 Agent 时，`daily-notes/2026/04/2026-04-08.md` 可以这样写。

```md
# 2026-04-08 工作记录

<a id="shelf.search"></a>
## 书名搜索

手动试过，「星图」能搜到，「 星图 」没有结果。下一步先补带空格的测试。
```

当天再有进展就更新这一节，做另一件事就另开一节。看板用一行写清下一步和设备，链接到 `daily-notes/2026/04/2026-04-08.md#shelf.search`。

如果第二天才完成，在 `2026-04-09.md` 里只写新增结果。链接上次记录时用相对路径 `2026-04-08.md#shelf.search`。

## 第二次会话

**你**　接着做搜索。上次怎么定的？先说说，别改代码。

```sh
python3 scripts/desk.py resume shelf/search
```

**助手**　需求第 2 条限定按书名搜索。上次的手动对比发现，输入首尾的空格会让结果消失。下一步可以先写一个测试，要求两种输入返回同一本书。这次只看了记录。

命令行会在任务和决定的小节链接后分别显示 `rev=`。两者分别更新，完成一个任务不会删掉项目决定。

## 完成与回顾

假设你随后授权了修改，且测试已经实际通过。下例的 `TASK_REV` 需要换成刚读到的任务版本。

```sh
python3 scripts/desk.py log shelf/search '普通输入与带空格的输入均通过。' --state done --source '示例测试，两例通过' --rev TASK_REV
python3 scripts/desk.py resume
python3 scripts/desk.py recall shelf
```

这时看板已经空了，再查 `shelf` 仍然能看到搜索规则。即使忘了任务名称，也能按“失败”这个词找回早先的对比结果。

```sh
python3 scripts/desk.py find 失败 --project shelf
python3 scripts/desk.py review "$(date +%Y-%m-%d)"
```

如果用户后来决定增加作者检索，按新来源更新 `shelf/matching`。如果只是临时试验，把结果写进相应任务，下一个会话仍沿用原来的正式需求。

[返回首页](../README.md) · [查阅命令](guide.md)
