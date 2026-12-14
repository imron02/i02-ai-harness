# Agent Skills Installer

Install selected skills from [the catalog](scripts/skills-catalog.json) for Codex, Oh My Pi (OMP), and OpenCode. The three agents discover skills from the same `.agents/skills` directories.

## Install

Run from this checkout with Python 3 and Git. The installer fetches the catalog’s pinned commits from GitHub.

| Scope | Command | Destination |
| --- | --- | --- |
| Global for your user | `python3 scripts/install_skills.py --global` | `~/.agents/skills` |
| An existing project | `python3 scripts/install_skills.py --project /path/to/project` | `/path/to/project/.agents/skills` |

The installer prompts before installing. Global installs offer all general skills or a custom selection. Project installs detect a supported framework from its manifest and ask you to confirm it. Answer yes to use the detected profile, then choose whether to also install Harness. Answer no to the framework confirmation to choose a different profile, including standalone Harness. If none is detected, choose a profile. Existing unselected skills remain untouched. Existing selected skills prompt for replacement; default answer keeps the existing skill. Confirming replacement overwrites it, including local edits. Use `--project .` to install in the current directory. Add `--dry-run` to list selected destinations without writing files or contacting GitHub.

Project installs also create `.harness/config.json` with the [default Codex worker models](skills/harness/SKILL.md#reconcile-worker-tabs-and-panes), keyed by Herdr pane label. Set a pane's value to `"auto"` to use its manually configured Herdr model. Rerunning the installer preserves an existing config.

Laravel Boost templates are installed as shared Markdown. They use generic paths and commands, with versioned examples for Flux Free, Inertia 2, Livewire 4, Pest 4, and Tailwind CSS 4. Check the active project's versions and conventions when applying them.

Rerun the same command after pulling catalog changes. Progress is saved per skill, so rerunning resumes from packages already installed.

Verify the installer with `python3 tests/install.py`. The test uses temporary Git mirrors and isolated install paths.
