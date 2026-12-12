"""End-to-end workflow fixtures. Run with python3.15 tests/harness.py."""

import errno
import json
import os
import pty
from pathlib import Path
import re
import select
import subprocess
import tempfile
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
HARNESS = str(ROOT / "harness")

FAKE_CODEX = r"""#!/usr/bin/env python3.15
import json
import os
from pathlib import Path
import re
import sys
import time

prompt = sys.stdin.read()
phase = re.search(r"^Phase: (\w+)", prompt, re.M)[1]
args = sys.argv[1:]
sandbox = "read-only" if phase in ("planning", "review") else "workspace-write"
if (args[0] != "exec" or args[-1] != "-" or args[args.index("--sandbox") + 1] != sandbox
        or ("--output-schema" in args) != (phase == "review")):
    sys.exit(42)
with Path(".harness/fixture.trace").open("a") as trace:
    trace.write(phase + "\n")
mode = os.environ.get("I02_FIXTURE_MODE")
cart = Path("cart.txt")
if phase == "planning":
    print("# Revised plan" if "Revision requested:" in prompt else "# Initial plan")
elif phase == "implementation":
    partial = Path("partial.txt")
    continuing = partial.exists()
    partial.write_text("saved partial work\n")
    if mode == "interrupt":
        time.sleep(30)
    else:
        cart.write_text("broken")
        print("Continued partial work." if continuing else "Implemented cart.")
elif phase == "fix":
    if mode != "retry-limit":
        cart.write_text("ready" if cart.read_text() == "broken" else "reviewed")
    print("Repaired cart.")
elif phase == "review":
    findings = [] if cart.read_text() == "reviewed" else ["cart.txt: fix review issue"]
    print("invalid reply" if mode == "bad-review"
          else json.dumps({"summary": "Reviewed cart.", "blockingFindings": findings}))
else:
    sys.exit(43)
"""

FAKE_NPM = r"""#!/usr/bin/env python3.15
from pathlib import Path
import sys
with Path(".harness/fixture.trace").open("a") as trace:
    trace.write("npm:" + " ".join(sys.argv[1:]) + "\n")
sys.exit(int(Path("cart.txt").read_text() not in ("ready", "reviewed")))
"""

FAKE_COMPOSER = r"""#!/usr/bin/env python3.15
from pathlib import Path
import sys
with Path(".harness/fixture.trace").open("a") as trace:
    trace.write("composer:" + " ".join(sys.argv[1:]) + "\n")
"""


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def invoke(project, env, *args, code=0):
    result = subprocess.run(
        [HARNESS, *args], cwd=project, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30,
    )
    assert result.returncode == code, result.stdout
    return result.stdout


def start(project, env, mode="develop"):
    result = subprocess.run(
        [sys.executable, "-c",
         "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
         "from i02_harness.tasks import execute; "
         "execute(Path.cwd(), sys.argv[2], 'Build a fixture cart')",
         str(ROOT / "scripts"), mode],
        cwd=project, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    output = result.stdout
    task = re.search(r"^Task: ([0-9a-f-]+)$", output, re.M)[1]
    assert "Approval requires an interactive terminal" in output
    assert "planApproval" in output
    return task


def state(project, task):
    return json.loads((project / ".harness" / "tasks" / task / "state.json").read_text())


class Terminal:
    def __init__(self, project, env, task):
        self.master, slave = pty.openpty()
        try:
            self.process = subprocess.Popen(
                [HARNESS, "resume", task], cwd=project, env=env,
                stdin=slave, stdout=slave, stderr=slave,
            )
        finally:
            os.close(slave)
        self.buffer = b""

    def read(self):
        assert select.select([self.master], [], [], 12)[0], self.buffer.decode()
        try:
            return os.read(self.master, 4096)
        except OSError as error:
            if error.errno != errno.EIO:
                raise
            return b""

    def until(self, text):
        target = text.encode()
        while target not in self.buffer:
            chunk = self.read()
            assert chunk, self.buffer.decode()
            self.buffer += chunk
        self.buffer = self.buffer.split(target, 1)[1]

    def answer(self, value):
        os.write(self.master, (value + "\n").encode())

    def finish(self, code=0):
        while chunk := self.read():
            self.buffer += chunk
        assert self.process.wait(timeout=5) == code, self.buffer.decode()
        return self.buffer.decode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=5)
        os.close(self.master)


def fixture(root, env, name, profiles=("nextjs",), existing=None, checks=True):
    project = root / name
    project.mkdir()
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    dependencies = {"next": "*" for profile in profiles if profile == "nextjs"}
    if "expo" in profiles:
        dependencies["expo"] = "*"
    if dependencies:
        write(project / "package.json", json.dumps({
            "dependencies": dependencies, "packageManager": "npm", "scripts": {"test": "fixture"} if checks else {},
        }))
    if "laravel" in profiles:
        write(project / "composer.json", json.dumps({
            "require": {"laravel/framework": "*"}, "scripts": {"test": "fixture"} if checks else {},
        }))
    if existing is not None:
        write(project / "AGENTS.md", existing)
    options = ["--agent", "codex"]
    for profile in profiles:
        skill = {"nextjs": "next-dev-loop", "expo": "expo-router", "laravel": "laravel-best-practices"}[profile]
        write(project / ".agents" / "skills" / skill / "SKILL.md", f"---\nname: {skill}\n---\n")
        options += ["--stack", profile, "--skill", skill]
    preview = invoke(project, env, "init", "--dry-run", *options)
    assert "Project configuration:" in preview and not (project / ".harness").exists()
    output = invoke(project, env, "init", *options)
    if existing is not None:
        assert (project / "AGENTS.md").read_text() == existing
        assert "ask me before each addition or replacement" in output
    else:
        assert "(.agents/harness/WORKFLOW.md)" in (project / "AGENTS.md").read_text()
    guide = (project / ".agents/harness/WORKFLOW.md").read_text()
    assert "Ask separately for approval" in guide and "ask again" in guide
    return project


