import argparse
import os
from pathlib import Path
import sys

from i02_harness.project import AGENTS, SCRIPTS, read_json
from i02_harness.rtk import integrate
from i02_harness.skills import install


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", choices=AGENTS)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--all", action="store_true")
    selection.add_argument("--skill", action="append")
    parser.add_argument("--skip-rtk", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args()
    try:
        agent = options.agent
        if not agent:
            if not sys.stdin.isatty():
                raise ValueError("Interactive input is unavailable. Choose an agent with --agent.")
            agent = input("Agent (opencode, omp, codex): ").strip()
            if agent not in AGENTS:
                raise ValueError("Choose a listed agent.")
        catalog = read_json(SCRIPTS / "skills-catalog.json")
        entries = catalog["general"]
        root = Path(os.environ.get("I02_AGENTS_DIR", Path.home() / ".agents"))
        selected = options.skill or list(entries)
        if not install(root, catalog, selected, dry_run=options.dry_run, entries=entries):
            return 1
        if not options.skip_rtk:
            integrate(agent, install=True, dry_run=options.dry_run)
        return 0
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
