import os
import re
from pathlib import Path
from .project import AGENTS, read_json

HOME = Path.home()

def config_path():
    return Path(os.environ.get("I02_HARNESS_CONFIG", Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "i02-harness/config.json"))

def validate_models(config, source):
    models = config.get("models", {})
    if not isinstance(models, dict):
        raise ValueError(f"{source}: models must be an object.")
    for agent, profile in models.items():
        if agent not in AGENTS or not isinstance(profile, dict):
            raise ValueError(f"{source}: invalid model profile for {agent}.")
        option = "variant" if agent == "opencode" else "effort"
        model_pattern = r"[a-z0-9][a-z0-9._-]*"
        if agent != "codex":
            model_pattern += r"/[a-z0-9][a-z0-9._:/-]*"
        for role, entry in profile.items():
            location = f"{source}: models.{agent}.{role}"
            if (role not in ("reasoning", "execution") or not isinstance(entry, dict)
                    or not isinstance(entry.get("model"), str)
                    or not re.fullmatch(model_pattern, entry["model"], re.I)
                    or entry.keys() - {"model", option}):
                raise ValueError(f"{location} requires an exact model ID and may specify {option}.")
            if option in entry and (not isinstance(entry[option], str)
                                    or not re.fullmatch(r"[a-z][a-z0-9_-]*", entry[option], re.I)):
                raise ValueError(f"{location}.{option} is invalid.")


def load_global():
    path = config_path()
    config = read_json(path) if path.exists() else {}
    validate_models(config, path)
    if "agent" in config and config["agent"] not in AGENTS:
        raise ValueError(f"{path}: invalid default agent.")
    return config


def resolve(agent, project):
    validate_models(project, ".harness/config.json")
    defaults = {"codex": {"reasoning": {"model": "gpt-6.2-sol", "effort": "medium"},
                          "execution": {"model": "gpt-6-luna", "effort": "medium"}}}
    global_config = load_global()
    profile = {**defaults.get(agent, {}), **global_config.get("models", {}).get(agent, {}),
               **project.get("models", {}).get(agent, {})}
    for role in ("reasoning", "execution"):
        if role not in profile:
            raise ValueError(f"Configure models.{agent}.{role} in .harness/config.json or {config_path()}.")
    return profile
