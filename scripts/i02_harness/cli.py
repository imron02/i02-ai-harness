import argparse
import sys
import os
from pathlib import Path

from .project import AGENTS, ROOT, find_project, load_project_config, read_json, resolve_profiles, write_json
from .validate import validate
from .models import config_path as global_config_path, load_global
from .skills import install
from .tasks import ID, execute, status as task_status
from .runs import start as start_run, show as show_run, control as control_run


USAGE = """Usage: harness <command>

  setup --global [--agent AGENT] [--skill NAME ... | --all] [--dry-run]
  setup --project [PATH] [--agent AGENT] [--stack STACK ...] [--skill NAME ... | --all]
  init [PATH] [--agent AGENT] [--stack STACK ...] [--skill NAME ... | --all] [--dry-run]
  develop|fix|refactor "REQUIREMENT" [--agent AGENT] [--dry-run]
       [--retries COUNT] [--timeout SECONDS] [--max-cost USD] [--approve-before PHASE ...] [--allow-dirty]
  test
  status|usage|report|pause|cancel [ID]
  resume [ID] [--approve]

Agents: codex, opencode, omp
"""


class WorkflowParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def run_options(args, config):
    parser = WorkflowParser(prog="harness workflow")
    parser.add_argument("requirement")
    parser.add_argument("--agent", choices=AGENTS)
    parser.add_argument("--retries", type=int)
    parser.add_argument("--timeout", type=int)
    parser.add_argument("--max-cost", type=float)
    parser.add_argument("--approve-before", action="append")
    parser.add_argument("--allow-dirty", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    values = parser.parse_args(args)
    saved = config.get("workflow") or {}
    retries = values.retries if values.retries is not None else saved.get("retries", 3)
    timeout = values.timeout if values.timeout is not None else saved.get("timeout", 3600)
    cost = values.max_cost if values.max_cost is not None else saved.get("maxCost")
    approvals = values.approve_before or saved.get("approvals", [])
    if (type(retries) is not int or not 0 <= retries <= 100
            or type(timeout) is not int or not 1 <= timeout <= 604800
            or not isinstance(approvals, list)
            or (cost is not None and not 0 < cost < float("inf"))
            or not values.requirement.strip()):
        raise ValueError("Invalid workflow retry, timeout, cost, or approval configuration.")
    options = {"retries": retries, "timeout": timeout, "approvals": approvals,
               "dryRun": values.dry_run, "allowDirty": values.allow_dirty}
    if cost is not None:
        options["maxCost"] = cost
    return values.requirement.strip(), values.agent or config.get("agent", "codex"), options


def main(argv=None):
    try:
        return dispatch(list(sys.argv[1:] if argv is None else argv))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        raise ValueError("Setup cancelled.") from None


def choose_entries(label, entries, *, allow_skip=False):
    print(f"Available {label}: " + ", ".join(entries))
    choices = "all, comma-separated names, or skip" if allow_skip else "all or comma-separated names"
    answer = ask(f"Choose {label} ({choices}): ")
    if answer == "all":
        return list(entries)
    if allow_skip and answer == "skip":
        return []
    names = [name.strip() for name in answer.split(",")]
    if any(name not in entries for name in names):
        raise ValueError(f"Invalid {label} selection. Choose from the listed names.")
    return names


def setup_global(args, catalog):
    root = Path(os.environ.get("I02_AGENTS_DIR", Path.home() / ".agents"))
    selected = [args[i + 1] for i, flag in enumerate(args[:-1]) if flag == "--skill"]
    if "--all" in args:
        if selected:
            raise ValueError("Choose --all or --skill NAME.")
        selected = list(catalog["general"])
    if not selected and sys.stdin.isatty():
        selected = choose_entries("skills", catalog["general"])
    if not selected:
        print("Choose --all or at least one --skill NAME.", file=sys.stderr)
        return 1
    dry_run = "--dry-run" in args
    config = load_global()
    agent = next((args[i + 1] for i, flag in enumerate(args[:-1]) if flag == "--agent"), config.get("agent"))
    if agent is None and sys.stdin.isatty():
        agent = ask("Agent (codex, opencode, omp): ")
    if agent not in AGENTS:
        raise ValueError("Choose --agent codex, opencode, or omp.")
    if not install(root, catalog, selected, dry_run=dry_run, entries=catalog["general"]):
        return 1
    if not dry_run and not config.get("agent"):
        write_json(global_config_path(), {**config, "agent": agent})
    return 0


def setup_command(command, args):
    scope = "project"
    if command == "setup" and not args and sys.stdin.isatty():
        scope = ask("Setup scope (global, project): ")
        if scope not in ("global", "project"):
            raise ValueError("Choose global or project.")
    if command in ("setup", "skills") and args and args[0] in ("--global", "--project"):
        scope = args.pop(0)[2:]
    catalog = read_json(ROOT / "scripts" / "skills-catalog.json")
    if scope == "global":
        return setup_global(args, catalog)
    target = Path(args.pop(0)).resolve() if args and not args[0].startswith("-") else Path.cwd()
    stacks = [args[i + 1] for i, item in enumerate(args[:-1]) if item == "--stack"]
    config_path = target / ".harness" / "config.json"
    skills_only = command == "skills"
    explicit = [args[i + 1] for i, flag in enumerate(args[:-1]) if flag == "--skill"]
    try:
        profiles = [] if skills_only and explicit and not stacks else resolve_profiles(target, stacks)
    except ValueError as error:
        if skills_only or stacks or not sys.stdin.isatty() or not str(error).startswith("No supported framework"):
            raise
        profiles = resolve_profiles(target, choose_entries("profiles", catalog["profiles"]))
    saved = load_project_config(target, required=False) or {}
    agent = next((args[i + 1] for i, item in enumerate(args[:-1]) if item == "--agent"),
                 saved.get("agent") or load_global().get("agent") or "codex")
    skills = explicit.copy()
    if "--all" in args:
        catalog = read_json(ROOT / "scripts" / "skills-catalog.json")
        skills = list(dict.fromkeys(skill for name, profile in profiles for skill in profile["skills"]))
    profile_entries = {}
    for _, profile in (catalog["profiles"].items() if skills_only and not profiles else profiles):
        profile_entries.update(profile["skills"])
        if "--all" in args:
            profile_entries.update(profile.get("optional", {}))
            skills.extend(profile.get("optional", {}))
    if agent not in AGENTS:
        raise ValueError("Choose --agent codex, opencode, or omp.")
    if not skills_only and not skills and "--all" not in args and all(name in saved.get("profiles", []) for name, _ in profiles):
        skills = saved.get("skills", [])
    elif not skills_only and not skills and "--all" not in args and sys.stdin.isatty():
        for _, profile in profiles:
            profile_entries.update(profile.get("optional", {}))
        skills = choose_entries("skills", profile_entries, allow_skip=True)
    if command == "setup-project" and not skills and not sys.stdin.isatty():
        raise ValueError("Framework skills need an explicit choice in non-interactive mode. Use --all or --skill NAME.")
    if skills_only and not skills:
        skills = list(profile_entries)
    if any(name not in profile_entries for name in skills):
        raise ValueError("Requested skill is not available in the selected stack profiles.")
    skills = list(dict.fromkeys(skills))
    print("Stack profiles: " + ", ".join(name for name, _ in profiles))
    if "--dry-run" in args:
        instruction = target / "AGENTS.md"
        decision = "preserve existing" if instruction.exists() else "create"
        print(f"Project instructions: {instruction} ({decision})")
        print(f"Project configuration: {config_path}")
        return 0
    target.mkdir(parents=True, exist_ok=True)
    if not install(target / ".agents", catalog, skills, entries=profile_entries):
        return 1
    if command == "skills":
        return 0
    (target / ".harness" / "runs").mkdir(parents=True, exist_ok=True)
    write_json(config_path, {**saved, "version": 2, "agent": agent,
                             "profiles": [name for name, _ in profiles], "skills": skills,
                             "gates": saved.get("gates", {})})
    workflow_dir = target / ".agents" / "harness"
    workflow_dir.mkdir(parents=True, exist_ok=True)
    workflow = workflow_dir / "WORKFLOW.md"
    if not workflow.exists():
        workflow.write_text((ROOT / "core/workflows/harness.md").read_text())
    agents = target / "AGENTS.md"
    if not agents.exists() and not agents.is_symlink():
        templates = [(ROOT / "templates" / name / "AGENTS.md").read_text().strip() for name, _ in profiles]
        sections = ["# Project Instructions", *templates,
                    "Follow the [workflow and quality gates](.agents/harness/WORKFLOW.md)."]
        if skills:
            links = "\n".join(f"- [{name}](.agents/skills/{name}/SKILL.md)" for name in skills)
            sections.append("## Project skills\n\n" + links)
        agents.write_text("\n\n".join(sections) + "\n")
    else:
        print(f"Preserved: {agents}")
        print("Review AGENTS.md using the workflow and active templates, and ask me before each addition or replacement.")
    return 0


def control_command(project, command, args):
    identifier = args.pop(0) if args and not args[0].startswith("-") else None
    if identifier and not ID.fullmatch(identifier):
        raise ValueError("Expected a run ID from harness status.")
    run_exists = identifier and (project / ".harness/runs" / identifier / "state.json").is_file()
    if command == "resume" and identifier and not run_exists:
        if args and args != ["--approve"] and not (len(args) == 2 and args[0] == "--revise"):
            raise ValueError('Usage: harness resume ID [--revise "FEEDBACK"]')
        execute(project, "develop", "", task_id=identifier,
                approve=args == ["--approve"], revise=args[1] if len(args) == 2 else None)
        return 0
    if args and (command != "resume" or args != ["--approve"]):
        raise ValueError(f"Unexpected arguments for harness {command}.")
    if command in ("pause", "cancel", "resume"):
        return control_run(project, identifier, command, approve=args == ["--approve"]) or 0
    elif identifier and not run_exists and command in ("status", "report"):
        task_status(project, identifier)
        report = project / ".harness/tasks" / identifier / "report.md"
        if command == "report":
            print(report.read_text().rstrip() if report.is_file() else f"Report pending. Artifacts: {report.parent}")
    else:
        show_run(project, identifier, command)
        if command == "status" and not identifier:
            task_status(project)
    return 0


def dispatch(args):
    if not args or args == ["--help"] or args == ["-h"]:
        print(USAGE, end="")
        return 0
    command, *args = args
    project = Path.cwd() if command in ("setup-project", "skills", "setup", "init") else find_project(Path.cwd())
    if command == "test":
        if args:
            raise ValueError("Usage: harness test")
        result = validate(project)
        return 0 if result["status"] == "pass" else 1
    if command in ("develop", "fix", "refactor"):
        config = load_project_config(project)
        requirement, agent, options = run_options(args, config)
        return start_run(project, command, requirement, agent, options) or 0
    if command in ("init", "setup", "skills", "setup-project"):
        return setup_command(command, args)
    if command in ("status", "report", "usage", "pause", "cancel", "resume"):
        return control_command(project, command, args)
    print(f"Unknown command: {command}\n\n{USAGE}", file=sys.stderr)
    return 1
