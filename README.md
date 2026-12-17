<p align="center">
  <img src="assets/memo.svg" width="96" height="96" alt="MemoCabin">
</p>

<h1 align="center">MemoCabin</h1>
<p align="center"><strong>New session. Same memory.</strong><br>新的会话，同一份记忆。</p>
<p align="center"><a href="README.en.md">English</a></p>

给 AI Agent 一个有长期记忆的工作空间。**一个私人文件夹，一份 [AGENTS.md](AGENTS.md)，就能接续工作、保存进展和记住决定。**

> **你**　接着做小书架的搜索。上次为什么没搜作者？
>
> **Agent**　需求第 2 条要求只匹配书名，避免作者重名带来无关结果。上次测过，「星图」能搜到，「 星图 」却搜不到。下一步先补这个测试。

这是一次新会话。Agent 从项目记忆找回决定，从日志找回测试结果和下一步。即使任务已经完成，决定依然可以查阅。[查看完整示例](docs/example.md)

## 快速开始

1. 把 `AGENTS.md` 放进私人文件夹即可开始。需要完整模板时，解压 ZIP 并保留隐藏目录，或在 GitHub 用 **Use this template** 创建自己的 **Private** 仓库，再克隆到本机。
2. 用平时的 Agent 打开文件夹。如果它没有自动加载项目指令，请它先读 `AGENTS.md`。
3. 直接说「小书架只按书名搜，先记下这个决定，下次帮我补测试」。日常记录直接读写 Markdown，无需安装插件、启动服务或运行初始化命令。

`WORK.md` 只列当前待办，点开就能跳到当天的任务小节。每天一份 `daily-notes/YYYY/MM/YYYY-MM-DD.md`，同一天的进展合并在原处。长期约定写进 `context/global.md`。

## 三个按需使用的技能

完整模板附带以下技能。平时保存和接续任务只需遵循 `AGENTS.md`。

| 你可以直接说 | Agent 按需读取 |
| --- | --- |
| 「整理本周完成的事，附上依据。」 | [定期回顾](.agents/skills/memocabin-review/SKILL.md) |
| 「我要换电脑，先看看哪些文件需要同步。」 | [私有同步](.agents/skills/workspace-sync/SKILL.md) |
| 「看看模板有没有更新，先给我看差异。」 | [模板升级](.agents/skills/workspace-upgrade/SKILL.md) |

## 换设备与更新模板

**换设备**时，传递的是你的私人工作区。可以直接复制文件、用网盘，或在两台电脑上同步同一个私有 Git 仓库。若使用 GitHub，一个私有仓库就能同步记录和技能。设备私有配置和锁只留在本机。[同步说明](docs/guide.md#sync)

**更新模板**时，你决定是否采用公开仓库的新版本。升级工具从可信来源获取稳定标签，只比较发行清单里的文件。它把旧版、你的副本和新版做三方合并。先看差异，有冲突就停下。确认后运行候选版本测试，通过后才写入。可以单独提交，默认不推送。[升级与冲突处理](docs/upgrade.md)

| 文件 | 升级时如何处理 |
| --- | --- |
| [模板升级技能的清单](.agents/skills/workspace-upgrade/manifest.json) | 记录模板版本和文件校验值，升级成功后更新 |
| `AGENTS.md`、`LICENSE`、内置技能、脚本、文档和测试 | 按发行清单检查与合并 |
| `WORK.md`、`daily-notes/`、`context/`、自定义技能 | 随私人工作区同步，模板升级时保留 |
| `environment.local.md`、`.local/` | 留在本机，文件同步时手动排除 |

内置技能和自定义技能都放在 `.agents/skills/<技能名>/`。打包和升级只处理发行清单中的内置技能。

## 设计理念

这句标语的灵感来自《人生切割术》。剧中人回到公司，仍记得上次离开时做到了哪一步。在 MemoCabin 里，**记忆属于工作区**。即使换了 Agent，打开同一个文件夹也能接着做。

| 原则 | 对日常使用的影响 |
| --- | --- |
| **Agent Native** | 说出目标，Agent 按需读写文件，管理进度与决定。 |
| **Local First** | 断网仍可读写本地记录。 |
| **Plain Markdown** | 看板、记忆和日志能用普通编辑器打开。 |
| **No Extra Services** | 基本使用只需现有的 Agent，无需额外软件、数据库或后台服务。 |
| **Sync Your Way** | 自选同步方式。用 Git 时能查看历史、比较差异和回退。 |
| **Agent Agnostic** | 换一个能读写文件、遵循项目指令的 Agent 也能继续。 |
| **Privacy by Design** | 公开空白模板，个人内容保存在自己的私有副本。 |
| **Progressive Learning** | 从日志提炼有来源的回顾，将确认过的决定沉淀为长期记忆。 |
| **Upgradeable by Design** | 日常同步和模板升级分开，升级前可查看受影响的文件。 |

## 可选工具

[命令行](docs/guide.md)为同一台设备上的会话提供文件锁、版本检查和看板重建。使用 macOS 或 Linux 上的 Python 3.9+ 标准库即可。受管升级还需要 Git、可信的模板仓库及对应版本标签，应用更新需要独立的本地 Git 仓库。

```sh
python3 scripts/desk.py demo
```

演示在临时目录中运行。个人记录是本地明文，请勿写入凭据、完整对话或未经允许的资料。分享时从独立的空白模板[验证和打包](docs/upgrade.md#publish)，保留自己的私有仓库和历史。

## 许可证

MemoCabin 模板采用 [MIT License](LICENSE)。
