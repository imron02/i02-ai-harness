"""Installer smoke test. Run with python3.15 tests/install.py."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
import json
import os
import shutil
import sys


def mirror_catalog(checkout, mirrors):
    path = checkout / "scripts/skills-catalog.json"
    catalog = json.loads(path.read_text())
    selections = [catalog["general"]]
    for profile in catalog["profiles"].values():
        selections.extend((profile["skills"], profile.get("optional", {})))
    for key, source in catalog["sources"].items():
        repo = mirrors / source["repo"]
        repo.mkdir(parents=True)
        git = ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com",
               "-c", "commit.gpgSign=false"]
        subprocess.run([*git, "init", "-q"], check=True)
        for selection in selections:
            for name, reference in selection.items():
                source_key, _, directory = reference.partition("/")
                if source_key == key:
                    skill = repo / source["directory"] / (directory or name)
                    skill.mkdir(parents=True, exist_ok=True)
                    shared = "\nSee ../../references/definition-of-done.md.\n" if key == "addy" else ""
                    (skill / "SKILL.md").write_text(f"---\nname: {name}\n---\n# {name}\n{shared}")
                    (skill / "references").mkdir(exist_ok=True)
                    (skill / "references/notes.md").write_text(f"Notes for {name}.\n")
        if key == "addy":
            (repo / "references").mkdir()
            (repo / "references/definition-of-done.md").write_text("Definition of done.\n")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "fixtures"], check=True)
        source["commit"] = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    path.write_text(json.dumps(catalog))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        for args in (["--help"], ["setup", "--project", temp, "--stack", "nextjs", "--agent", "codex"]):
            result = subprocess.run([str(ROOT / "harness"), *args], capture_output=True, text=True)
            assert result.returncode == 0, result.stderr
        assert (Path(temp) / ".harness/config.json").exists()
    print("PASS: Python launcher and project setup")

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        checkout = root / "harness"
        for directory in ("scripts", "templates", "core"):
            shutil.copytree(ROOT / directory, checkout / directory,
                            ignore=shutil.ignore_patterns("__pycache__"))
        mirror_catalog(checkout, root / "mirrors")
        agents = root / "global" / ".agents"
        project = root / "project"
        project.mkdir()
        (project / "package.json").write_text('{"dependencies":{"expo":"*"}}')
        fake_bin = root / "bin"
        fake_bin.mkdir()
        fake_agent = fake_bin / "omp"
        fake_agent.write_text("#!/usr/bin/env python3.15\n")
        fake_agent.chmod(0o755)
        fake_rtk = fake_bin / "rtk"
        fake_rtk.write_text("#!/usr/bin/env python3.15\nimport sys\n"
                            "print('rtk test' if '--version' in sys.argv else 'Global extension: test (up to date)')\n")
        fake_rtk.chmod(0o755)
        env = {**os.environ, "I02_AGENTS_DIR": str(agents), "I02_SKILL_MIRROR": str(root / "mirrors"),
               "I02_HARNESS_CONFIG": str(root / "global.json"), "PATH": f"{fake_bin}:{os.environ['PATH']}"}

        def run(script, *args, code=0):
            result = subprocess.run([sys.executable, str(checkout / "scripts" / script), *args, "--agent", "omp"],
                                    env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            assert result.returncode == code, result.stdout + result.stderr
            return result.stdout + result.stderr

        run("install_skills.py", "--global", "--skill", "feature-development", code=1)
        run("install_skills.py", "--global", "--skill", "incremental-implementation")
        assert (agents / "skills/incremental-implementation/SKILL.md").is_file()
        assert not (agents / "skills/spec-driven-development").exists()
        run("install_skills.py", "--global", "--all")
        assert (agents / "skills/spec-driven-development/SKILL.md").is_file()
        assert not (agents / "skills/expo-animation").exists()
        run("setup_project.py", str(project), "--all")
        instructions = project / "AGENTS.md"
        assert "## Expo\n" in instructions.read_text()
        assert not (project / ".agents/skills/expo-guide").exists()
        assert not (project / ".agents/skills/react-native-guide").exists()
        animation = project / ".agents/skills/expo-animation/SKILL.md"
        assert animation.is_file()
        instructions.write_text("custom instructions\n")
        run("setup_project.py", str(project), "--all")
        assert instructions.read_text() == "custom instructions\n"
        run("install_skills.py", "--project", str(project), "--all")
        run("update.py", "--project", str(project))
        run("doctor.py", "--project", str(project))
        run("setup_project.py", str(project), "--stack", "unknown", code=1)
        run("install_skills.py", "--global", code=1)
        animation.write_text(animation.read_text() + "local edit\n")
        run("update.py", "--project", str(project), code=1)
        run("doctor.py", "--project", str(project), code=1)
        assert "local edit" in animation.read_text()
        linked = root / "linked"
        (linked / ".agents").mkdir(parents=True)
        outside = root / "outside"
        outside.mkdir()
        (linked / ".agents/skills").symlink_to(outside)
        assert "Unsafe directory" in run("install_skills.py", "--project", str(linked), "--stack", "expo", code=1)
        assert not list(outside.iterdir())

    print("PASS: cross-agent project skills, updates, conflicts and symlinks")
