"""Tests for interactive skill selection."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import skill_prompts as prompts

SPEC = importlib.util.spec_from_file_location("install_skills", ROOT / "scripts/install_skills.py")
if SPEC is None or SPEC.loader is None:
    raise ImportError("Could not load scripts/install_skills.py")
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)


class SelectionTests(unittest.TestCase):
    def test_description_panel_wraps_and_grows_with_narrower_width(self):
        description = " ".join(["description"] * 20)
        panel = prompts._description_panel(lambda: [("", "Description\n" + description)])
        wide = panel.preferred_height(80, 100).preferred
        narrow = panel.preferred_height(30, 100).preferred
        self.assertGreater(narrow, wide)
        self.assertGreater(narrow, 4)

    def test_interactive_global_selection_opens_picker_directly(self):
        catalog = installer.read_json(installer.CATALOG)
        first = next(iter(catalog["general"]))
        with patch.object(installer, "_is_terminal", return_value=True, create=True):
            with patch.object(installer, "_checkbox", return_value=[first]) as picker:
                with patch.object(installer, "_radio", side_effect=AssertionError("unexpected menu")):
                    selected = installer.select_entries(catalog, global_scope=True, project=ROOT)
        self.assertEqual(selected, {first: catalog["general"][first]})
        picker.assert_called_once()

    def test_terminal_existing_skills_offer_safe_bulk_decision(self):
        with patch.object(installer, "_radio", return_value="Keep all existing skills") as prompt:
            self.assertEqual(installer._replacement_policy(["alpha", "beta"]), "keep")
        self.assertEqual(prompt.call_args.kwargs["default"], 0)

    def test_bulk_policy_maps_review_and_replace(self):
        for label, expected in (("Review individually", "review"),
                                ("Replace all existing skills", "replace")):
            with self.subTest(label=label):
                with patch.object(installer, "_radio", return_value=label):
                    self.assertEqual(installer._replacement_policy(["alpha"]), expected)

    def test_bulk_keep_installs_new_skills_without_changing_existing_ones(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            checkout = base / "checkout"
            for name in ("alpha", "beta"):
                skill = checkout / "skills" / name
                skill.mkdir(parents=True)
                (skill / "SKILL.md").write_text(f"---\nname: {name}\n---\nNew\n")
            root = base / "destination"
            existing = root / "skills/alpha"
            existing.mkdir(parents=True)
            (existing / "SKILL.md").write_text("Local edits\n")
            catalog = {"sources": {"local": {"local": True, "directory": "skills"}}}
            with patch.object(installer, "CHECKOUT", checkout):
                with patch.object(installer, "_is_terminal", return_value=True):
                    with patch.object(installer, "_replacement_policy", return_value="keep"):
                        installer.install(root, catalog, {"alpha": "local", "beta": "local"})
            self.assertEqual((existing / "SKILL.md").read_text(), "Local edits\n")
            self.assertIn("name: beta", (root / "skills/beta/SKILL.md").read_text())

    def test_bulk_keep_preserves_existing_skill(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            existing = root / "skills/harness"
            existing.mkdir(parents=True)
            (existing / "SKILL.md").write_text("Local edits\n")
            with patch.object(installer, "_is_terminal", return_value=True):
                with patch.object(installer, "_replacement_policy", return_value="keep"):
                    installer.install(root, catalog, {"harness": catalog["general"]["harness"]})
            self.assertEqual((existing / "SKILL.md").read_text(), "Local edits\n")

    def test_bulk_replace_installs_selected_existing_skill(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            existing = root / "skills/harness"
            existing.mkdir(parents=True)
            (existing / "SKILL.md").write_text("Local edits\n")
            with patch.object(installer, "_is_terminal", return_value=True):
                with patch.object(installer, "_replacement_policy", return_value="replace"):
                    installer.install(root, catalog, {"harness": catalog["general"]["harness"]})
            self.assertEqual((existing / "SKILL.md").read_bytes(),
                             (ROOT / "skills/harness/SKILL.md").read_bytes())

    def test_cancellation_during_replacement_review_does_not_install(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            existing = root / "skills/harness"
            existing.mkdir(parents=True)
            (existing / "SKILL.md").write_text("Local edits\n")
            with patch.object(installer, "_is_terminal", return_value=True):
                with patch.object(installer, "_replacement_policy", return_value="review"):
                    with patch.object(installer, "_confirm_replace", side_effect=KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            installer.install(root, catalog, {"harness": catalog["general"]["harness"]})
            self.assertEqual((existing / "SKILL.md").read_text(), "Local edits\n")
            self.assertFalse((root / ".i02-harness/lock").exists())

    def test_picker_filters_skills_case_insensitively(self):
        self.assertEqual(prompts._filter_skills(["alpha", "Beta"], "ALP"), ["alpha"])

    def test_picker_ctrl_a_selects_then_clears_all(self):
        selected = set()
        choices = ["alpha", "beta", "gamma"]
        selected = prompts._picker_key(selected, choices, ["alpha"], 0, 1)
        self.assertEqual(selected, set(choices))
        selected = prompts._picker_key(selected, choices, ["alpha"], 0, 1)
        self.assertEqual(selected, set())

    def test_picker_space_toggles_focused_skill(self):
        self.assertEqual(
            prompts._picker_key(set(), ["alpha", "beta"], ["beta"], 0, ord(" ")),
            {"beta"},
        )

    def test_picker_space_ignores_missing_visible_cursor(self):
        self.assertEqual(prompts._picker_key({"alpha"}, ["alpha"], [], 0, ord(" ")), {"alpha"})

    def test_radio_reprompts_after_unicode_digit_input(self):
        with patch("builtins.input", side_effect=["²", "1"]):
            with patch("builtins.print"):
                self.assertEqual(prompts._radio("Choose", ["one"]), "one")

    def test_catalog_is_validated_before_selection_prompt(self):
        catalog = installer.read_json(installer.CATALOG)
        catalog["general"]["../outside"] = "local/harness"
        with patch("builtins.input") as prompt:
            with self.assertRaisesRegex(ValueError, "Invalid skill name"):
                installer.select_entries(catalog, global_scope=True, project=ROOT)
        prompt.assert_not_called()

    def test_invalid_dependency_sections_allow_manual_profile_selection(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            (project / "package.json").write_text('{"dependencies": null, "devDependencies": []}')
            with patch("builtins.input", side_effect=["1"]) as prompt:
                selected = installer.select_entries(catalog, global_scope=False, project=project)
        self.assertEqual(set(selected), set(catalog["profiles"]["laravel"]["skills"]))
        self.assertEqual(prompt.call_count, 1)

    def test_project_can_select_manual_harness_profile(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            with patch("builtins.input", side_effect=["5"]):
                selected = installer.select_entries(catalog, global_scope=False, project=Path(temp))
        self.assertEqual(selected, {"harness": catalog["general"]["harness"]})

    def test_existing_skill_defaults_to_keep(self):
        with patch("builtins.input", return_value=""):
            self.assertFalse(installer._confirm_replace("sample"))

    def test_existing_skill_replaces_only_after_yes(self):
        with patch("builtins.input", return_value="y"):
            self.assertTrue(installer._confirm_replace("sample"))

    def test_global_choice_installs_only_general_skills(self):
        catalog = installer.read_json(installer.CATALOG)
        with patch("builtins.input", side_effect=["1"]):
            selected = installer.select_entries(catalog, global_scope=True, project=ROOT)
        self.assertEqual(set(selected), set(catalog["general"]))

    def test_global_custom_selection_installs_only_checked_skills(self):
        catalog = installer.read_json(installer.CATALOG)
        with patch("builtins.input", side_effect=["2", "1,3"]):
            selected = installer.select_entries(catalog, global_scope=True, project=ROOT)
        names = list(catalog["general"])
        self.assertEqual(set(selected), {names[0], names[2]})

    def test_project_detected_framework_confirmation_selects_its_profile(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            (project / "package.json").write_text(json.dumps({"dependencies": {"astro": "^5"}}))
            with patch("builtins.input", side_effect=["y", "n"]):
                selected = installer.select_entries(catalog, global_scope=False, project=project)
        self.assertEqual(set(selected), set(catalog["profiles"]["astro"]["skills"]))

    def test_project_can_add_harness_to_detected_framework(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            (project / "package.json").write_text(json.dumps({"dependencies": {"astro": "^5"}}))
            with patch("builtins.input", side_effect=["y", "y"]):
                selected = installer.select_entries(catalog, global_scope=False, project=project)
        expected = {
            **catalog["profiles"]["astro"]["skills"],
            **catalog["profiles"]["harness"]["skills"],
        }
        self.assertEqual(selected, expected)

    def test_project_rejection_prompts_for_framework(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            (project / "composer.json").write_text(json.dumps({"require": {"laravel/framework": "^12"}}))
            with patch("builtins.input", side_effect=["n", "2"]):
                selected = installer.select_entries(catalog, global_scope=False, project=project)
        self.assertEqual(set(selected), set(catalog["profiles"]["nextjs"]["skills"]))

    def test_detected_framework_can_be_followed_by_manual_harness_profile(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            (project / "package.json").write_text(json.dumps({"dependencies": {"astro": "^5"}}))
            with patch("builtins.input", side_effect=["n", "5"]):
                selected = installer.select_entries(catalog, global_scope=False, project=project)
        self.assertEqual(selected, {"harness": catalog["general"]["harness"]})

    def test_manual_profile_selection_does_not_trigger_detected_profile_prompt(self):
        catalog = installer.read_json(installer.CATALOG)
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            (project / "package.json").write_text(json.dumps({"dependencies": {"astro": "^5"}}))
            with patch("builtins.input", side_effect=["n", "4"]) as prompt:
                with patch("builtins.print") as output:
                    selected = installer.select_entries(catalog, global_scope=False, project=project)
        self.assertEqual(selected, catalog["profiles"]["astro"]["skills"])
        self.assertEqual(prompt.call_count, 2)
        self.assertNotIn("Also install Harness? [y/N]:", [call.args[0] for call in output.call_args_list])


class BackupRecoveryTests(unittest.TestCase):
    def test_recovery_restores_original_after_interrupted_replacement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "skills"
            destination = target / "example"
            destination.mkdir(parents=True)
            (destination / "SKILL.md").write_text("Local changes\n")
            staged = root / "staged"
            staged.mkdir()
            (staged / "SKILL.md").write_text("Updated\n")
            backup = root / ".i02-harness/backup-example"
            backup.parent.mkdir()

            real_rename = Path.rename

            def interrupt_publish(source, destination_path):
                if source == staged:
                    raise KeyboardInterrupt
                return real_rename(source, destination_path)

            with patch.object(Path, "rename", interrupt_publish):
                with self.assertRaises(KeyboardInterrupt):
                    installer._replace_package(target, staged, destination, backup)

            installer._restore_backup(
                target, destination, backup, destination / installer.RECEIPT
            )

            self.assertEqual((destination / "SKILL.md").read_text(), "Local changes\n")
            self.assertFalse(backup.exists())

    def test_replacement_rejects_symlinked_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "skills"
            destination = target / "example"
            destination.mkdir(parents=True)
            (destination / "SKILL.md").write_text("Existing\n")
            outside = root / "outside.json"
            outside.write_text("{}\n")
            (destination / installer.RECEIPT).symlink_to(outside)
            staged = root / "staged"
            staged.mkdir()

            with self.assertRaises(ValueError):
                installer._replace_package(target, staged, destination, root / "backup")

            self.assertEqual(outside.read_text(), "{}\n")

    def test_failed_replacement_restores_original_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "skills"
            destination = target / "example"
            destination.mkdir(parents=True)
            (destination / "SKILL.md").write_text("Existing\n")
            receipt = destination / installer.RECEIPT
            original_receipt = json.dumps({"origin": "original"})
            receipt.write_text(original_receipt)
            staged = root / "staged"
            staged.mkdir()
            backup = root / "backup"

            real_rename = Path.rename

            def fail_install(source, destination_path):
                if source == staged:
                    raise OSError("simulated publish failure")
                return real_rename(source, destination_path)

            with patch.object(Path, "rename", fail_install):
                with self.assertRaisesRegex(OSError, "simulated publish failure"):
                    installer._replace_package(target, staged, destination, backup)

            self.assertEqual(receipt.read_text(), original_receipt)
            self.assertEqual((destination / "SKILL.md").read_text(), "Existing\n")
            self.assertFalse(backup.exists())

    def test_recovery_restores_modified_skill_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "skills"
            state = root / ".i02-harness"
            backup = state / "backup-example"
            backup.mkdir(parents=True)
            (backup / "SKILL.md").write_text("Local changes\n")
            receipt = backup / installer.RECEIPT
            receipt.write_text(json.dumps({"origin": "old", "files": installer._inventory(backup)}))

            installer._restore_backup(target, target / "example", backup, target / "example" / installer.RECEIPT)

            self.assertEqual((target / "example/SKILL.md").read_text(), "Local changes\n")
            self.assertFalse(backup.exists())

    def test_recovery_restores_unmanaged_skill_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "skills"
            state = root / ".i02-harness"
            backup = state / "backup-example"
            backup.mkdir(parents=True)
            (backup / "SKILL.md").write_text("Unmanaged\n")
            (backup / installer.RECEIPT).write_text(json.dumps({
                "origin": "replacement-backup",
                "files": installer._inventory(backup),
            }))

            installer._restore_backup(target, target / "example", backup, target / "example" / installer.RECEIPT)

            self.assertEqual((target / "example/SKILL.md").read_text(), "Unmanaged\n")
            self.assertFalse(backup.exists())


if __name__ == "__main__":
    unittest.main()
