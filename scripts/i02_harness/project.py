import json
import os
import re
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
AGENTS = ["opencode", "omp", "codex"]


def read_json(path, follow_link=False):
    path = Path(path)
    try:
        if not follow_link and (path.is_symlink() or not path.is_file()):
            raise ValueError("expected a regular file")
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(value, dict):
            raise ValueError("expected a JSON object")
        return value
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot read {path}: {error}") from error


def write_atomic(path, content):
    path = Path(path)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Unsafe file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".stage-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def write_json(path, value):
    write_atomic(path, json.dumps(value, indent=2) + "\n")


def load_project_config(project, required=True):
    directory = Path(project) / ".harness"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError(f"Unsafe directory: {directory}")
    path = directory / "config.json"
    if not path.exists() and not path.is_symlink() and not required:
        return None
    if not path.exists() and not path.is_symlink():
        raise ValueError("Project is not initialized. Run harness init first.")
    config = read_json(path)
    profiles = config.get("profiles")
    catalog = read_json(SCRIPTS / "skills-catalog.json")
    if config.get("version") not in (1, 2) or not isinstance(profiles, list) or not profiles or any(not isinstance(p, str) or p not in catalog["profiles"] for p in profiles):
        raise ValueError(f"Invalid project configuration: {path}")
    if ("agent" in config and config["agent"] not in AGENTS) or not isinstance(config.get("skills"), list) or any(
        not isinstance(item, str) or not re.fullmatch(r"[a-z0-9-]+", item) for item in config["skills"]
    ):
        raise ValueError(f"Invalid project configuration: {path}")
    return config


def resolve_profiles(project, stacks=()):
    catalog = read_json(SCRIPTS / "skills-catalog.json")
    profiles = catalog["profiles"]
    if stacks:
        unknown = set(stacks) - profiles.keys()
        if unknown:
            raise ValueError("Unknown stack: " + ", ".join(sorted(unknown)))
        return [(name, profiles[name]) for name in profiles if name in stacks]
    project = Path(project)
    result = []
    for name, profile in profiles.items():
        manifest = project / profile["manifest"]
        names = set()
        if manifest.exists():
            data = read_json(manifest, follow_link=True)
            sections = ("require", "require-dev") if name == "laravel" else ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
            for section in sections:
                if section in data:
                    entries = data[section]
                    if not isinstance(entries, dict):
                        raise ValueError(f"Expected an object for {section} in {manifest}")
                    names.update(entries)
        indicators = {"expo": ("app.config.js", "app.config.ts", "app.config.mjs"), "nextjs": ("next.config.js", "next.config.mjs", "next.config.ts", "next.config.cjs"), "laravel": ("artisan",)}
        if profile["dependency"] in names or any((project / item).is_file() for item in indicators[name]):
            result.append((name, profile))
    if not result:
        raise ValueError("No supported framework detected. Choose --stack with one of: " + ", ".join(profiles) + ".")
    return result


def find_project(start):
    proposed = None
    for directory in (start, *start.parents):
        config = directory / ".harness/config.json"
        if config.exists() or config.is_symlink():
            return directory
        if proposed is None:
            try:
                resolve_profiles(directory)
                proposed = directory
            except ValueError as error:
                if not str(error).startswith("No supported framework"):
                    raise
    return proposed or start
