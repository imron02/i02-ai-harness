import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

from .project import SCRIPTS, load_project_config, read_json, resolve_profiles

NODE_CHECKS = ("lint", "typecheck", "test", "build")
COMPOSER_CHECKS = ("lint", "typecheck", "test", "analyse", "analyze", "format:check")
PACKAGE_MANAGERS = {
    "pnpm": ("pnpm-lock.yaml",),
    "yarn": ("yarn.lock",),
    "npm": ("package-lock.json", "npm-shrinkwrap.json"),
    "bun": ("bun.lock", "bun.lockb"),
}


def package_manager(project, declared):
    if declared:
        name = declared.split("@")[0] if isinstance(declared, str) else None
        return name if name in PACKAGE_MANAGERS else None
    return next((name for name, locks in PACKAGE_MANAGERS.items()
                 if any((project / lock).exists() for lock in locks)), None)


def validate(project, preflight=False, log=None, frozen=None):
    project = Path(project).resolve()
    log = log or print
    checks = []
    optional, required, profiles = [], [], []

    def record(name, status, detail=None, exit_code=...):
        check = {"name": name, "status": status,
                 "required": name in required or (status != "skip" and name not in optional)}
        if detail is not None:
            check["detail"] = detail
        if exit_code is not ...:
            check["exitCode"] = exit_code
        checks.append(check)
        log(f"{status.upper()}: {name}" + (f" ({detail})" if detail else ""))

    def run(name, command, *args):
        log("RUN: " + " ".join((command, *args)))
        if preflight:
            if shutil.which(command):
                record(name, "pass")
            else:
                record(name, "blocked", f"install {command} and add it to PATH")
            return
        env = {**os.environ, "APP_ENV": "testing"} if name == "laravel:test" else None
        try:
            result = subprocess.run([command, *args], cwd=project, env=env,
                                    stdin=subprocess.DEVNULL, stdout=sys.stderr, stderr=sys.stderr)
        except OSError as error:
            record(name, "blocked", str(error), None)
            return
        if result.returncode < 0:
            record(name, "blocked", f"terminated by {signal.Signals(-result.returncode).name}", None)
        elif result.returncode:
            record(name, "fail", f"exit {result.returncode}", result.returncode)
        else:
            record(name, "pass", exit_code=0)

    def missing(name):
        record(name, "blocked" if name in required else "skip", "script is not defined")

    try:
        config = load_project_config(project, required=False) or {}
        if frozen is None and os.environ.get("I02_RUN_GATES"):
            frozen = json.loads(os.environ["I02_RUN_GATES"])
        gates = frozen if frozen is not None else config.get("gates") or {}
        lists = gates.get("optional", []), gates.get("required", [])
        if any(not isinstance(items, list) or any(not isinstance(item, str) for item in items)
               for items in lists) or set(lists[0]).intersection(lists[1]):
            raise ValueError("Invalid gates.required or gates.optional configuration.")
        optional, required = lists
        profiles = (frozen or {}).get("profiles", config.get("profiles"))
        if profiles is None:
            profiles = [name for name, _ in resolve_profiles(project)]
        log("Stack profiles: " + ", ".join(profiles))
        catalog = read_json(SCRIPTS / "skills-catalog.json")
        manifests = {catalog["profiles"][name]["manifest"] for name in profiles}
        if "package.json" in manifests:
            package_manifest = read_json(project / "package.json", follow_link=True)
            manager = package_manager(project, package_manifest.get("packageManager"))
            expo_checks = ("expo:doctor", "expo:validate") if "expo" in profiles else ()
            for check in (*NODE_CHECKS, *expo_checks):
                name = "node:" + check
                if check not in (package_manifest.get("scripts") or {}):
                    missing(name)
                elif manager:
                    run(name, manager, "run", check)
                else:
                    record(name, "blocked", "set a supported packageManager or provide a lockfile")
        if "composer.json" in manifests:
            composer_manifest = read_json(project / "composer.json", follow_link=True)
            for check in COMPOSER_CHECKS:
                name = "laravel:" + check
                if check in (composer_manifest.get("scripts") or {}):
                    run(name, "composer", "run-script", check)
                elif check == "test" and (project / "artisan").is_file():
                    if (project / "vendor/autoload.php").is_file():
                        run(name, "php", "artisan", "test")
                    else:
                        record(name, "blocked", "vendor/autoload.php is missing")
                else:
                    missing(name)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
        record("configuration", "blocked", str(error))

    for name in required:
        if not any(check["name"] == name for check in checks):
            record(name, "blocked", "required gate is unavailable for this project")
    statuses = {check["status"] for check in checks if check["required"]}
    if not statuses.difference({"skip"}):
        record("validation", "blocked", "no checks ran as required gates")
        statuses.add("blocked")
    if "blocked" in statuses:
        status = "blocked"
    elif "fail" in statuses:
        status = "fail"
    else:
        status = "pass"
    log("Validation: " + status.upper())
    return {"status": status, "profiles": profiles or [], "checks": checks}


def main():
    args = sys.argv[1:]
    if any(item not in ("--json", "--preflight") for item in args):
        print("Usage: python3.15 scripts/validate.py [--json] [--preflight]", file=sys.stderr)
        return 1
    as_json = "--json" in args
    result = validate(Path.cwd(), "--preflight" in args,
                      log=(lambda line: print(line, file=sys.stderr)) if as_json else print)
    if as_json:
        print(json.dumps(result))
    return int(result["status"] != "pass")
