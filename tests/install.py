"""Installer smoke test. Run with python3 tests/install.py."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def mirror_catalog(checkout, mirrors):
    path = checkout / "scripts/skills-catalog.json"
    catalog = json.loads(path.read_text())
    selections = [catalog["general"]]
    for profile in catalog["profiles"].values():
        selections.extend((profile["skills"], profile.get("optional", {})))
    for key, source in catalog["sources"].items():
        repo = mirrors / source["repo"]
        repo.mkdir(parents=True, exist_ok=True)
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
                    filename = "SKILL.md"
                    if key.startswith("laravel"):
                        filename = "SKILL.blade.php"
                        shared = ('\n@boostsnippet("Example", "sh")\n'
                                  "{{ $assist->artisanCommand('test') }}\n@endboostsnippet\n")
                    (skill / filename).write_text(
                        f"---\nname: {name}\ndescription: Test fixture for {name}.\n---\n# {name}\n{shared}")
                    (skill / "references").mkdir(exist_ok=True)
                    (skill / "references/notes.md").write_text(f"Notes for {name}.\n")
        if key == "addy":
            (repo / "references").mkdir()
            (repo / "references/definition-of-done.md").write_text("Definition of done.\n")
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-qm", "fixtures"], check=True)
        source["commit"] = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    path.write_text(json.dumps(catalog))
    return catalog, {name for selection in selections for name in selection}


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        scripts = root / "checkout" / "scripts"
        scripts.mkdir(parents=True)
        for name in ("install_skills.py", "skills-catalog.json"):
            shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        mirrors = root / "mirrors"
        catalog, names = mirror_catalog(scripts.parent, mirrors)

        home = root / "home"
        project = root / "project"
        home.mkdir()
        project.mkdir()
        env = {**os.environ, "HOME": str(home), "I02_SKILL_MIRROR": str(mirrors)}

        def run(*args, code=0):
            result = subprocess.run([sys.executable, str(scripts / "install_skills.py"), *args],
                                    env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            assert result.returncode == code, result.stdout + result.stderr
            return result.stdout + result.stderr

        run(code=2)
        run("--global", "--project", str(project), code=2)
        run("--project", str(root / "missing"), code=1)
        for base, args in ((home, ("--global",)), (project, ("--project", str(project)))):
            target = base / ".agents" / "skills"
            output = run(*args, "--dry-run")
            assert set(output.splitlines()) == {f"Would install: {target / name}" for name in names}
            assert not list(base.iterdir())
            output = run(*args)
            assert set(output.splitlines()) == {f"Installed: {target / name}" for name in names}
            assert {entry.name for entry in target.iterdir()} == names
            for name in names:
                assert (target / name / "SKILL.md").is_file()
                assert (target / name / "references/notes.md").is_file()
            skill = target / "incremental-implementation"
            assert (skill / "references/upstream/definition-of-done.md").is_file()
            assert "references/upstream/definition-of-done.md" in (skill / "SKILL.md").read_text()
            pest = target / "pest-testing"
            assert "```sh\nphp artisan test\n```" in (pest / "SKILL.md").read_text()
            assert not (pest / "SKILL.blade.php").exists()
            assert {entry.name for entry in base.iterdir()} == {".agents"}
            assert set(run(*args).splitlines()) == {f"OK: {name}" for name in names}

        global_skills = home / ".agents/skills"
        unmanaged = global_skills / "caveman"
        (unmanaged / ".i02-harness.json").unlink()
        custom = unmanaged / "SKILL.md"
        custom.write_text("---\nname: 'caveman'\n---\nCustom content\n")

        source = catalog["sources"]["addy"]
        repo = mirrors / source["repo"]
        changed = repo / source["directory"] / "incremental-implementation/references/notes.md"
        changed.write_text("Updated upstream content\n")
        git = ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com",
               "-c", "commit.gpgSign=false"]
        subprocess.run([*git, "commit", "-qam", "update fixture"], check=True)
        source["commit"] = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
        (scripts / "skills-catalog.json").write_text(json.dumps(catalog))
        assert "EXISTING: caveman" in run("--global")
        assert "Custom content" in custom.read_text()
        assert (global_skills / "incremental-implementation/references/notes.md").read_text() == changed.read_text()

        managed = project / ".agents/skills/planning-and-task-breakdown/SKILL.md"
        local = managed.read_text() + "\nLocal edit\n"
        managed.write_text(local)
        assert "MODIFIED: planning-and-task-breakdown" in run("--project", str(project), code=1)
        assert managed.read_text() == local

        linked = root / "linked"
        (linked / ".agents").mkdir(parents=True)
        outside = root / "outside"
        outside.mkdir()
        (linked / ".agents/skills").symlink_to(outside)
        assert "Unsafe directory" in run("--project", str(linked), code=1)
        assert not list(outside.iterdir())

    print(f"PASS: {len(names)} catalog skills, both scopes, dry runs, updates, and conflict handling")


if __name__ == "__main__":
    main()
