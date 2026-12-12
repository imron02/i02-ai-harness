"""Exercise the new CLI with subprocess fixtures for all supported agents."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

HARNESS = str(Path(__file__).resolve().parents[1] / "harness")

FAKE = r"""#!/usr/bin/env python3.15
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid

agent = Path(sys.argv[0]).name
args = sys.argv[1:]
models = ["example/reason", "example/execute", "example/updated", "gpt-6.2-sol", "gpt-6-luna"]

def send(**event):
    print(json.dumps(event), flush=True)

if "app-server" in args:
    for line in sys.stdin:
        identifier = json.loads(line).get("id")
        if identifier == 1:
            send(id=1, result={})
        if identifier == 2:
            send(id=2, result={"data": [{"model": model, "supportedReasoningEfforts":
                 [{"reasoningEffort": "medium"}]} for model in models]})
    sys.exit()
if args[0] == "models":
    if agent == "opencode":
        print("\n".join([*models, "example/reason#focused"]))
    else:
        send(models=[{"provider": "example", "id": model.split("/")[1], "thinking": ["medium"]}
                     for model in models if "/" in model])
    sys.exit()

def option(flag):
    return args[args.index(flag) + 1] if flag in args else next(
        (arg.split("=", 1)[1] for arg in args if arg.startswith(flag + "=")), None)

if agent == "codex":
    prompt = sys.stdin.read()
    resume = args[-2] if "resume" in args else False
elif agent == "opencode":
    prompt = Path(option("--file")).read_text()
    resume = option("--session")
else:
    prompt = Path(next(arg[1:] for arg in args if arg.startswith("@"))).read_text()
    resume = option("--resume")

phase = re.search(r"^Phase: ([\w-]+)", prompt)[1]
reasoning = phase in ("planning", "simplification-plan", "review-plan")
if agent == "codex" and not resume:
    assert option("--sandbox") == ("read-only" if reasoning else "workspace-write")
if agent == "omp":
    assert reasoning == ("--no-tools" in args)
if agent == "opencode" and reasoning:
    config = json.loads(os.environ["OPENCODE_CONFIG_CONTENT"])
    assert any(rule["action"] == "*" and rule["effect"] == "deny"
               for rule in config["agents"]["i02-harness"]["permissions"])
session = resume or f"session-{uuid.uuid4()}"
with Path(".harness/trace").open("a") as trace:
    trace.write(json.dumps(dict(phase=phase, model=option("--model"), session=session, resume=resume)) + "\n")

mode = os.environ.get("I02_MODE")
file = Path("fixture.txt")
result = dict(status="done", summary=phase, plan="", todo="", findings=[], tests=[])
if reasoning:
    result.update(status="done" if phase == "planning" else "no-change", plan="# Plan\nVerify fixture outcome.")
    if phase == "planning":
        result["todo"] = "- [ ] Update the fixture"
if mode == "illegal" and phase == "planning":
    file.write_text("illegal")
if phase == "implementation":
    if mode == "wait":
        time.sleep(30)
        sys.exit(5)
    if mode == "slow":
        time.sleep(1)
    file.write_text("broken" if mode in ("always-fail", "repair") else "pass")
    result["todo"] = "- [x] Updated the fixture"
    if mode == "remove-gate":
        path = Path("package.json")
        manifest = json.loads(path.read_text())
        del manifest["scripts"]["test"]
        manifest["scripts"]["build"] = "fixture"
        path.write_text(json.dumps(manifest))
if phase == "testing":
    if mode == "repair" and resume:
        file.write_text("pass")
    result["tests"] = ["Read fixture.txt"]
body = json.dumps(result)
if agent == "codex":
    send(type="thread.started", thread_id=session)
    send(type="item.completed", item={"type": "agent_message", "text": body})
    send(type="turn.completed", usage={"input_tokens": 8, "output_tokens": 3, "cached_input_tokens": 2})
elif agent == "opencode":
    send(type="text", sessionID=session, part={"text": body})
    send(type="step_finish", sessionID=session,
         part={"reason": "stop", "cost": 0.001, "tokens": {"input": 8, "output": 3}})
else:
    send(type="session", id=session)
    send(type="message_end", message={"role": "assistant", "stopReason": "stop",
         "content": [{"type": "text", "text": body}], "usage": {"input": 8, "output": 3, "cost": {"total": 0.001}}})
    send(type="agent_end", isTerminal=True)
