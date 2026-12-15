# Agent Skills & Harness

This project provides a curated [skills catalog](scripts/skills-catalog.json) and the Harness skill for coordinating Herdr-based development workflows. Install selected skills for Codex, Oh My Pi (OMP), and OpenCode; all three agents discover skills from the same `.agents/skills` directories.

The catalog includes general-purpose skills, profiles for Laravel, Next.js, Expo, and Astro, and the local Harness skill. Harness guides a Lead agent through planning, implementation, review, and QA using Herdr worker panes. See [`skills/harness/SKILL.md`](skills/harness/SKILL.md) for its workflow and supported agent commands.

## Install

Create a project-local virtual environment and install the dependencies into it:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

With the virtual environment active, run the commands below with `python`. The installer fetches the catalog’s pinned commits from GitHub.

| Scope | Command | Destination |
| --- | --- | --- |
| Global for your user | `python scripts/install_skills.py --global` | `~/.agents/skills` |
| An existing project | `python scripts/install_skills.py --project /path/to/project` | `/path/to/project/.agents/skills` |

The installer prompts before installing. In a terminal, global installs open a searchable list of general skills: type to filter, use ↑/↓ to move, Space to select, Ctrl+A to select or clear all, and Enter to confirm. Select nothing or press Ctrl+C to cancel. Project installs detect a supported framework from its manifest and ask you to confirm it. Choose whether to also install Harness, or select a different profile, including standalone Harness.

When selected skills already exist, choose to keep them (the default), review each one, or replace all of them. Replacement overwrites existing skills, including local edits; unselected skills remain untouched. Piped input retains the numbered prompts and individual replacement confirmations. Use `--project .` to install in the current directory. Add `--dry-run` to list selected destinations without writing files or contacting GitHub.

Project installs also create `.harness/config.json` with the [default Codex worker models](skills/harness/SKILL.md#reconcile-worker-tabs-and-panes), keyed by Herdr pane label. Set a pane's value to `"auto"` to use its manually configured Herdr model. Rerunning the installer preserves an existing config.

Laravel Boost templates are installed as shared Markdown. They use generic paths and commands, with versioned examples for Flux Free, Inertia 2, Livewire 4, Pest 4, and Tailwind CSS 4. Check the active project's versions and conventions when applying them.

Rerun the same command after pulling catalog changes. Progress is saved per skill, so rerunning resumes from packages already installed.

Verify the installer with `python -m unittest discover -s tests` and `python tests/install.py`. The integration test uses temporary Git mirrors and isolated install paths.
