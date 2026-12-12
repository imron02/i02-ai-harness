import argparse
import os
from pathlib import Path
import shutil
import sys

from .project import AGENTS, SCRIPTS, read_json
from .rtk import integrate
from .skills import RECEIPT, RETIRED, _inventory, install, source_details


def main(action):
    parser = argparse.ArgumentParser(prog=f"{action}.py")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--global", action="store_true")
    scope.add_argument("--project", type=Path)
    parser.add_argument("--agent", required=True, choices=AGENTS)
    if action == "update":
        parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args()
    root = options.project / ".agents" if options.project else Path(
        os.environ.get("I02_AGENTS_DIR", Path.home() / ".agents"))
    catalog = read_json(SCRIPTS / "skills-catalog.json")
    entries = dict(catalog["general"])
    if options.project:
        for profile in catalog["profiles"].values():
            entries.update(profile["skills"])
            entries.update(profile.get("optional", {}))
    try:
        if action == "update":
            return int(not install(root, catalog, [], action="update", dry_run=options.dry_run, entries=entries))
        manifest = root / ".i02-harness/manifest.json"
        if not manifest.is_file():
            raise ValueError(f"No skill manifest at {manifest.parent}")
        healthy = True
        for name in read_json(manifest)["skills"]:
            if isinstance(name, str) and name in RETIRED and name not in entries:
                print(f"RETIRED: {name}")
                continue
            if not isinstance(name, str) or name not in entries:
                print(f"SOURCE REMOVED: {name}")
                healthy = False
                continue
            directory = root / "skills" / name
            receipt = directory / RECEIPT
            if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
                status = "CONFLICT"
            elif (manifest.parent / f"backup-{name}").exists():
                status = "INTERRUPTED UPDATE"
            elif not directory.exists():
                status = "MISSING"
            elif receipt.is_file():
                saved = read_json(receipt)
                _, _, _, origin = source_details(catalog, entries[name], name)
                if saved.get("files") != _inventory(directory):
                    status = "MODIFIED"
                else:
                    status = "OK" if saved.get("origin") == origin else "UPDATE AVAILABLE"
            else:
                status = "EXISTING" if (directory / "SKILL.md").is_file() else "CONFLICT"
            print(f"{status}: {name}")
            healthy &= status in ("OK", "EXISTING")
        agent = shutil.which(options.agent)
        print(f"Agent: {agent}" if agent else f"Agent not found on PATH: {options.agent}")
        integrate(options.agent)
        return int(not (healthy and agent))
    except (OSError, ValueError, KeyError) as error:
        print(error, file=sys.stderr)
        return 1
