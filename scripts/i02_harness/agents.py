import json
import os
from pathlib import Path
import tempfile

from .process import run_phase

def run(agent, model, prompt, project, read_only=False, log_path=None, timeout=None, resume=None, cancelled=None, remaining_cost=None):
    if agent == "codex":
        return _run_codex(agent, model, prompt, project, read_only, log_path, timeout, resume, cancelled)
    if agent == "opencode":
        return _run_opencode(agent, model, prompt, project, read_only, log_path, timeout, cancelled)
    return _run_omp(agent, model, prompt, project, read_only, log_path, timeout, cancelled, remaining_cost)


def _run_codex(agent, model, prompt, project, read_only, log_path, timeout, resume, cancelled):
    reasoning = model.get("model")
    effort = model.get("effort")
    sandbox = "read-only" if read_only else "workspace-write"
    args = ["--ask-for-approval", "never", "exec"]
    args += ["resume"] if resume else ["--sandbox", sandbox, "--color", "never"]
    args += ["--json", "--model", reasoning]
    if effort:
        args += ["-c", f'model_reasoning_effort="{effort}"']
    args += ["--output-schema", str(Path(__file__).resolve().parents[1] / "phase-schema.json")]
    if read_only:
        args += ["-c", "mcp_servers={}", "--disable", "multi_agent", "--disable", "hooks"]
    else:
        args += ["-c", "sandbox_workspace_write.network_access=false"]
    if resume:
        args += ["-c", f"sandbox_mode={json.dumps(sandbox)}", resume]
    args.append("-")
    raw = run_phase(agent, args, project, prompt.encode(), log_path, timeout=timeout, cancelled=cancelled)["output"]
    events = [json.loads(line) for line in raw.splitlines() if line.strip()]
    response = next((event["item"]["text"] for event in events if event.get("type") == "item.completed" and event.get("item", {}).get("type") == "agent_message"), "")
    if not any(event.get("type") == "turn.completed" for event in events):
        raise RuntimeError("Codex turn did not complete.")
    session = next((event.get("thread_id") for event in events if event.get("type") == "thread.started"), None)
    usage = next((event.get("usage", {}) for event in events if event.get("type") == "turn.completed"), {})
    if not session or (resume and session != resume):
        raise ValueError("Codex returned an invalid session ID.")
    return response, session, {"input": usage.get("input_tokens"), "output": usage.get("output_tokens"),
                               "cached": usage.get("cached_input_tokens"), "reasoning": usage.get("reasoning_output_tokens")}


def _run_opencode(agent, model, prompt, project, read_only, log_path, timeout, cancelled):
    reasoning = model.get("model")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as stream:
        stream.write(prompt)
        prompt_file = stream.name
    try:
        model_id = f"{reasoning}#{model['variant']}" if model.get("variant") else reasoning
        args = ["run", "--standalone", "--format", "json", "--agent", "i02-harness",
                "--model", model_id, "--file", prompt_file]
        deny = lambda action, resource="*": {"action": action, "resource": resource, "effect": "deny"}
        secrets = (".env", ".env.*", "**/.env", "**/.env.*")
        if read_only:
            permissions = [deny("*")]
            permissions.extend({"action": action, "resource": "*", "effect": "allow"}
                               for action in ("read", "glob", "grep", "skill"))
            permissions.extend(deny("read", path) for path in secrets)
        else:
            commands = ("git push *", "git reset --hard *", "git clean *", "rm -rf *",
                        "* migrate:fresh *", "* migrate:reset *", "vercel deploy *", "npm publish *", "eas submit *")
            permissions = [deny("shell", command) for command in commands]
            permissions.extend(deny("edit", path) for path in (*secrets, ".harness/*"))
            permissions.append(deny("subagent"))
        config = json.loads(os.environ.get("OPENCODE_CONFIG_CONTENT") or "{}")
        config.setdefault("agents", {})["i02-harness"] = {"mode": "primary", "permissions": permissions}
        env = {**os.environ, "OPENCODE_CONFIG_CONTENT": json.dumps(config)}
        raw = run_phase(agent, args, project, log_path=log_path, timeout=timeout, env=env, cancelled=cancelled)["output"]
    finally:
        os.unlink(prompt_file)
    events = [json.loads(line) for line in raw.splitlines() if line.strip()]
    response = "".join(event.get("part", {}).get("text", "") for event in events if event.get("type") == "text")
    usage = next((event["part"].get("tokens", {}) for event in reversed(events) if event.get("type") == "step_finish"), {})
    step = next((event["part"] for event in reversed(events) if event.get("type") == "step_finish"), {})
    usage = {**usage, "cached": (usage.get("cache") or {}).get("read"), "cost": step.get("cost")}
    return response, next((event.get("sessionID") for event in events if event.get("sessionID")), None), usage


