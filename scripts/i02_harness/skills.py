import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .project import read_json, write_json

RECEIPT = ".i02-harness.json"
RETIRED = {"bug-investigation", "code-review", "expo-guide", "feature-development",
           "laravel-guide", "nextjs-guide", "refactoring"}


def source_details(catalog, reference, name):
    source, _, directory = reference.partition("/")
    descriptor = catalog["sources"][source]
    relative = Path(descriptor["directory"]) / (directory or name)
    origin = f"{descriptor['repo']}@{descriptor['commit']}:{relative.as_posix()}"
    return source, descriptor, relative, origin


def _inventory(path):
    result = {}
    for file in Path(path).rglob("*"):
        if file == path / RECEIPT:
            continue
        if file.is_symlink() or not (file.is_file() or file.is_dir()):
            raise ValueError(f"Unsafe skill file: {file}")
        if file.is_file():
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            result[file.relative_to(path).as_posix()] = f"{file.stat().st_mode & 0o111}:{digest}"
    return result


def _restore_backup(target, destination, backup, receipt):
    if not (backup.exists() or backup.is_symlink()):
        return
    if backup.is_symlink() or read_json(backup / RECEIPT).get("files") != _inventory(backup):
        raise ValueError(f"Backup needs reconciliation: {backup}")
    if not destination.exists() and not destination.is_symlink():
        target.mkdir(exist_ok=True)
        backup.rename(destination)
    elif destination.is_symlink() or read_json(receipt).get("files") != _inventory(destination):
        raise ValueError(f"Backup and destination need reconciliation: {backup}, {destination}")
    else:
        shutil.rmtree(backup)


def _replace_package(target, staged, destination, backup, name):
    target.mkdir(exist_ok=True)
    if destination.exists():
        destination.rename(backup)
    try:
        staged.rename(destination)
    except OSError:
        if backup.exists():
            backup.rename(destination)
        raise
    if backup.exists():
        shutil.rmtree(backup)
    print(f"Installed: {destination}")


def _fetch_source(staging, source, descriptor, origin, mirror, git_env):
    checkout = staging / f"checkout-{source}"
    if not checkout.exists():
        remote = str((mirror / descriptor["repo"]).resolve()) if mirror else f"https://github.com/{descriptor['repo']}.git"
        checkout.mkdir()
        for args in (["init", "-q"], ["fetch", "-q", "--depth=1", "--no-tags", "--", remote, descriptor["commit"]],
                     ["checkout", "-q", "--detach", "FETCH_HEAD"]):
            result = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args],
                                    cwd=checkout, env=git_env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            if result.returncode:
                raise ValueError(f"Unable to fetch {origin}: {result.stderr.strip()}")
    return checkout


def _stage_package(staging, checkout, relative, descriptor, name, origin):
    skill = checkout / relative
    if not (skill / "SKILL.md").is_file():
        raise ValueError(f"Invalid skill package: {name}")
    _inventory(skill)
    if (skill / RECEIPT).exists():
        raise ValueError(f"Reserved filename: {skill / RECEIPT}")
    staged = staging / f"package-{name}"
    shutil.copytree(skill, staged)
    definition = staged / "SKILL.md"
    document = definition.read_text()
    header = re.match(r"^---\n(.*?)\n---(?:\n|$)", document, re.S)
    if not header or not re.search(rf"^name:[ \t]*['\"]?{re.escape(name)}['\"]?[ \t]*$", header[1], re.M):
        raise ValueError(f"Expected SKILL.md name {name}")
    if descriptor["repo"] == "addyosmani/agent-skills":
        # Bundle references linked from Addy's SKILL.md.
        def bundle(match):
            relative = match[1]
            upstream = checkout / "references" / relative
            if upstream.is_symlink() or not upstream.is_file():
                raise ValueError(f"Missing shared skill reference: {upstream}")
            target_file = staged / "references/upstream" / relative
            target_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(upstream, target_file)
            return f"references/upstream/{relative}"

        document = re.sub(r"\.\./\.\./references/([a-zA-Z0-9_/-]+\.md)", bundle, document)
        definition.write_text(document)
    for filename in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
        license_file = checkout / filename
        if not license_file.is_symlink() and license_file.is_file():
            shutil.copyfile(license_file, staged / ".i02-upstream-license")
            break
    write_json(staged / RECEIPT, {"origin": origin, "files": _inventory(staged)})
    return staged


def install(root, catalog, selected, action="install", dry_run=False, entries=None):
    root = Path(root)
    state = root / ".i02-harness"
    target = root / "skills"
    for directory in (root, state, target):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError(f"Unsafe directory: {directory}")
    manifest_path = state / "manifest.json"
    previous = read_json(manifest_path) if manifest_path.exists() else {"version": 1, "skills": []}
    if previous.get("version") != 1 or not isinstance(previous.get("skills"), list):
        raise ValueError(f"Invalid skill manifest: {manifest_path}")
    if action in ("update", "doctor") and not manifest_path.exists():
        raise ValueError(f"No skill manifest at {manifest_path}")
    # Do not inherit repository overrides from a parent Git hook or worktree command.
    git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        git_env.pop(name, None)
    mirror = Path(os.environ.get("I02_SKILL_MIRROR", "")) if os.environ.get("I02_SKILL_MIRROR") else None
    wanted = list(dict.fromkeys(selected if action == "install" else previous["skills"]))
    entries = catalog["general"] if entries is None else entries
    if action == "update":
        for name in wanted:
            if isinstance(name, str) and name in RETIRED and name not in entries:
                print(f"RETIRED: {name}")
        wanted = [name for name in wanted if not isinstance(name, str) or name not in RETIRED or name in entries]
    for name in wanted:
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9-]+", name) or name not in entries:
            raise ValueError(f"Unknown skill: {name}")
    if dry_run:
        for name in wanted:
            print(f"Would install: {name}")
        return True
    state.mkdir(parents=True, exist_ok=True)
    lock = state / "lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"Skill scope is locked: {lock}") from error
    staging = None
    try:
        staging = Path(tempfile.mkdtemp(prefix="stage-", dir=state))
        for name in wanted:
            source, descriptor, relative, origin = source_details(catalog, entries[name], name)
            destination = target / name
            receipt = destination / RECEIPT
            backup = state / f"backup-{name}"
            _restore_backup(target, destination, backup, receipt)
            if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
                raise ValueError(f"CONFLICT: {name}")
            if destination.exists():
                definition = destination / "SKILL.md"
                if definition.is_symlink() or not definition.is_file():
                    raise ValueError(f"CONFLICT: {name}")
                if not receipt.exists() and not receipt.is_symlink():
                    if not re.search(rf"^name:\s*{re.escape(name)}\s*$", definition.read_text(), re.M):
                        raise ValueError(f"CONFLICT: {name}")
                    print(f"EXISTING: {name}")
                    continue
                saved = read_json(receipt)
                if saved.get("files") != _inventory(destination):
                    raise ValueError(f"MODIFIED: {name}")
                if saved.get("origin") == origin:
                    print(f"OK: {name}")
                    continue
            checkout = _fetch_source(staging, source, descriptor, origin, mirror, git_env)
            staged = _stage_package(staging, checkout, relative, descriptor, name, origin)
            _replace_package(target, staged, destination, backup, name)
        write_json(manifest_path, {"version": 1, "skills": list(dict.fromkeys([*previous["skills"], *wanted]))})
        return True
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        lock.rmdir()


def update(root, catalog, entries):
    state = Path(root) / ".i02-harness" / "manifest.json"
    manifest = read_json(state)
    return install(root, catalog, manifest["skills"], action="update", entries=entries)
