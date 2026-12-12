"""Profile detection smoke test. Run with python3.15 tests/profiles.py."""
import json
from pathlib import Path
import tempfile
import sys
from install import ROOT, mirror_catalog
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from i02_harness.project import resolve_profiles

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    (root / "package.json").write_text(json.dumps({"dependencies": {"next": "*"}}))
    assert [name for name, _ in resolve_profiles(root)] == ["nextjs"]
print("PASS: Python profile detection")

import os
import shutil
import subprocess


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    checkout = root / "harness"
    for directory in ("scripts", "core", "templates"):
        shutil.copytree(ROOT / directory, checkout / directory,
                        ignore=shutil.ignore_patterns("__pycache__"))
    mirrors = root / "mirrors"
    mirror_catalog(checkout, mirrors)
    binaries = root / "bin"
    binaries.mkdir()
    for agent in ("opencode", "omp", "codex"):
        executable = binaries / agent
        executable.write_text("#!/usr/bin/env python3.15\nprint('opencode v2.4.5')\n")
        executable.chmod(0o755)
    rtk = binaries / "rtk"
    rtk.write_text("""#!/usr/bin/env python3.15
import os
import sys
from pathlib import Path
args = sys.argv[1:]
if args == ["--version"]:
    print("rtk test")
elif args[:2] != ["hook", "opencode"]:
    agent = "omp" if "omp" in args else "opencode" if "--opencode" in args else "codex"
    marker = Path(os.environ["I02_TEST_RTK_LOG"]) / agent
    if "--show" in args:
        if marker.exists():
            print({"omp": "Global extension: test (up to date)", "codex": "[ok] Global hook: test",
                   "opencode": "[ok] OpenCode: plugin installed"}[agent])
    elif "--dry-run" not in args:
        marker.write_text(os.environ.get("CLAUDE_CONFIG_DIR", "") if agent == "opencode" else "")
""")
    rtk.chmod(0o755)
    agents = root / "global"
    registrations = root / "registrations"
    registrations.mkdir()
    env = {**os.environ, "I02_AGENTS_DIR": str(agents), "I02_SKILL_MIRROR": str(mirrors),
           "I02_TEST_RTK_LOG": str(registrations), "I02_HARNESS_CONFIG": str(root / "global.json"),
           "PATH": f"{binaries}:{os.environ['PATH']}"}

    def run(script, *args, code=0, custom_env=None):
        result = subprocess.run([sys.executable, str(checkout / "scripts" / script), *args],
                                env=env if custom_env is None else custom_env, text=True,
                                stdin=subprocess.DEVNULL, capture_output=True)
        assert result.returncode == code, result.stdout + result.stderr
        return result.stdout + result.stderr

    run("install.py", "--agent", "codex", "--all", "--skill", "caveman", code=2)
    run("install.py", "--agent", "codex", "--skill", "expo-overview", code=1)
    for agent in ("codex", "opencode", "omp"):
        run("install.py", "--agent", agent, "--all")
        run("doctor.py", "--global", "--agent", agent)
        assert (registrations / agent).exists()
    assert not Path((registrations / "opencode").read_text()).exists()
    shared = agents / "skills/planning-and-task-breakdown"
    assert (shared / "references/upstream/definition-of-done.md").is_file()
    assert "references/upstream/definition-of-done.md" in (shared / "SKILL.md").read_text()

    projects = {}
    for name in ("laravel", "next", "mobile", "mixed", "unknown", "selected", "retry", "legacy"):
        projects[name] = root / name
        projects[name].mkdir()
    for name, dependencies in {"next": {"next": "*"}, "mobile": {"expo": "*"},
                               "mixed": {"expo": "*", "next": "*"}, "selected": {"expo": "*"},
                               "unknown": {"react-native": "*"}}.items():
        (projects[name] / "package.json").write_text(json.dumps({"dependencies": dependencies}))
    for name in ("laravel", "mixed"):
        (projects[name] / "composer.json").write_text('{"require":{"laravel/framework":"*"}}')
    for agent in ("codex", "opencode", "omp"):
        for name, heading, skill in (("laravel", "Laravel", "laravel-best-practices"),
                                      ("next", "Next.js", "next-dev-loop"), ("mobile", "Expo", "expo-overview")):
            project = projects[name]
            run("setup_project.py", str(project), "--agent", agent, "--all")
            run("doctor.py", "--project", str(project), "--agent", agent)
            assert f"## {heading}\n" in (project / "AGENTS.md").read_text()
            assert (project / ".agents/skills" / skill / "SKILL.md").exists()

    selected = projects["selected"]
    for skill in ("next-dev-loop", "caveman", "expo-guide"):
        run("setup_project.py", str(selected), "--agent", "codex", "--skill", skill, code=1)
    assert not (selected / ".agents").exists()
    run("setup_project.py", str(selected), "--agent", "codex", "--skill", "expo-router")
    assert not (selected / ".agents/skills/expo-overview").exists()
    instructions = (selected / "AGENTS.md").read_text()
    run("install_skills.py", "--project", str(selected), "--agent", "codex", "--stack", "expo")
    assert (selected / ".agents/skills/eas-workflows/SKILL.md").exists()
    assert instructions == (selected / "AGENTS.md").read_text()

    mixed = projects["mixed"]
    run("setup_project.py", str(mixed), "--agent", "codex", "--all")
    headings = (mixed / "AGENTS.md").read_text()
    assert headings.index("## Laravel") < headings.index("## Next.js") < headings.index("## Expo")
    unknown = projects["unknown"]
    run("setup_project.py", str(unknown), "--agent", "codex", "--all", code=1)
    output = run("setup_project.py", str(unknown), "--agent", "omp", "--stack", "expo",
                 "--stack", "laravel", "--stack", "expo", "--all", "--dry-run")
    assert "Stack profiles: laravel, expo" in output and not (unknown / ".agents").exists()

    retry = projects["retry"]
    run("setup_project.py", str(retry), "--agent", "codex", "--stack", "nextjs", "--all", code=1,
        custom_env={**env, "I02_SKILL_MIRROR": str(root / "invalid-mirror")})
    assert not (retry / ".agents/.i02-harness/manifest.json").exists()
    assert not (retry / ".agents/.i02-harness/lock").exists()
    assert not (retry / ".harness").exists()
    assert not (retry / "AGENTS.md").exists()

    legacy = projects["legacy"]
    run("install_skills.py", "--project", str(legacy), "--agent", "codex", "--skill", "expo-router")
    manifest = legacy / ".agents/.i02-harness/manifest.json"
    manifest.write_text('{"version":1,"skills":["expo-guide","expo-router","refactoring"]}')
    for script in ("doctor.py", "update.py"):
        output = run(script, "--project", str(legacy), "--agent", "codex")
        assert "RETIRED: expo-guide" in output and "RETIRED: refactoring" in output and "OK: expo-router" in output

    repo = mirrors / "vercel/next.js"
    git = ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com",
           "-c", "commit.gpgSign=false"]
    (repo / "skills/next-dev-loop/references/notes.md").write_text("Revised upstream reference\n")
    subprocess.run([*git, "commit", "-qam", "update"], check=True)
    catalog = checkout / "scripts/skills-catalog.json"
    data = json.loads(catalog.read_text())
    data["sources"]["nextjs"]["commit"] = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    catalog.write_text(json.dumps(data))
    next_project = projects["next"]
    assert "UPDATE AVAILABLE: next-dev-loop" in run("doctor.py", "--project", str(next_project), "--agent", "codex", code=1)
    run("update.py", "--project", str(next_project), "--agent", "opencode")
    notes = next_project / ".agents/skills/next-dev-loop/references/notes.md"
    assert notes.read_text() == "Revised upstream reference\n"
    notes.write_text("Local edit\n")
    run("update.py", "--project", str(next_project), "--agent", "omp", code=1)
    assert notes.read_text() == "Local edit\n"

    mobile = projects["mobile"]
    state = mobile / ".agents/.i02-harness"
    restored = mobile / ".agents/skills/expo-overview"
    backup = state / "backup-expo-overview"
    restored.rename(backup)
    run("doctor.py", "--project", str(mobile), "--agent", "opencode", code=1)
    run("update.py", "--project", str(mobile), "--agent", "codex")
    assert restored.is_dir() and not backup.exists()
    (state / "lock").mkdir()
    assert "Skill scope is locked" in run("update.py", "--project", str(mobile), "--agent", "codex", code=1)

print("PASS: RTK, cross-agent profiles, updates, retired skills and interrupted recovery")
