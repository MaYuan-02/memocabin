# 命令与协作

日常由 Agent 按 [AGENTS.md](../AGENTS.md) 直接维护 Markdown。下面的命令适用于希望启用版本检查、文件锁和自动重建看板的用户。使用 macOS 或 Linux 上的 Python 3.9+ 标准库，无需第三方包。

在项目根目录运行 `python3 scripts/desk.py --help`。每个子命令也支持 `--help`。命令使用本机日历日期和时区。需要跨设备交接时，先核对两端日期。

## 启用与查阅

| 命令 | 作用 |
| --- | --- |
| `python3 scripts/desk.py demo` | 在独立临时目录展示一次任务续接 |
| `python3 scripts/desk.py init` | 创建个人工作台，已有文件保持原样 |
| `python3 scripts/desk.py resume` | 看当前看板和全局约定 |
| `python3 scripts/desk.py resume shelf/search` | 看该任务的最新一次进展、全局约定和该项目记忆 |
| `python3 scripts/desk.py recall shelf` | 单独查看全局与项目记忆 |
| `python3 scripts/desk.py find 空格 --project shelf` | 搜索项目日志、项目和全局记忆，列出文件、行号与首个命中行 |
| `python3 scripts/desk.py rebuild` | 从日志重建看板，适合中断恢复和私有同步之后 |

`find` 省略 `--project` 时会在全部项目中查找。使用普通字符串匹配，忽略大小写。先查当前记忆，再从近到远查日志，每个小节显示首个匹配行，默认最多返回 12 条，`--limit` 可调到 100。历史命中后再用 `resume` 核对最新状态。

直接用 Agent 时，标题和正文可以自由写。只有命令行使用两段标识，例如 `shelf/search`。每段用小写字母或数字开头，可含 `-` 和 `_`，最多 48 位。文字内容可用中文。给项目取稳定的简称，即使移动目录也能沿用。`global` 留给跨项目的记忆。

初始化后可在 `context/global.md` 记录跨项目的工作背景。`context/projects.md` 写项目简称、用途、入口文档和验收方式。`environment.local.md` 写设备别名与本地目录，设备名称由你选择。程序不会扫描设备或自动推断授权。命令行用 `<a id="shelf.search"></a>` 和紧随其后的二级标题识别 `shelf/search` 小节。`find` 不限项目时也会查找自由书写的段落。普通手写小节可继续由 Agent 维护。

从手写看板切换时，先备份并逐项核对手写链接。命令行只更新自己生成的条目。按日记录中的任务锚点核实归属，把仍有效的内容保留在日志中。用 `log` 接管任务后，确认新状态和证据完整，再手动移除已被替代的旧待办。不要按标题批量删除。同名任务、个人备注和无法确认的链接保留原样。

## 任务与记忆

[分步示例](example.md)展示了创建、续接和完成。更新时传入原始读取结果里对应的版本，把下面的 `REV` 换成该值。

```sh
python3 scripts/desk.py resume shelf/search
python3 scripts/desk.py log shelf/search '缺少重名书目的样本。' --state blocked --next '拿到样本后确认排序。' --source '测试数据清单' --rev REV
```

- `active` 是默认状态，`blocked` 表示受阻。这两种状态需要 `--next`，会显示在看板上。
- `paused`、`done` 和 `cancelled` 退出看板。用原标识仍能恢复历史。重启时明确写新状态和下一步。
- `--owner` 是可选的设备别名，省略时沿用原值。`--source` 用来标注用户反馈、文件位置、验证结果等。每次说明尚待确认的部分。
- 每天一份 `daily-notes/YYYY/MM/YYYY-MM-DD.md`。同日更新任务原小节，替换状态与下一步，保留先前进展和依据。跨日自动链接上次的小节。
- `WORK.md` 链接到任务锚点。命令行刷新它生成的条目，保留已有顺序和手写内容。更新这些条目请用 `log`，手改其中的状态会在刷新时被日记录覆盖。

```sh
python3 scripts/desk.py recall shelf
python3 scripts/desk.py remember shelf/matching '书名和作者分开检索，各有一个入口。' --source '新版搜索需求第 3 条' --rev REV
```

长期约定合并到 `context/global.md`。命令行按主题更新原小节，保留其他主题和手写说明。需要历史时，先将转折及理由存入任务日志。个人偏好可放在 `global/主题`，例如 `global/language`。只在确实适用于所有项目时使用。

没有项目锚点的手写说明会出现在所有项目的查询中。项目筛选只帮助查找，不提供访问控制。若旧版把以 `## ` 开头的记忆拆成了独立标题，先备份并核实归属。把该行改成原记忆小节下的普通列表项，保留依据和更新日期，再用 `recall` 分别核对原项目和其他项目。

## 回顾

```sh
python3 scripts/desk.py review "$(date +%Y-%m-%d)"
python3 scripts/desk.py review "$(date +%G-W%V)"
python3 scripts/desk.py review "$(date +%Y-%m)"
```

命令返回该周期的日记录和已有回顾。周回顾保存在 `context/weekly/YYYY-MM-DD.md`，文件名取周一日期。月回顾保存在 `context/monthly/YYYY-MM.md`。只有明确用 `--save` 保存单日回顾时，才会写入 `context/reviews/YYYY-MM-DD.md`。`new` 表示没有回顾，`current` 表示来源版本与上次一致，`stale` 表示来源已经变化。确认范围后由你或助手撰写摘要，用首次读取时的版本保存。`--save -` 接受标准输入。

