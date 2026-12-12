from datetime import datetime, timezone
import hashlib
import json
import signal
from pathlib import Path
import re
import subprocess
import sys
import uuid

from .codex import run as run_codex
from .project import load_project_config, read_json, write_atomic, write_json
from .validate import validate
from .runs import project_lock

KINDS = ("develop", "fix", "refactor")
PHASES = ("planning", "planApproval", "implementation", "testing", "review", "fix", "finalApproval", "complete")
ID = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
NEXT_PHASE = {
    "planning": "planApproval",
    "implementation": "testing",
    "fix": "testing",
    "review": "finalApproval",
}

def load(project, task_id):
    if not ID.fullmatch(task_id or ""):
        raise ValueError("Expected a task ID from harness status.")
    directory = Path(project) / ".harness/tasks" / task_id
    state = read_json(directory / "state.json")
    if state.get("id") != task_id or state.get("phase") not in PHASES:
        raise ValueError(f"Invalid state for task {task_id}.")
    return directory, state

def status(project, task_id=None):
    root = Path(project) / ".harness/tasks"
    files = [root / task_id / "state.json"] if task_id else sorted(root.glob("*/state.json"))
    for file in files:
        state = read_json(file)
        issue = state.get("issue")
        print(f"{state['id']}  {issue['status']+' ('+state['phase']+')' if issue else state['phase']}  retries {state.get('retries',0)}/3" + (f"  {issue['message']}" if issue else ""))
    if not files:
        print("No harness tasks.")

class Terminated(Exception):
    pass


def _terminate(_signum, _frame):
    raise Terminated("Terminated.")


def execute(project, kind, requirement, revise=None, task_id=None, approve=False):
    with project_lock(Path(project)):
        previous = signal.signal(signal.SIGTERM, _terminate)
        try:
            return _execute(project, kind, requirement, revise, task_id, approve)
        finally:
            signal.signal(signal.SIGTERM, previous)


def _execute(project, kind, requirement, revise, task_id, approve):
    project = Path(project).resolve()
    config = load_project_config(project)
    if config.get("agent") != "codex":
        raise ValueError("Executable workflows require Codex. Re-run harness init for Codex.")
    subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=project, check=True, stdout=subprocess.DEVNULL)
    if task_id:
        directory, state = load(project, task_id)
        if revise:
            if state["phase"] != "planApproval":
                raise ValueError("Plan revisions require a task awaiting plan approval.")
            state["revision"] = revise
            state["phase"] = "planning"
    else:
        state = {"version": 1, "id": str(uuid.uuid4()), "kind": kind, "requirement": requirement, "phase": "planning", "retries": 0, "approvals": {}}
        directory = project / ".harness/tasks" / state["id"]
        (directory / "logs").mkdir(parents=True)
        print("Task: " + state["id"])
    state.pop("issue", None)
    try:
        _advance(project, directory, state, approve)
    except (ValueError, RuntimeError, OSError, Terminated, KeyboardInterrupt) as error:
        interrupted = isinstance(error, (Terminated, KeyboardInterrupt))
        status = "interrupted" if interrupted else "blocked"
        state["issue"] = {"status": status, "message": str(error)}
        write_json(directory / "state.json", state)
        print(f"{state['id']}  {status} ({state['phase']})  retries {state['retries']}/3")
        if interrupted:
            raise SystemExit(143 if isinstance(error, Terminated) else 130) from None
        raise ValueError(str(error)) from error


