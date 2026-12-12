from contextlib import contextmanager
from datetime import datetime, timezone
import math
import hashlib
import json
import os
from pathlib import Path
import subprocess
import uuid

from .agents import preflight, run as run_agent
from .models import resolve
from .project import load_project_config, read_json, write_atomic, write_json
from .validate import validate

PIPELINE = [
    ("planning", "reasoning"),
    ("implementation", "execution"),
    ("simplification-plan", "reasoning"),
    ("simplification-execution", "execution"),
    ("review-plan", "reasoning"),
    ("review-remediation", "execution"),
    ("testing", "execution"),
    ("gates", None),
    ("report", None),
]
DONE = {"completed", "blocked", "failed", "cancelled"}

def run_path(project, identifier):
    return Path(project) / ".harness/runs" / identifier

def project_files(project):
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=project
    ).decode().split("\0")
    files = {}
    for name in filter(None, paths):
        if name.startswith(".harness/") or name in ("tasks/plan.md", "tasks/todo.md"):
            continue
        path = project / name
        if path.is_symlink():
            files[name] = str(path.readlink())
        elif path.is_file():
            files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


@contextmanager
def project_lock(project):
    lock = project / ".harness/run.lock"
    recovery = lock.with_name("run.lock.recovery")
    try:
        with lock.open("x") as stream:
            stream.write(f"{os.getpid()}\n")
    except FileExistsError:
        try:
            recovery.mkdir()
        except FileExistsError as error:
            raise ValueError(f"A workflow holds {lock}.") from error
        try:
            if lock.exists():
                try:
                    owner = int(lock.read_text().strip())
                    if owner < 2:
                        raise ValueError()
                    os.kill(owner, 0)
                except ProcessLookupError:
                    lock.unlink()
                except (ValueError, PermissionError, OSError) as error:
                    raise ValueError(f"A workflow holds {lock}.") from error
                else:
                    raise ValueError(f"A workflow holds {lock}.")
            try:
                with lock.open("x") as stream:
                    stream.write(f"{os.getpid()}\n")
            except FileExistsError as error:
                raise ValueError(f"A workflow holds {lock}.") from error
        finally:
            recovery.rmdir()
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def start(project, kind, requirement, agent, options):
    project = Path(project).resolve()
    config = load_project_config(project)
    models = resolve(agent, config)
    phases = [{"name": name, "role": role, "model": models.get(role, {}).get("model")} for name, role in PIPELINE]
    if options.get("dryRun"):
        print(json.dumps({"kind": kind, "agent": agent, "models": models, "profiles": config["profiles"], "options": options, "phases": phases}, indent=2))
        return
    if any(name not in dict(PIPELINE) for name in options.get("approvals", [])):
        raise ValueError("Unknown approval phase. See --dry-run for phase names.")
    with project_lock(project):
        head = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=project, capture_output=True)
        if head.returncode:
            raise ValueError("Autonomous runs require an accessible Git working tree with a commit.")
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=all", "--", ".",
             ":!.harness", ":!.agents", ":!AGENTS.md", ":!tasks/plan.md", ":!tasks/todo.md"], cwd=project)
        if dirty and not options.get("allowDirty"):
            raise ValueError("Project has existing changes. Commit them or approve this workspace with --allow-dirty.")
        runs = project / ".harness/runs"
        previous = sorted((read_json(file) for file in runs.glob("*/state.json")),
                          key=lambda state: state.get("createdAt", ""), reverse=True)
        for old in previous:
            if old.get("status") not in DONE:
                raise ValueError(f"Run {old['id']} is active. Resume or cancel it first.")
        if options.get("maxCost") is not None and agent == "codex":
            raise ValueError("Codex does not report a measurable USD cost. Omit --max-cost.")
        task_files = previous[0].get("taskFiles", {}) if previous else {}
        check_task_files(project, task_files)
        preflight(agent, models, project)
        checks = validate(project, preflight=True, log=lambda _line: None)
        frozen = {"profiles": checks["profiles"],
                  "required": [check["name"] for check in checks["checks"] if check["required"]],
                  "optional": config.get("gates", {}).get("optional", [])}
        identifier = str(uuid.uuid4())
        directory = run_path(project, identifier)
        (directory / "logs").mkdir(parents=True)
        state = {"version": 2, "id": identifier, "kind": kind, "requirement": requirement, "project": str(project), "agent": agent, "models": models, "config": config, "options": options, "status": "running", "phase": 0, "createdAt": datetime.now(timezone.utc).isoformat(), "steps": [], "outcomes": {}, "approvals": []}
        state["frozenGates"] = frozen
        state["taskFiles"] = task_files
        write_atomic(directory / "requirement.md", requirement + "\n")
        write_json(directory / "state.json", state)
        print("Run: " + identifier)
        return advance(project, directory, state)


