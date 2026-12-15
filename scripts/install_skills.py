"""Install the pinned skills catalog into a shared agent skills directory."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from skill_prompts import _checkbox, _is_terminal, _radio

CATALOG = Path(__file__).resolve().with_name("skills-catalog.json")
CHECKOUT = CATALOG.parent.parent
RECEIPT = ".i02-harness.json"
HARNESS_CONFIG = {
    "models": {
        "developer-1": "gpt-6-luna",
        "developer-2": "gpt-6.2-sol",
        "developer-3": "gpt-6-luna",
        "devqa-1": "gpt-6.2-sol",
        "devqa-2": "gpt-6-luna",
        "devqa-3": "gpt-6-luna",
    }
}


def read_json(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular JSON file: {path}")
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


def catalog_entries(catalog):
    groups = [catalog["general"]]
    for profile in catalog["profiles"].values():
        groups.extend((profile["skills"], profile.get("optional", {})))
    entries = {}
    for group in groups:
        for name, reference in group.items():
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
                raise ValueError(f"Invalid skill name: {name}")
            if name in entries and entries[name] != reference:
                raise ValueError(f"Conflicting catalog entries: {name}")
            entries[name] = reference
    return entries


def _detect_profile(catalog, project):
    for name, profile in catalog["profiles"].items():
        if "manifest" not in profile or "dependency" not in profile:
            continue
        manifest = project / profile["manifest"]
        if manifest.is_symlink() or not manifest.is_file():
            continue
        try:
            data = read_json(manifest)
        except (OSError, ValueError):
            continue
        section_names = ("require", "require-dev") if manifest.name == "composer.json" else (
            "dependencies", "devDependencies"
        )
        if any(
            isinstance(data.get(section), dict) and profile["dependency"] in data[section]
            for section in section_names
        ):
            return name
    return None


def select_entries(catalog, global_scope, project):
    catalog_entries(catalog)
    if global_scope:
        general = catalog["general"]
        if not _is_terminal():
            choice = _radio("Global install: choose skill set", ["Install all general skills", "Choose skills"])
            if choice == "Install all general skills":
                return general
        names = _checkbox("Select skills to install", list(general))
        return {name: general[name] for name in names}

    profiles = catalog["profiles"]
    detected = _detect_profile(catalog, project)
    confirmed_detection = False
    if detected:
        if _is_terminal():
            confirmed_detection = _radio(f"Detected {detected} framework. Is this correct?", ["Yes", "No"]) == "Yes"
        else:
            print(f"Detected {detected} framework. Is this correct? [Y/n]:")
            answer = input().strip().lower()
            confirmed_detection = answer in ("", "y", "yes")
        selected = detected if confirmed_detection else None
    else:
        print("No supported framework detected.")
        selected = None
    if selected is None:
        selected = _radio("Choose framework profile", list(profiles))
    entries = profiles[selected]["skills"]
    if confirmed_detection:
        if _is_terminal():
            add_harness = _radio("Also install Harness?", ["No", "Yes"]) == "Yes"
        else:
            print("Also install Harness? [y/N]:")
            add_harness = input().strip().lower() in ("y", "yes")
        if add_harness:
            entries = {**entries, **profiles["harness"]["skills"]}
    return entries


def source_details(catalog, reference, name):
    source, _, directory = reference.partition("/")
    descriptor = catalog["sources"][source]
    relative = Path(descriptor["directory"]) / (directory or name)
    if descriptor.get("local"):
        files = json.dumps(_inventory(CHECKOUT / relative), sort_keys=True)
        digest = hashlib.sha256(files.encode("utf-8")).hexdigest()
        return source, descriptor, relative, f"local@{digest}:{relative.as_posix()}"
    origin = f"{descriptor['repo']}@{descriptor['commit']}:{relative.as_posix()}"
    if descriptor["repo"] == "laravel/boost":
        origin += "#standalone-markdown"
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


def _existing_skill(target, state, name):
    destination = target / name
    _restore_backup(target, destination, state / f"backup-{name}", destination / RECEIPT)
    if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        raise ValueError(f"CONFLICT: {name}")
    if destination.exists():
        definition = destination / "SKILL.md"
        if definition.is_symlink() or not definition.is_file():
            raise ValueError(f"CONFLICT: {name}")
        return True
    return False


def _replace_package(target, staged, destination, backup):
    target.mkdir(exist_ok=True)
    original_receipt = None
    replacing = destination.exists()
    if replacing:
        receipt = destination / RECEIPT
        if receipt.is_symlink():
            raise ValueError(f"Unsafe skill file: {receipt}")
        if receipt.exists():
            original_receipt = receipt.read_bytes()
        inventory = _inventory(destination)
        try:
            origin = read_json(receipt).get("origin", "replacement-backup")
        except ValueError:
            origin = "replacement-backup"
        metadata = json.dumps({"origin": origin, "files": inventory}, indent=2) + "\n"
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination, prefix=f".{RECEIPT}.", delete=False
        ) as receipt_file:
            receipt_temp = Path(receipt_file.name)
            receipt_file.write(metadata)
        try:
            receipt_temp.replace(receipt)
        finally:
            receipt_temp.unlink(missing_ok=True)
        destination.rename(backup)
    try:
        staged.rename(destination)
    except OSError:
        if backup.exists():
            backup.rename(destination)
            restored_receipt = destination / RECEIPT
            if original_receipt is None:
                restored_receipt.unlink(missing_ok=True)
            else:
                restored_receipt.write_bytes(original_receipt)
        raise
    if backup.exists():
        shutil.rmtree(backup)
    print(f"Installed: {destination}")


def _confirm_replace(name):
    if _is_terminal():
        return _radio(f"Replace {name}? Local changes will be overwritten.", ["Keep", "Replace"]) == "Replace"
    print(f"Skill exists: {name}. Replace? [y/N]")
    return input().strip().lower() in ("y", "yes")


def _replacement_policy(names):
    options = ["Keep all existing skills", "Review individually", "Replace all existing skills"]
    choice = _radio(
        f"{len(names)} selected skills already exist. Replacement overwrites local changes.",
        options, default=0,
    )
    return {options[0]: "keep", options[1]: "review", options[2]: "replace"}[choice]


def _fetch_source(staging, source, descriptor, origin, mirror, git_env):
    if descriptor.get("local"):
        return CHECKOUT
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


def _prepare_boost_markdown(package):
    """Convert Boost's documentation templates without executing project PHP."""
    for template in sorted(package.rglob("*.blade.php")):
        document = template.read_text(encoding="utf-8")
        document = re.sub(r"^@php[ \t]*\n.*?^@endphp[ \t]*\n", "", document, flags=re.M | re.S)
        document = re.sub(
            r'^@boostsnippet\("[^"\n]*",\s*"([^"\n]*)"\)[ \t]*\n(.*?)^@endboostsnippet[ \t]*$',
            lambda match: f"```{match[1]}\n{match[2]}```", document, flags=re.M | re.S,
        )
        document = re.sub(r"^@(?:end)?verbatim[ \t]*\n", "", document, flags=re.M)
        document = re.sub(r"(?<!@)\{\{\s*\$assist->(artisan|composer)Command\('([^'\n]*)'\)\s*\}\}",
                          lambda match: f"{'php artisan' if match[1] == 'artisan' else 'composer'} {match[2]}",
                          document)
        if template.name == "SKILL.blade.php":
            note = ("\n> This shared copy uses Laravel Boost's generic examples. Check the active "
                    "project's versions, paths, and tooling before following examples. Where Blade "
                    "conditions appear, follow only the applicable branch.\n")
            document = re.sub(r"\A(---\n.*?\n---\n)", lambda match: match[1] + note,
                              document, count=1, flags=re.S)
        markdown = template.with_name(template.name.removesuffix(".blade.php") + ".md")
        if markdown.exists():
            raise ValueError(f"Conflicting Boost document: {markdown}")
        markdown.write_text(document, encoding="utf-8")
        template.unlink()


