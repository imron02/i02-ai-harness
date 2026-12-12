import os
import re
import subprocess
from tempfile import TemporaryDirectory

REGISTRATION = {
    "codex": r"^\[ok\] Global hook:",
    "opencode": r"^\[ok\] OpenCode: plugin installed\b",
    "omp": r"Global extension:.*\((?:up to date|installed)\)",
}


def integrate(agent, *, install=False, dry_run=False):
    def command(binary, args, env=None):
        return subprocess.run([binary, *args], env=env, text=True,
                              stdin=subprocess.DEVNULL, capture_output=True)

    version = command("rtk", ["--version"])
    if version.returncode:
        raise ValueError(version.stderr.strip() or "RTK version check failed.")
    flags = ["--agent", "omp"] if agent == "omp" else [f"--{agent}"]
    base = ["init", "--global", *flags]
    extra = [] if agent == "codex" else ["--no-patch", "--no-trust-filters"]
    if agent == "opencode":
        cli = command("opencode", ["--version"])
        match = re.search(r"^(?:opencode\s+)?v?(\d+)\.(\d+)\.(\d+)", cli.stdout, re.I | re.M)
        if cli.returncode or not match or tuple(map(int, match.groups())) < (1, 18, 29):
            raise ValueError("RTK plugin requires OpenCode 1.18.29 or newer.")
        if command("rtk", ["hook", "opencode", "--help"]).returncode:
            raise ValueError("Upgrade RTK to a version that supports rtk hook opencode.")

    def run(env):
        def initialize(preview):
            arguments = [*base, *extra, *(["--dry-run"] if preview else [])]
            result = command("rtk", arguments, env)
            if result.returncode:
                raise ValueError(result.stderr.strip() or "RTK initialization failed.")
            if agent != "opencode" and result.stdout:
                print(result.stdout.rstrip())

        if dry_run:
            initialize(True)
            return
        status = command("rtk", [*base, "--show"], env)
        if install and (agent == "opencode" or not re.search(REGISTRATION[agent], status.stdout, re.M)):
            initialize(True)
            initialize(False)
            status = command("rtk", [*base, "--show"], env)
        if status.returncode or not re.search(REGISTRATION[agent], status.stdout, re.M):
            raise ValueError(f"RTK: Global integration not registered for {agent}.")
        print(f"RTK: {version.stdout.strip()}. Global integration registered for {agent}.")

    if agent == "opencode" and install:
        with TemporaryDirectory(prefix="i02-rtk-") as scratch:
            run({**os.environ, "CLAUDE_CONFIG_DIR": scratch})
    else:
        run(None)
