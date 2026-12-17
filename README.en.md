<p align="center">
  <img src="assets/memo.svg" width="96" height="96" alt="MemoCabin">
</p>

<h1 align="center">MemoCabin</h1>
<p align="center"><strong>New session. Same memory.</strong></p>
<p align="center"><a href="README.md">中文</a></p>

Give your AI agent a workspace it can return to across sessions. **With just a private folder and [AGENTS.md](AGENTS.md), your agent can resume tasks, save progress and remember decisions.**

> **You**　Let's pick up the bookshelf search. Why did we leave out authors?
>
> **Agent**　Section 2 says to match titles only so an author's name can't bring in unrelated books. “Atlas” passed, but “ Atlas ” failed. The next step is a regression test for extra spaces.

In this new session the agent finds the decision in project memory and the test result in the journal. The decision stays accessible after the task leaves the board. [Walk through both sessions](docs/example.md)

## Quick start

1. Put `AGENTS.md` in a private folder. For the full template, extract the ZIP with hidden directories intact or choose **Use this template** on GitHub and clone your own **Private** repository.
2. Open the folder with your usual agent. If it doesn't load project instructions automatically, ask it to read `AGENTS.md`.
3. Tell it what you want to remember and where to pick up next time. Everyday work uses Markdown directly. No setup command, plugin or background service is required.

`WORK.md` lists open tasks and links to their sections in `daily-notes/YYYY/MM/YYYY-MM-DD.md`. Each day has one note. Updates to the same task stay in its section. Lasting decisions live in `context/global.md`.

The agent instructions, skill files and CLI messages are in Chinese. You can work and keep records in your own language.

## Three optional skills

The full template includes these skills. Everyday tasks and memory use the instructions in `AGENTS.md` alone.

| What you can ask | What your agent uses |
| --- | --- |
| “Summarize this week's results with sources.” | [Review work](.agents/skills/memocabin-review/SKILL.md) |
| “Check what needs to move to my other computer.” | [Sync private files](.agents/skills/workspace-sync/SKILL.md) |
| “Show me what changed in the template before updating.” | [Upgrade the template](.agents/skills/workspace-upgrade/SKILL.md) |

## Sync and upgrade

**Sync your private workspace** by copying files, using cloud storage or sharing one private Git repository across devices. Keep machine-specific paths and locks local. [Sync guide](docs/guide.md#sync)

**Update the template** when you choose. The updater fetches stable tags from a trusted repository and compares the previous release, your copy and the new release. Review the diff first. Conflicts stop the update. After you approve the plan, the updater tests the merged files before writing them. An optional local commit records just the upgrade. Nothing is pushed automatically. [Upgrade guide](docs/upgrade.md)

| Files | Treatment during upgrades |
| --- | --- |
| [Upgrade skill manifest](.agents/skills/workspace-upgrade/manifest.json) | Holds the template version and checksums. Updated last during an upgrade. |
| `AGENTS.md`, `LICENSE`, built-in skills, tools, docs and tests | Compare and merge files in the release manifest. |
| `WORK.md`, `daily-notes/`, `context/` and custom skills | Sync with your private workspace. Template upgrades leave these intact. |
| `environment.local.md` and `.local/` | Keep on this device. Exclude them when copying files. |

Built-in and custom skills both live in `.agents/skills/<name>/`. Packaging and upgrades only include built-in skills listed in the release manifest.

## Design principles

The tagline takes inspiration from *Severance*. When the characters return to work, they remember their last shift. In MemoCabin, **memory belongs to the workspace**. Open the same folder and you can pick up where you left off, even with a different agent.

| Principle | What it means in practice |
| --- | --- |
| **Agent Native** | Describe a goal. Your agent reads and writes the relevant files. |
| **Local First** | Read and update your records offline. |
| **Plain Markdown** | Open tasks, decisions and reviews in a text editor. |
| **No Extra Services** | Everyday work needs only your existing agent and files. |
| **Sync Your Way** | Choose how to sync. Git adds reviewable history and rollback. |
| **Agent Agnostic** | Switch to another agent that can follow the instructions and work with files. |
| **Privacy by Design** | Share a blank template and keep your records in a private copy. |
| **Progressive Learning** | Link reviews to evidence and keep confirmed decisions as lasting memory. |
| **Upgradeable by Design** | Preview changes to managed files separately from everyday sync. |

## Optional tools

The [CLI](docs/guide.md) adds local file locks, revision checks and board rebuilding. It uses the Python 3.9+ standard library on macOS or Linux. Managed upgrades also require Git and a trusted source with matching release tags. Applying an update requires a separate local Git repository.

```sh
python3 scripts/desk.py demo
```

The demo runs in a temporary folder. Your records are plain text. Keep credentials and sensitive conversations out of them. [Verify and package](docs/upgrade.md#publish) from a clean template checkout and keep your personal repository private.

## License

The MemoCabin template is licensed under the [MIT License](LICENSE).