def _stage_package(staging, checkout, relative, descriptor, name, origin):
    skill = checkout / relative
    repo = descriptor.get("repo")
    boost = repo == "laravel/boost"
    if not (skill / "SKILL.md").is_file() and not (boost and (skill / "SKILL.blade.php").is_file()):
        raise ValueError(f"Invalid skill package: {name}")
    _inventory(skill)
    if (skill / RECEIPT).exists():
        raise ValueError(f"Reserved filename: {skill / RECEIPT}")
    staged = staging / f"package-{name}"
    shutil.copytree(skill, staged)
    if boost:
        _prepare_boost_markdown(staged)
    definition = staged / "SKILL.md"
    document = definition.read_text()
    header = re.match(r"^---\n(.*?)\n---(?:\n|$)", document, re.S)
    if not header or not re.search(rf"^name:[ \t]*['\"]?{re.escape(name)}['\"]?[ \t]*$", header[1], re.M):
        raise ValueError(f"Expected SKILL.md name {name}")
    if repo == "addyosmani/agent-skills":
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
    receipt = {"origin": origin, "files": _inventory(staged)}
    (staged / RECEIPT).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return staged


def install(root, catalog, entries=None, dry_run=False):
    entries = catalog_entries(catalog) if entries is None else entries
    state = root / ".i02-harness"
    target = root / "skills"
    for directory in (root, state, target):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError(f"Unsafe directory: {directory}")
    if dry_run:
        for name in entries:
            print(f"Would install: {target / name}")
        return

    # Do not inherit repository overrides from a parent Git hook or worktree command.
    git_env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        git_env.pop(name, None)
    mirror = Path(os.environ.get("I02_SKILL_MIRROR", "")) if os.environ.get("I02_SKILL_MIRROR") else None
    state.mkdir(parents=True, exist_ok=True)
    lock = state / "lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"Skill scope is locked: {lock}") from error
    staging = None
    try:
        decisions = {}
        if _is_terminal():
            existing = []
            for name in entries:
                if _existing_skill(target, state, name):
                    existing.append(name)
            if existing:
                policy = _replacement_policy(existing)
                decisions = {name: policy == "replace" or (policy == "review" and _confirm_replace(name))
                             for name in existing}
        staging = Path(tempfile.mkdtemp(prefix="stage-", dir=state))
        for name, reference in entries.items():
            source, descriptor, relative, origin = source_details(catalog, reference, name)
            destination = target / name
            backup = state / f"backup-{name}"
            if _existing_skill(target, state, name):
                if not (decisions[name] if name in decisions else _confirm_replace(name)):
                    print(f"Kept: {name}")
                    continue
            checkout = _fetch_source(staging, source, descriptor, origin, mirror, git_env)
            staged = _stage_package(staging, checkout, relative, descriptor, name, origin)
            _replace_package(target, staged, destination, backup)
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        lock.rmdir()