def check_task_files(project, expected):
    tasks = project / "tasks"
    if tasks.is_symlink():
        raise ValueError(f"Unsafe directory: {tasks}")
    for key in ("plan", "todo"):
        path = tasks / f"{key}.md"
        if path.is_symlink() or (path.exists() and (
            not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected.get(key)
        )):
            raise ValueError(f"{path} belongs to another task or was edited.")


def _record_usage(state, usage):
    totals = state.setdefault("usage", {})
    for metric in ("input", "output", "cached", "reasoning", "cost"):
        value = usage.get(metric)
        if type(value) in (int, float) and math.isfinite(value) and value >= 0:
            totals[metric] = (totals.get(metric) or 0) + value
        else:
            totals.setdefault(metric, None)
    return totals


def _write_task_artifacts(project, directory, state, phase, result):
    task_files = state.setdefault("taskFiles", {})
    check_task_files(project, task_files)
    for key in ("plan", "todo"):
        if result.get(key):
            content = result[key] + "\n"
            write_atomic(directory / f"{phase}-{key}.md", content)
            write_atomic(project / "tasks" / f"{key}.md", content)
            task_files[key] = hashlib.sha256(content.encode()).hexdigest()


def _write_report(project, directory, state, baseline):
    lines = ["# Run report", "", f"Status: {state['status']}", "", "## Phases"]
    lines.extend(f"- {step['name']}: {step['status']}" for step in state["steps"])
    if state.get("gates"):
        lines.extend(["", "## Quality gates"])
        for check in state["gates"]["checks"]:
            exit_code = f" (exit {check['exitCode']})" if isinstance(check.get("exitCode"), int) else ""
            lines.append(f"- {check['name']}: {check['status']}{exit_code}")
    current = project_files(project)
    modified = sorted(name for name in baseline.keys() | current.keys()
                      if baseline.get(name) != current.get(name))
    lines.extend(["", "## Modified files", *(f"- {name}" for name in modified)])
    if state.get("issue"):
        lines.extend(["", state["issue"]])
    write_atomic(directory / "report.md", "\n".join(lines) + "\n")


def advance(project, directory, state):
    identifier, kind, requirement = (state[key] for key in ("id", "kind", "requirement"))
    agent, options, models = (state[key] for key in ("agent", "options", "models"))
    baseline = project_files(project)
    reviewed_files = state.get("reviewedFiles")
    gate_retries = state.get("gateRetries", 0)
    testing_session = state.get("testingSession") or next(
        (step["session"] for step in reversed(state["steps"])
         if step["name"] == "testing" and step.get("session")), None)
    review_retries = state.get("reviewRetries", 0)
    deadline = datetime.fromisoformat(state["createdAt"]).timestamp() + options["timeout"]
    max_cost = options.get("maxCost")
    while state["phase"] < len(PIPELINE):
        if (directory / "cancel").exists():
            state["status"] = "cancelled"
            break
        if (directory / "pause").exists():
            state["status"] = "paused"
            break
        remaining = deadline - datetime.now(timezone.utc).timestamp()
        if remaining <= 0:
            state.update(status="blocked", issue="Run timeout exceeded.")
            break
        name, role = PIPELINE[state["phase"]]
        if name in ("testing", "gates", "report") and project_files(project) != reviewed_files:
            state["phase"] = PIPELINE.index(("review-plan", "reasoning"))
            write_json(directory / "state.json", state)
            continue
        if name == "report":
            state["status"] = "completed"
            state["report"] = True
            break
        if name == "gates":
            result = validate(project, frozen=state.get("frozenGates"))
            state["gates"] = result
            if result["status"] == "fail" and gate_retries < options["retries"]:
                gate_retries += 1
                state["gateRetries"] = gate_retries
                state["phase"] = PIPELINE.index(("testing", "execution"))
                continue
            if result["status"] != "pass":
                state["status"] = "failed"
                state["issue"] = "Retry limit reached." if result["status"] == "fail" else "Required quality gates failed."
                break
            state["phase"] += 1
            continue
        branch = {"simplification-execution": "simplification-plan", "review-remediation": "review-plan"}.get(name)
        if branch and state["outcomes"].get(branch) == "no-change":
            state["steps"].append({"name": name, "status": "skipped"})
            state["phase"] += 1
            continue
        if name in options.get("approvals", []) and name not in state["approvals"] and state["phase"] not in state["approvals"]:
            state["status"] = "paused"
            state["awaiting"] = name
            break
        prompt = (f"Phase: {name}\nTask: {kind}\nRequirement: {requirement}\n"
                  "Read AGENTS.md and .agents/harness/WORKFLOW.md. Preserve user edits and work within the requirement. "
                  "Return structured JSON with status, summary, plan, todo, findings, and tests.")
        if role == "reasoning":
            prompt += "\nInspect the project without editing files."
        if name == "review-plan":
            prompt += "\nReview the current diff and identify actionable correctness and regression findings."
        if state["steps"]:
            prompt += "\nPrior work: " + "\n".join(step.get("summary", "") for step in state["steps"])
        logfile = directory / "logs" / f"{name}-{uuid.uuid4()}.log"
        try:
            files_before_phase = project_files(project)
            response, session, usage = run_agent(agent, models[role], prompt, project, role == "reasoning", logfile,
                                                 remaining, resume=testing_session if name == "testing" else None,
                                                 cancelled=(directory / "cancel").exists,
                                                 remaining_cost=(max_cost - (state.get("usage", {}).get("cost") or 0)
                                                                 if max_cost is not None and agent == "omp" else None))
            if name == "testing":
                testing_session = session if agent == "codex" else None
                state["testingSession"] = testing_session
            totals = _record_usage(state, usage)
            if max_cost is not None:
                if type(usage.get("cost")) not in (int, float):
                    raise ValueError("Cost limit requires complete provider cost metrics.")
                if totals["cost"] >= max_cost:
                    raise ValueError("Cost limit reached.")
            files_after_phase = project_files(project)
            if role == "reasoning" and files_before_phase != files_after_phase:
                raise ValueError("A read-only phase changed project files.")
            result = json.loads(response)
            if not isinstance(result, dict) or not isinstance(result.get("status"), str):
                raise ValueError("Invalid structured agent result.")
            state["steps"].append({"name": name, "status": result["status"], "summary": result.get("summary", ""),
                                   "session": session, "measurements": [usage], "log": str(logfile.relative_to(directory))})
            state["outcomes"][name] = result["status"]
            _write_task_artifacts(project, directory, state, name, result)
            if result["status"] == "blocked" or (name == "review-remediation" and any(
                finding.get("severity") in ("critical", "high") for finding in result.get("findings", [])
            )):
                state.update(status="blocked", issue=result.get("summary") or "Phase blocked.")
                break
            if name in ("review-plan", "review-remediation"):
                reviewed_files = files_after_phase
                state["reviewedFiles"] = reviewed_files
            if name == "testing" and files_after_phase != reviewed_files:
                if review_retries >= options["retries"]:
                    raise ValueError("Retry limit reached.")
                review_retries += 1
                state["reviewRetries"] = review_retries
                state["phase"] = PIPELINE.index(("review-plan", "reasoning"))
            else:
                state["phase"] += 1
        except InterruptedError:
            state["status"] = "cancelled"
            break
        except Exception as error:
            state["status"] = "failed"
            state["issue"] = str(error)
            break
        write_json(directory / "state.json", state)
    write_json(directory / "state.json", state)
    _write_report(project, directory, state, baseline)
    print(f"{identifier}  {state['status']} (phase {state['phase']})")
    return int(state["status"] in {"blocked", "failed"})

