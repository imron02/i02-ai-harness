from .process import run_phase
from .project import SCRIPTS


def run(phase, prompt, project, log_path=None, timeout=None):
    sandbox = "read-only" if phase in ("planning", "review") else "workspace-write"
    args = ["exec", "--ephemeral", "--sandbox", sandbox, "--color", "never"]
    if phase == "review": args += ["--output-schema", str(SCRIPTS / "review-schema.json")]
    args.append("-")
    result = run_phase("codex", args, project, prompt.encode(), log_path, timeout=timeout)
    if result["code"]:
        raise RuntimeError(f"Codex exited with code {result['code']}")
    return result["output"].strip()