def _seed_harness_config(project, dry_run):
    directory = project / ".harness"
    if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
        raise ValueError(f"Unsafe directory: {directory}")
    config = directory / "config.json"
    if config.exists() or config.is_symlink():
        return
    if dry_run:
        print(f"Would create: {config}")
        return

    directory.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="config-", dir=directory) as staging:
        staged = Path(staging) / config.name
        staged.write_text(json.dumps(HARNESS_CONFIG, indent=2) + "\n", encoding="utf-8")
        # Publish the complete file without replacing a config created in the meantime.
        try:
            os.link(staged, config)
        except FileExistsError:
            return
    print(f"Created: {config}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--global", dest="global_scope", action="store_true", help="Install into ~/.agents/skills")
    scope.add_argument("--project", type=Path, metavar="PATH",
                       help="Install into PATH/.agents/skills")
    parser.add_argument("--dry-run", action="store_true", help="List destinations without installing")
    options = parser.parse_args(argv)

    try:
        base = options.project if options.project is not None else Path.home()
        base = base.expanduser().resolve()
        if not base.is_dir():
            raise ValueError(f"Expected an existing directory: {base}")
        catalog = read_json(CATALOG)
        entries = select_entries(catalog, options.global_scope, base)
        if not entries:
            print("No skills selected. Installation cancelled.")
            return 0
        install(base / ".agents", catalog, entries=entries, dry_run=options.dry_run)
        if options.project is not None:
            _seed_harness_config(base, options.dry_run)
    except (OSError, ValueError, KeyError, EOFError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInstallation cancelled.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