def _advance(project, directory, state, approve):
    while state["phase"] != "complete":
        phase = state["phase"]
        if phase not in ("planning", "planApproval"):
            approved = state["approvals"].get("plan", {}).get("sha256")
            if hashlib.sha256((directory / "plan.md").read_bytes()).hexdigest() != approved:
                raise ValueError("The approved plan changed. Restore the approved artifact or create a new task.")
        if phase in ("planApproval", "finalApproval"):
            planning = phase == "planApproval"
            artifact = directory / ("plan.md" if planning else "report.md")
            reviewed = artifact.read_bytes()
            print(reviewed.decode().rstrip())
            if not approve:
                if not sys.stdin.isatty():
                    print("Approval requires an interactive terminal. Run harness resume with this task ID there.")
                    break
                question = "Approve this plan?" if planning else "Approve the final report?"
                if input(f"{question} [y/N] ").strip().lower() not in ("y", "yes"):
                    break
            if artifact.read_bytes() != reviewed:
                raise ValueError("The artifact changed during approval. Review it again with harness resume.")
            approve = False
            state["approvals"]["plan" if planning else "final"] = {
                "sha256": hashlib.sha256(reviewed).hexdigest(),
                "at": datetime.now(timezone.utc).isoformat(),
            }
            state["phase"] = "implementation" if planning else "complete"
            write_json(directory / "state.json", state)
            continue
        # Persist the next operation before running it so an interruption can replay that phase.
        write_json(directory / "state.json", state)
        if phase == "testing":
            result = validate(project)
            write_json(directory / "validation.json", result)
            if result["status"] == "blocked":
                raise ValueError("Validation blocked. Review the recorded checks and resolve the environment or configuration.")
            if result["status"] == "fail":
                if state["retries"] >= 3:
                    # Another resume can rerun the checks after a manual repair, with the same retry budget.
                    state["phase"] = "testing"
                    raise ValueError("Retry limit reached.")
                state["retries"] += 1
                state["phase"] = "fix"
            else:
                state["phase"] = "review"
            write_json(directory / "state.json", state)
            continue
        prompt = f"Phase: {phase}\nTask: {state['kind']}\nUser requirement:\n{state['requirement']}\n"
        if phase == "planning":
            prompt += "Inspect repository without edits. Return Markdown plan, implementation steps, acceptance criteria, verification."
        elif phase == "review":
            prompt += "Review the diff against plan. List blocking correctness or regression findings."
        else:
            prompt += "Approved plan:\n" + (directory / "plan.md").read_text() + "\nImplement the plan and summarize changes."
        if phase == "planning" and state.get("revision"):
            previous = (directory / "plan.md").read_text()
            prompt += f"\nPrevious plan:\n{previous}\nRevision requested:\n{state['revision']}"
        print(f"Running {phase} for {state['id']}.", flush=True)
        reply = run_codex(phase, prompt, project, directory / "logs" / f"{phase}-{uuid.uuid4()}.log")
        if phase == "planning":
            state.pop("revision", None)
            print(reply)
        if phase == "review":
            try:
                review = json.loads(reply)
                findings = review["blockingFindings"]
                if not isinstance(review["summary"], str) or not isinstance(findings, list):
                    raise ValueError
            except (ValueError, TypeError, KeyError) as error:
                raise ValueError("Codex review returned invalid structured findings.") from error
            write_json(directory / "review.json", review)
            if findings:
                if state["retries"] >= 3:
                    raise ValueError("Retry limit reached.")
                state["retries"] += 1
                state["phase"] = "fix"
                write_json(directory / "state.json", state)
                continue
        artifact = "plan.md" if phase == "planning" else f"{phase}.md"
        write_atomic(directory / artifact, reply.rstrip() + "\n")
        state["phase"] = NEXT_PHASE.get(phase, "testing")
        if state["phase"] in ("planApproval", "finalApproval"):
            if state["phase"] == "finalApproval":
                validation = read_json(directory / "validation.json")
                checks = "\n".join(f"- {check['status'].upper()} {check['name']}" for check in validation["checks"])
                write_atomic(directory / "report.md", f"# Task report\n\nRequirement: {state['requirement']}\n\n{checks}\n\nReview:\n{review['summary']}\n")
            write_json(directory / "state.json", {**state, "updatedAt": datetime.now(timezone.utc).isoformat()})
            continue
        write_json(directory / "state.json", {**state, "updatedAt": datetime.now(timezone.utc).isoformat()})
    print(f"{state['id']}  {state['phase']}  retries {state['retries']}/3")
