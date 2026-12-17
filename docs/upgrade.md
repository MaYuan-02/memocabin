# 升级模板，保留自己的工作

从模板取得初始文件后，个人记录和公开版本各自演进。[跨设备同步](guide.md#sync)走你自己的文件传递方式。需要新功能时，再请 Agent 检查模板版本。

[升级技能的发行清单](../.agents/skills/workspace-upgrade/manifest.json)用 `version` 记录模板版本，用 `files` 记录受管文件的相对路径和 SHA-256 校验值。升级和打包共用这份清单。只查当前版本时，直接查看 `version` 即可。

自动检查和合并使用 Git 与 Python 3.9+ 标准库（macOS 或 Linux）。解压后可通过 `--source` 预览。应用时需要独立、干净的本地 Git 仓库，无需上传私人记录。旧副本缺少技能清单时，请先[核对已有文件](guide.md)。

## 一次升级

可以直接请助手按[升级技能](../.agents/skills/workspace-upgrade/SKILL.md)操作。手工操作时，在工作区根目录运行[升级脚本](../.agents/skills/workspace-upgrade/scripts/upgrade.py)。将 `TEMPLATE_URL` 替换为公开模板的 HTTPS 克隆地址（不含用户名、密码或令牌），或用本机发行仓库的目录。来源写进本机 Git 配置，不改变私有仓库的 `origin`。单次查询也可给脚本加 `--source`。

```sh
git config --local memocabin.source TEMPLATE_URL
python3 .agents/skills/workspace-upgrade/scripts/upgrade.py --diff
```

预览在临时 Git 仓库中只读获取稳定标签。它按数字比较 `v主版本.次版本.补丁版本`，忽略预发布标签。也可以用 `--to v1.2.0` 指定目标。版本号在这里仅作示例。脚本会核对旧版本的清单、两个标签的文件和本地改动。预览不会执行新版测试或改写私有工作目录。

假设你在旧版规则末尾加了一条“优先用中文回答”，新版改了开头的任务流程。Git 能合并这两个独立改动。预览可能会显示以下内容。

```text
v1.0.0 -> v1.2.0
update     .agents/skills/workspace-upgrade/manifest.json
update     .agents/skills/workspace-upgrade/scripts/upgrade.py
merge      AGENTS.md
add        docs/search.md
plan=…
```

核对差异，特别留意脚本、测试、助手指令和忽略规则。确认信任发布者与目标版本，先保存现有改动，确保 Git 工作区干净。保留预览时的选项，用实际目标标签和计划号替换示例值。

```sh
python3 .agents/skills/workspace-upgrade/scripts/upgrade.py --to v1.2.0 --apply PLAN --commit
```

- 脚本重新计算计划，若与预览不符就停止。它在临时目录组装合并后的模板和空白记录，运行候选版本的测试，再复核本地版本。临时目录用于隔离测试数据，不提供代码沙箱。只应用可信来源的代码。
- 测试通过后先写入受管文件，最后替换包含新版本号的清单。省略 `--commit` 可以留下未提交的差异供检查。加上它只提交这次升级涉及的路径。两种方式都不会推送。
- 完成后检查 `git status --short` 和差异。若已提交，用 `git show --stat -1` 核对，再按日常流程同步私有仓库。其他设备只需拉取这次提交。

## 冲突如何处理

升级只比较受管文件。基准为当前标签中的原始文件，另两份分别是你的实际内容与新版文件。未修改的文件跟随新版，双方在不同位置的修改尝试三方合并。双方改了同一段、同名新增或一方修改另一方删除时，整次更新停止，退出码为 2。不会把冲突标记写进工作文件。

用 `--diff` 查看冲突。对每个冲突文件选择一种处理办法。同一选项可以多次使用。

| 选项 | 结果 |
| --- | --- |
| `--local AGENTS.md` | 保留当前内容，包括本地已删除的状态 |
| `--template AGENTS.md` | 接受官方内容，包括官方删除 |
| `--resolved AGENTS.md` | 使用手工合并完成的 `.local/resolved/AGENTS.md` |

手工合并时在 `.local/resolved/` 下保留完整相对路径，写入最终的 UTF-8 文件。先确认用户规则和新版功能均保留，检查是否仍有冲突标记。重新预览，并将同样的冲突选项带入应用命令。

```sh
python3 .agents/skills/workspace-upgrade/scripts/upgrade.py --diff --resolved AGENTS.md
python3 .agents/skills/workspace-upgrade/scripts/upgrade.py --resolved AGENTS.md --apply PLAN --commit
```

如果用户改过的文件已退出官方清单，选择保留后它将由用户自己维护。新增的同名文件仍会再次进入冲突判断。

## 失败与恢复

来源缺失、基准标签不存在、校验不符、版本倒退或测试失败都会中止升级。核对可信来源、当前版本以及清单，避免手工改版本号跳过检查。普通写入异常会尝试恢复已经替换的文件。断电、强制终止或提交失败后，请先核对 `git status`、`git diff` 与 `git diff --cached`，确认实际状态再处理。已经独立提交的升级可以通过 `git revert` 撤销。个人记录无需随模板版本回退。

<a id="publish"></a>
## 维护者如何发布

1. 使用独立的公开模板仓库。保持 `WORK.md`、`context/global.md` 和 `context/projects.md` 为空白初始内容。切勿公开使用过的私有仓库或其历史。
2. 编辑 `.agents/skills/workspace-upgrade/manifest.json`。将 `version` 设为稳定版本，例如 `v1.0.0`。新增文件时在 `files` 中以仓库相对路径为键、空字符串为初值。移除文件时删除对应键。清单不收录自身。[scripts/release.py](../scripts/release.py) 限定了可管理的路径，只允许三个内置技能的指定文件。增加内置技能时需同时更新路径规则与清单。
3. 在独立的空白模板目录运行 `python3 scripts/pack.py --refresh`，预览摘要有变化的文件。遇到个人记录或本机配置时，另取干净副本，不要删除私人文件来通过检查。核对所有受管文件的差异，尤其是 `AGENTS.md`、`assets/memo.svg` 和隐藏目录 `.agents/`。即使只改过个人规则，也不能将私人副本用于公开发布。
4. 确认可以公开后，在下方用预览给出的确认号替换 `PLAN`。确认号绑定当前清单及受管文件内容。内容变化后重新预览。清单已经是最新时跳过第一条命令。

```sh
python3 scripts/pack.py --refresh PLAN
python3 -m unittest discover -s tests -v
python3 scripts/pack.py --list
python3 scripts/pack.py
```

5. 核对实际提交与 `dist/memocabin.zip` 的文件清单和内容，确认两者根目录的 [LICENSE](../LICENSE) 一致，版权署名适合公开。打包器使用校验过的官方文件并生成三份空白初始记录，不会导出个人数据目录。校验值能识别文件变化，不能代替对发布者和实际内容的审核。
6. 用清单的 `version` 为审核过的发行提交打 Git 标签，并让默认分支保持在已发布的稳定版本。首次公开时在仓库设置中启用 **Template repository**。确保每个已发版本的标签在同一来源可读，后续版本使用新标签。不要移动或删除旧标签。

没有公开来源和对应的标签时，仍可使用离线工作台。若需在发布前验证升级，可在本机 Git 仓库中制作两个发行标签，用 `--source` 传入该仓库路径，无需账号或联网。