def _run_omp(agent, model, prompt, project, read_only, log_path, timeout, cancelled, remaining_cost):
    reasoning = model.get("model")
    effort = model.get("effort")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", delete=False) as stream:
        stream.write(prompt)
        prompt_file = stream.name
    try:
        args = ["--print", "--mode=json", "--model", reasoning, f"@{prompt_file}"]
        if effort:
            args += ["--thinking", effort]
        if read_only:
            args += ["--no-tools", "--tools=read,grep,glob"]
        if remaining_cost is not None:
            args.append(f"--max-cost={remaining_cost}")
        raw = run_phase(agent, args, project, log_path=log_path, timeout=timeout, cancelled=cancelled)["output"]
    finally:
        os.unlink(prompt_file)
    events = [json.loads(line) for line in raw.splitlines() if line.strip()]
    for event in events:
        message = event.get("message", {})
        if event.get("type") == "message_end" and message.get("role") == "assistant":
            response = "".join(part.get("text", "") for part in message.get("content", []) if part.get("type") == "text")
            usage = message.get("usage", {})
            usage = {**usage, "cached": usage.get("cacheRead"), "cost": (usage.get("cost") or {}).get("total")}
            return response, next((event.get("id") for event in events if event.get("type") == "session"), None), usage
    raise RuntimeError(f"{agent} did not produce a completed turn.")

def preflight(agent, models, project):
    if agent == "codex":
        def encode(*messages):
            return "".join(json.dumps(message) + "\n" for message in messages).encode()

        payload = encode({"id": 1, "method": "initialize",
                          "params": {"clientInfo": {"name": "i02-harness", "version": "1"}}})
        buffer = bytearray()

        def exchange(chunk):
            buffer.extend(chunk)
            reply = b""
            while b"\n" in buffer:
                line, _, rest = buffer.partition(b"\n")
                buffer[:] = rest
                if not line.strip():
                    continue
                frame = json.loads(line)
                if frame.get("id") == 1:
                    if frame.get("error"):
                        raise ValueError("Codex app-server initialization failed.")
                    reply = encode({"method": "initialized"},
                                   {"id": 2, "method": "model/list", "params": {"includeHidden": True}})
                if frame.get("id") == 2:
                    return True, b""
            return False, reply

        response = run_phase(agent, ["app-server", "--listen", "stdio://"], project,
                             payload, timeout=20, exchange=exchange)
        events = [json.loads(line) for line in response["output"].splitlines() if line.strip()]
        rows = next((event.get("result", {}).get("data", []) for event in events if event.get("id") == 2), [])
        available = {row["model"] for row in rows}
    elif agent == "opencode":
        response = run_phase(agent, ["models", "--standalone"], project, timeout=20)
        available = set(response["output"].split())
    else:
        response = run_phase(agent, ["models", "--json", "--no-extensions"], project, timeout=20)
        rows = json.loads(response["output"]).get("models", [])
        available = {f"{row['provider']}/{row['id']}" for row in rows}
    if not available or (agent != "codex" and response["code"]):
        raise ValueError(f"The {agent} model catalog is unavailable.")
    for role, profile in models.items():
        if profile["model"] not in available:
            raise ValueError(f"{agent} does not list {profile['model']}. Configure models.{agent}.{role}.model.")