```sh
python3 scripts/desk.py review "$(date +%Y-%m)" --rev REV --save '本月完成了书名匹配，作者检索仍在讨论。'
```

多人同时整理同一周期时，第一次读取可以加 `--claim`。得到 `lease` 的会话在 20 分钟内保存时需传 `--lease`。看到 `busy` 就让现有会话继续。`done` 表示已有与当前来源一致的摘要。普通查阅不受影响。资格仅在本机有效，过期后可以重新领取。

## 并发写入

同一工作目录中的记录命令共用一把本机文件锁。启用命令行后，所有写入同一批记录的会话都应使用它。直接编辑 Markdown 时请先协调写入，写完重读，防止相互覆盖。同一份日记录可以有多个任务。保存前在锁内读取最新文件，只改目标小节。每条任务、每条记忆分别检查版本，回顾同时检查原始记录和已有摘要。读完后记录发生了变化，保存会以退出码 2 提示冲突。重新查阅，保留对方新增的事实，再合并自己的变化。不要盲目替换版本号。

单个文件先写临时文件，再原子替换。任务日志先于看板保存。若进程意外中断，先查日志，再运行 `python3 scripts/desk.py rebuild`。跨文件不提供事务保证。编辑器、其他机器和业务代码不受此锁保护。请勿删除正在使用的 `.local/lock`。

<a id="sync"></a>
## 私有同步与公开模板

可以只在本机工作，也可以复制文件、用网盘，或在多台设备上使用同一个私有 Git 仓库。文件同步时保留 `.agents/` 中的技能和发行清单，排除 `.git/`、`.local/`、`environment.local.md` 与任何凭据。无法配置排除项时，将设备私有信息保存在同步目录之外。同步前等写入结束，先核对并合并两端独立变更。以下步骤适用于选择 Git 的用户。

GitHub 的 **Use this template** 会为你创建一份具有独立历史的副本，创建时选择 **Private**。克隆这一份作为工作目录。也可只在本地解压使用，之后再接入自己的私有远端。内置技能见[私有同步](../.agents/skills/workspace-sync/SKILL.md)。

### 第一次在设备上使用

使用可选命令行时，在每台设备的仓库根目录运行 `python3 scripts/desk.py init`。它保留已有记录，补齐本机配置、锁目录和技能目录。确认 `origin` 指向自己的私有仓库。模板更新单独指定[来源](upgrade.md)，无需把公开仓库作为推送目标。

### 在电脑 A 收工

先保存进展，等其他会话结束写入。检查 `git status --short --branch` 和 `git diff`。下面假设本次只修改了看板、日记录和记忆，并已确认这些内容可以提交到私有仓库。

示例中已确认远端 `origin` 和目标分支 `main`。在本机用 `git remote get-url --push --all origin` 核对全部推送地址，不要分享原始输出。只有核实每个目的地都是获准使用的私有仓库后才继续。若有多个地址，需明确确认要同时推送到全部地址。即使显式指定远端，Git 也会向它的所有推送地址发送提交。

```sh
git add -- WORK.md daily-notes context
git diff --cached
git commit -m "Save progress on book search"
git push --no-follow-tags origin HEAD:refs/heads/main
```

如果还改过其他文件，逐项核对再加入。出现陌生的暂存内容时，先查清来源。不要提交设备路径、凭据、对话全文或原始日志。只把有权存放在该远端的内容推送过去。

### 在电脑 B 继续

先核对当前分支和未提交修改。工作区干净、私有上游已配置时，运行以下命令。

```sh
git pull --ff-only
```

直接读 `WORK.md` 和关联日志即可接续。选择命令行时，首次在该设备上运行 `python3 scripts/desk.py init`，之后用 `python3 scripts/desk.py resume`。明确哪台设备执行任务。核对本机项目与目录，更新任务时可用 `--owner` 记录交接。目录、进程和未提交的业务代码不会随工作台移动。

两端都有独立提交时，快进会停止。比较双方的任务、记忆和手写资料，合并日志后核对看板，选择命令行时可用 `python3 scripts/desk.py rebuild` 重建。同一天的同一任务合入原小节，保留双方的证据和有效链接。重新读取任务和记忆，拿到新版本再写入。Git 操作不受本机记录锁保护。

### 已有个人记录

先备份原目录。若旧工作区缺少[升级技能的发行清单](../.agents/skills/workspace-upgrade/manifest.json)，请在新的私人目录解压完整模板。对照新入口合并自己的规则，保留原始日志、来源与自定义技能。如果原来每个任务单独存文件，按日期和任务合并到日记录，检查原链接。将仍有效的长期决定整理到 `context/global.md`。升级器不会自动迁移私人记录。将仍在进行的任务按 [记录约定](../AGENTS.md) 整理后，再考虑重建看板。缺少发行基准时，升级器无法直接三方合并。

<a id="extend"></a>
## 扩展技能

自定义技能和内置技能并列存放。比如“检查目录”可以写在 `.agents/skills/check-folder/SKILL.md`。请避开内置的 `memocabin-review`、`workspace-sync` 和 `workspace-upgrade` 三个名称。写清触发意图、允许动作和验收证据。项目独有的说明可以留在所属项目，在 `context/projects.md` 登记入口即可。

例如把“找出失效链接”和“直接修复”分开。前者输出文件、链接和失败原因，后者才在用户指定范围内修改和复查。用一条命中请求和一条不应触发的请求测试技能。自定义技能可随私有仓库同步，升级和公开打包均不会收录。
