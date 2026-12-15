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
        if source.get("local"):
            shutil.copytree(ROOT / source["directory"], checkout / source["directory"])
            continue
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
    return catalog


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        scripts = root / "checkout" / "scripts"
        scripts.mkdir(parents=True)
        for name in ("install_skills.py", "skill_prompts.py", "skills-catalog.json"):
            shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        mirrors = root / "mirrors"
        catalog = mirror_catalog(scripts.parent, mirrors)
        global_names = set(catalog["general"])
        project_names = set(catalog["profiles"]["laravel"]["skills"])

        home = root / "home"
        project = root / "project"
        home.mkdir()
        project.mkdir()
        env = {**os.environ, "HOME": str(home), "I02_SKILL_MIRROR": str(mirrors)}

        def run(*args, code=0, existing_answers=None):
            scope = "global" if "--global" in args else "project"
            selected = catalog["general"] if scope == "global" else catalog["profiles"]["laravel"]["skills"]
            answers = existing_answers or {}
            prompt_answers = "".join(f"{answers.get(name, 'y')}\n" for name in selected)
            result = subprocess.run([sys.executable, str(scripts / "install_skills.py"), *args],
                                    env=env, capture_output=True, text=True,
                                    input="1\n" + prompt_answers)
            assert result.returncode == code, result.stdout + result.stderr
            return result.stdout + result.stderr

        def progress(output):
            return {line for line in output.splitlines()
                    if line.startswith(("Would install:", "Would create:", "Installed:", "Created:", "Kept:"))}

        run(code=2)
        run("--global", "--project", str(project), code=2)
        run("--project", str(root / "missing"), code=1)
        config = project / ".harness/config.json"
        for base, args in ((home, ("--global",)), (project, ("--project", str(project)))):
            target = base / ".agents" / "skills"
            names = global_names if base == home else project_names
            output = run(*args, "--dry-run")
            expected = {f"Would install: {target / name}" for name in names}
            if base == project:
                expected.add(f"Would create: {config}")
            assert progress(output) == expected, (progress(output), expected, output)
            assert not list(base.iterdir())
            output = run(*args)
            expected = {f"Installed: {target / name}" for name in names}
            if base == project:
                expected.add(f"Created: {config}")
            assert progress(output) == expected
            assert {entry.name for entry in target.iterdir()} == names
            for name in names:
                assert (target / name / "SKILL.md").is_file()
                if name != "harness":
                    assert (target / name / "references/notes.md").is_file()
            if base == home:
                assert (target / "harness/SKILL.md").read_bytes() == (ROOT / "skills/harness/SKILL.md").read_bytes()
                skill = target / "incremental-implementation"
                assert (skill / "references/upstream/definition-of-done.md").is_file()
                assert "references/upstream/definition-of-done.md" in (skill / "SKILL.md").read_text()
            if base == project:
                pest = target / "pest-testing"
                assert "```sh\nphp artisan test\n```" in (pest / "SKILL.md").read_text()
                assert not (pest / "SKILL.blade.php").exists()
            expected_dirs = {".agents", ".harness"} if base == project else {".agents"}
            assert {entry.name for entry in base.iterdir()} == expected_dirs
            assert progress(run(*args)) == {f"Installed: {target / name}" for name in names}

        assert json.loads(config.read_text()) == {
            "models": {
                "developer-1": "gpt-6-luna",
                "developer-2": "gpt-6.2-sol",
                "developer-3": "gpt-6-luna",
                "devqa-1": "gpt-6.2-sol",
                "devqa-2": "gpt-6-luna",
                "devqa-3": "gpt-6-luna",
            }
        }
        custom_config = b'{ "models": { "developer-1": "auto" } }\n'
        config.write_bytes(custom_config)
        assert f"Would create: {config}" not in run("--project", str(project), "--dry-run")
        assert f"Created: {config}" not in run("--project", str(project))
        assert config.read_bytes() == custom_config

        global_skills = home / ".agents/skills"
        local_source = scripts.parent / "skills/harness/SKILL.md"
        local_source.write_text(local_source.read_text() + "\nUpdated local Harness skill.\n")
        assert f"Installed: {global_skills / 'harness'}" in run("--global")
        assert (global_skills / "harness/SKILL.md").read_bytes() == local_source.read_bytes()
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
        assert "Kept: caveman" in run("--global", existing_answers={"caveman": "n"})
        assert "Custom content" in custom.read_text()
        assert (global_skills / "incremental-implementation/references/notes.md").read_text() == changed.read_text()

        managed = project / ".agents/skills/laravel-best-practices/SKILL.md"
        local = managed.read_text() + "\nLocal edit\n"
        managed.write_text(local)
        assert f"Installed: {managed.parent}" in run("--project", str(project))
        assert "Local edit" not in managed.read_text()

        linked = root / "linked"
        (linked / ".agents").mkdir(parents=True)
        outside = root / "outside"
        outside.mkdir()
        (linked / ".agents/skills").symlink_to(outside)
        assert "Unsafe directory" in run("--project", str(linked), code=1)
        assert not list(outside.iterdir())

    print(f"PASS: {len(global_names)} global and {len(project_names)} profile skills, Harness config, dry runs, updates, and conflict handling")


if __name__ == "__main__":
    main()