def main(root):
    binaries = root / "bin"
    for name, text in [("codex", FAKE_CODEX), ("npm", FAKE_NPM), ("composer", FAKE_COMPOSER)]:
        write(binaries / name, text).chmod(0o755)
    env = {**os.environ, "PATH": f"{binaries}:" + os.environ["PATH"]}

    project = fixture(root, env, "main app", ("expo", "nextjs", "laravel"), "Keep this custom instruction.\n")
    task = start(project, env)
    assert not (project / "cart.txt").exists()
    trace = project / ".harness/fixture.trace"
    assert trace.read_text() == "planning\n"
    assert "# Revised plan" in invoke(project, env, "resume", task, "--revise", "Add an acceptance check")
    assert state(project, task)["phase"] == "planApproval"
    with Terminal(project, env, task) as terminal:
        terminal.until("Approve this plan?")
        terminal.answer("n")
        terminal.finish()
    assert not (project / "cart.txt").exists()
    with Terminal(project, env, task) as terminal:
        terminal.until("Approve this plan?")
        terminal.answer("y")
        terminal.until("Approve the final report?")
        terminal.answer("n")
        terminal.finish()
    assert state(project, task)["phase"] == "finalApproval"
    plan = project / ".harness/tasks" / task / "plan.md"
    approved_plan = plan.read_text()
    plan.write_text("Changed after approval.")
    assert "The approved plan changed" in invoke(project, env, "resume", task, code=1)
    plan.write_text(approved_plan)
    assert "PASS node:test" in invoke(project, env, "report", task)
    assert "finalApproval" in invoke(project, env, "resume", task)
    with Terminal(project, env, task) as terminal:
        terminal.until("Approve the final report?")
        terminal.answer("yes")
        terminal.finish()
    result = state(project, task)
    assert result["phase"] == "complete" and result["retries"] == 2, result
    assert set(result["approvals"]) == {"plan", "final"}, result
    events = trace.read_text().splitlines()
    assert events.count("npm:run test") == events.count("composer:run-script test") == 3, events
    assert events.count("review") == events.count("fix") == 2, events
    assert (project / "AGENTS.md").read_text() == "Keep this custom instruction.\n"

    blocked = fixture(root, env, "blocked", checks=False)
    assert "no checks ran" in invoke(blocked, env, "test", code=1)
    (blocked / ".harness/config.json").write_text('{"version":1,"agent":"codex","profiles":["generic"],"skills":[]}')
    assert "Invalid project configuration" in invoke(blocked, env, "test", code=1)
    unsupported = root / "unsupported"
    write(unsupported / "package.json", '{"dependencies":{"react-native":"*"}}')
    assert "No supported framework detected" in invoke(unsupported, env, "test", code=1)

    excessive = fixture(root, env, "retry cap")
    capped = start(excessive, env, "fix")
    with Terminal(excessive, {**env, "I02_FIXTURE_MODE": "retry-limit"}, capped) as terminal:
        terminal.until("Approve this plan?")
        terminal.answer("y")
        assert "Retry limit reached" in terminal.finish(1)
    result = state(excessive, capped)
    assert result["phase"] == "testing" and result["retries"] == 3 and result["issue"]["status"] == "blocked"

    interrupted = fixture(root, env, "interrupted")
    resumed = start(interrupted, env, "refactor")
    with Terminal(interrupted, {**env, "I02_FIXTURE_MODE": "interrupt"}, resumed) as terminal:
        terminal.until("Approve this plan?")
        terminal.answer("y")
        terminal.until("Running implementation")
        for _ in range(200):
            if (interrupted / "partial.txt").exists():
                break
            time.sleep(0.02)
        assert (interrupted / "partial.txt").exists()
        assert "A workflow holds" in invoke(interrupted, env, "resume", resumed, code=1)
        terminal.process.terminate()
        terminal.finish(143)
    result = state(interrupted, resumed)
    assert result["phase"] == "implementation" and result["issue"]["status"] == "interrupted", result
    assert not (interrupted / ".harness/run.lock").exists()
    malformed = {**env, "I02_FIXTURE_MODE": "bad-review"}
    assert "blocked (review)" in invoke(interrupted, malformed, "resume", resumed, code=1)
    assert (interrupted / ".harness/tasks" / resumed / "implementation.md").read_text() == "Continued partial work.\n"
    assert "finalApproval" in invoke(interrupted, env, "resume", resumed)
    assert state(interrupted, resumed)["retries"] == 2
    print("PASS: profile validation, approvals, retries, review, locking, and interrupted resume")


with tempfile.TemporaryDirectory(prefix="i02-workflow-") as folder:
    main(Path(folder))