"""


def invoke(project, env, *args, code=0):
    result = subprocess.run([HARNESS, *args], cwd=project, env=env, stdin=subprocess.DEVNULL,
                            text=True, capture_output=True, timeout=35)
    output = result.stdout + result.stderr
    assert result.returncode == code, output
    return output


def fixture(root, name, agent, framework):
    project = root / name
    project.mkdir()
    git = lambda *args: subprocess.run(["git", *args], cwd=project, check=True, capture_output=True)
    git("init", "-q")
    (project / ".gitignore").write_text(".harness/\n")
    (project / "fixture.txt").write_text("initial")
    if framework == "laravel":
        (project / "composer.json").write_text(json.dumps({
            "require": {"laravel/framework": "*"}, "scripts": {"test": "fixture"}
        }))
    else:
        (project / "package.json").write_text(json.dumps({
            "dependencies": {"next" if framework == "nextjs" else "expo": "*"},
            "packageManager": "npm", "scripts": {"test": "fixture"}
        }))
    skill = {"nextjs": "next-dev-loop", "expo": "expo-router", "laravel": "laravel-best-practices"}[framework]
    location = project / ".agents" / "skills" / skill
    location.mkdir(parents=True)
    (location / "SKILL.md").write_text(f"---\nname: {skill}\n---\n")
    (project / "AGENTS.md").write_text("Existing instructions\n")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
    return project, skill


def run_id(output):
    return re.search(r"^Run: ([a-f0-9-]+)$", output, re.M)[1]


def configure(project, agent, model):
    path = project / ".harness/config.json"
    config = json.loads(path.read_text())
    config["models"] = {agent: {"execution": {"model": model}}}
    path.write_text(json.dumps(config))


def trace(project):
    return [json.loads(line) for line in (project / ".harness/trace").read_text().splitlines()]


def wait_for_phase(project, name):
    for _ in range(200):
        if (project / ".harness/trace").exists() and any(row["phase"] == name for row in trace(project)):
            return
        time.sleep(.025)
    raise AssertionError(f"{name} never started")


def main(root):
    binaries = root / "bin"
    binaries.mkdir()
    for agent in ["codex", "opencode", "omp"]:
        file = binaries / agent
        file.write_text(FAKE)
        file.chmod(0o755)
    for executable in ["npm", "composer"]:
        file = binaries / executable
        file.write_text('#!/usr/bin/env python3.15\nfrom pathlib import Path\n'
                        'raise SystemExit(int(Path("fixture.txt").read_text() != "pass"))\n')
        file.chmod(0o755)
    config = root / "global.json"
    config.write_text(json.dumps({"models": {
        "opencode": {"reasoning": {"model": "example/reason", "variant": "focused"}},
        "omp": {"reasoning": {"model": "example/reason", "effort": "medium"}}
    }}))
    env = {**os.environ, "PATH": f"{binaries}:{os.environ['PATH']}", "I02_HARNESS_CONFIG": str(config)}
    global_skills = root / "user-agents"
    folder = global_skills / "skills/code-simplification"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: code-simplification\n---\n")
    env["I02_AGENTS_DIR"] = str(global_skills)
    invoke(root, env, "setup", "--global", "--agent", "omp", "--skill", "code-simplification", "--dry-run")
    assert "agent" not in json.loads(config.read_text())
    invoke(root, env, "setup", "--global", "--agent", "omp", "--skill", "code-simplification")
    assert json.loads(config.read_text())["agent"] == "omp"
    for agent, framework, command in [("codex", "nextjs", "develop"), ("opencode", "expo", "fix"), ("omp", "laravel", "refactor")]:
        project, skill = fixture(root, agent, agent, framework)
        invoke(project, env, "init", "--agent", agent, "--skill", skill)
        if agent != "codex":
            configure(project, agent, "example/execute")
        options = json.loads(invoke(project, env, command, "Fixture", "--dry-run"))
        assert options["agent"] == agent and len(options["phases"]) == 9
        assert not list((project / ".harness/runs").iterdir())
        mode = "repair" if agent == "codex" else "normal"
        output = invoke(project, {**env, "I02_MODE": mode}, command, "Fixture")
        run = run_id(output)
        result = invoke(project, env, "report", run)
        assert "Status: completed" in result and "simplification-execution: skipped" in result
        assert "test: pass (exit 0)" in result and "fixture.txt" in result
        events = trace(project)
        if agent == "codex":
            testing = [row for row in events if row["phase"] == "testing"]
            assert len(testing) == 3 and all(row["session"] == testing[0]["session"] for row in testing)
            assert len([row for row in events if row["phase"] == "review-plan"]) == 2
            assert events[0]["model"] == "gpt-6.2-sol" and testing[0]["model"] == "gpt-6-luna"
        else:
            assert events[1]["model"] == "example/execute"
        assert (project / "tasks/plan.md").exists() and (project / "tasks/todo.md").exists()
        usage = json.loads(invoke(project, env, "usage", run))
        assert usage["input"] > 0 and usage["reasoning"] is None
        invoke(project, env, command, "Fixture", "--llm", agent, code=1)
        invoke(project, env, "init", "--agent", agent)
        if agent != "codex":
            assert json.loads(invoke(project, env, command, "Fixture", "--dry-run"))["models"]["execution"]["model"] == "example/execute"

    project, skill = fixture(root, "approvals", "omp", "nextjs")
    invoke(project, env, "init", "--agent", "omp", "--skill", skill)
    configure(project, "omp", "example/execute")
    run = run_id(invoke(project, env, "develop", "Fixture", "--approve-before", "implementation"))
    assert "Approval pending" in invoke(project, env, "status", run)
    configure(project, "omp", "example/updated")
    invoke(project, env, "resume", run, "--approve")
    assert trace(project)[1]["model"] == "example/execute"
    assert json.loads(invoke(project, env, "develop", "Fixture", "--dry-run"))["models"]["execution"]["model"] == "example/updated"

    project, skill = fixture(root, "review-resume", "codex", "nextjs")
    invoke(project, env, "init", "--agent", "codex", "--skill", skill)
    run = run_id(invoke(project, env, "develop", "Fixture", "--approve-before", "testing"))
    reviews_before = len([event for event in trace(project) if event["phase"] == "review-plan"])
    (project / "after-review.txt").write_text("Changed while paused\n")
    invoke(project, env, "resume", run, "--approve")
    reviews_after = len([event for event in trace(project) if event["phase"] == "review-plan"])
    assert reviews_after == reviews_before + 1

    project, skill = fixture(root, "legacy-review-resume", "codex", "nextjs")
    invoke(project, env, "init", "--agent", "codex", "--skill", skill)
    run = run_id(invoke(project, env, "develop", "Fixture", "--approve-before", "testing"))
    state_path = project / ".harness/runs" / run / "state.json"
    state = json.loads(state_path.read_text())
    del state["reviewedFiles"]
    state_path.write_text(json.dumps(state))
    reviews_before = len([event for event in trace(project) if event["phase"] == "review-plan"])
    invoke(project, env, "resume", run, "--approve")
    reviews_after = len([event for event in trace(project) if event["phase"] == "review-plan"])
    assert reviews_after == reviews_before + 1

    project, skill = fixture(root, "missing-model", "omp", "laravel")
    invoke(project, env, "init", "--skill", skill)
    assert "models.omp.execution" in invoke(project, env, "develop", "Fixture", "--dry-run", code=1)
    configure(project, "omp", "example/unavailable")
    output = invoke(project, env, "develop", "Fixture", code=1)
    assert "does not list example/unavailable" in output and not (project / ".harness/trace").exists()

    for mode, required in [("always-fail", "Retry limit reached"), ("illegal", "read-only phase changed project files"),
                           ("remove-gate", "node:test: blocked")]:
        project, skill = fixture(root, mode, "codex", "nextjs")
        invoke(project, env, "init", "--agent", "codex", "--skill", skill)
        output = invoke(project, {**env, "I02_MODE": mode}, "fix", "Fixture", "--retries", "0", code=1)
        assert required in invoke(project, env, "report", run_id(output))

    for mode, command in [("wait", "cancel"), ("slow", "pause")]:
        project, skill = fixture(root, command, "codex", "nextjs")
        invoke(project, env, "init", "--agent", "codex", "--skill", skill)
        with subprocess.Popen([HARNESS, "develop", "Fixture"], cwd=project, env={**env, "I02_MODE": mode},
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as process:
            wait_for_phase(project, "implementation")
            assert "A workflow holds" in invoke(project, env, "resume", code=1)
            invoke(project, env, command)
            output, _ = process.communicate(timeout=10)
        run = run_id(output)
        assert ("cancelled" if command == "cancel" else "paused") in invoke(project, env, "status", run)
        if command == "pause":
            (project / ".harness/run.lock").write_text("2147483647\n")
            invoke(project, env, "resume", run)
            assert len([item for item in trace(project) if item["phase"] == "implementation"]) == 1

    print("PASS: model routing, all adapters, gate retry, re-review, approvals, artifacts, controls, usage, and stale lock recovery")


with tempfile.TemporaryDirectory(prefix="i02-autonomous-") as folder:
    main(Path(folder))