def show(project, identifier=None, mode="status"):
    root = Path(project) / ".harness/runs"
    files = [run_path(project, identifier) / "state.json"] if identifier else sorted(root.glob("*/state.json"))
    if not files:
        print("No autonomous runs.")
        return
    for file in files:
        state = read_json(file)
        if mode == "usage":
            print(json.dumps(state.get("usage", {}), indent=2))
            continue
        print(f"{state['id']}  {state['status']} (phase {state['phase']})")
        if state.get("awaiting") is not None:
            awaiting = state["awaiting"]
            phase = PIPELINE[awaiting][0] if isinstance(awaiting, int) else awaiting
            print(f"Approval pending before {phase}.")
        if mode == "report":
            report = file.parent / "report.md"
            print(report.read_text().rstrip() if report.is_file() else f"Report pending. Artifacts: {file.parent}")

def control(project, identifier, action, approve=False):
    project = Path(project)
    if not identifier:
        candidates = sorted((project / ".harness/runs").glob("*/state.json"),
                            key=lambda file: file.stat().st_mtime, reverse=True)
        if not candidates:
            raise ValueError("No autonomous runs.")
        identifier = candidates[0].parent.name
    directory = run_path(project, identifier)
    state = read_json(directory / "state.json")
    if state.get("status") in DONE:
        raise ValueError(f"Run {identifier} is {state['status']}.")
    if action in ("pause", "cancel"):
        write_atomic(directory / action, datetime.now(timezone.utc).isoformat() + "\n")
        if state["status"] != "running":
            state["status"] = "paused" if action == "pause" else "cancelled"
            write_json(directory / "state.json", state)
        print(f"{action} requested for {identifier}.")
        return 0
    if state["status"] == "running":
        raise ValueError(f"A workflow holds {project / '.harness/run.lock'}.")
    with project_lock(project):
        state = read_json(directory / "state.json")
        awaiting = state.get("awaiting")
        if (awaiting is not None) != approve:
            raise ValueError("Use --approve for a pending checkpoint." if awaiting is not None
                             else "No checkpoint is awaiting approval.")
        if approve:
            state["approvals"].append(PIPELINE[awaiting][0] if isinstance(awaiting, int) else awaiting)
            state.pop("awaiting")
        (directory / "pause").unlink(missing_ok=True)
        state["status"] = "running"
        state.pop("issue", None)
        write_json(directory / "state.json", state)
        return advance(project, directory, state)
