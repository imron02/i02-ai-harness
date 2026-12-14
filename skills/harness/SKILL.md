---
name: harness
description: Run or resume the Herdr development workflow from Codex, OMP, or OpenCode in the Lead tab, from planning through implementation, review, and Astro testing.
---

# Harness develop

Treat the feature text after `develop` as the scope and authorization for routine Herdr handoffs. Read the repository's `AGENTS.md` and `.agents/harness/WORKFLOW.md` if present. Lead plans, inspects the repo, writes run records, and coordinates through Herdr. Implementation stages own source edits. QA tests the resulting changes.

| Lead CLI | Start | Resume |
|---|---|---|
| Codex | `$harness develop "Fitur A"` | `$harness resume RUN_ID` |
| OMP | `/skill:harness develop "Fitur A"` | `/skill:harness resume RUN_ID` |
| OpenCode | `Load the harness skill and run develop "Fitur A"` | `Load the harness skill and run resume RUN_ID` |

## Set up the run

Before reconciling workers, read the optional repository config at `.harness/config.json`. Its `models` object may map exact Herdr worker pane labels to Codex model names or `"auto"`. Newly created panes and validated unlabeled panes use the role labels `developer-1`, `developer-2`, `developer-3`, `devqa-1`, `devqa-2`, and `devqa-3`. If a pane has a preserved user-assigned label, use that exact label as the config key instead. Pane labels identify roles and do not change when pane layout changes. For example:

```json
{
  "models": {
    "developer-1": "gpt-6-luna",
    "developer-2": "gpt-6.2-sol",
    "developer-3": "auto",
    "devqa-1": "gpt-6.2-sol",
    "devqa-2": "auto",
    "devqa-3": "gpt-6-luna"
  }
}
```

For Codex, an explicit model value overrides the pane's model for that launch. `"auto"` means leave the model manually configured for that Herdr pane in control and omit the model override. A missing file or pane-label entry uses that role's default from the table below. OMP and OpenCode continue using their CLI defaults; this config does not affect them.

1. Use `herdr pane current` and `herdr tab list` to locate the caller in the `Lead` tab. Use `herdr agent get <pane-id>` to identify the foreground agent kind (`codex`, `omp`, or `opencode`). Inspect the live pane if needed and pause if the kind cannot be confirmed. For Codex Lead, retain the `GPT-6.2-Sol medium` check with `herdr pane read <pane-id> --source visible --raw`. Use Lead's workspace ID and the repository's absolute path for all setup and recovery commands.
2. Create a unique run ID using a UTC timestamp and random suffix. Create `.harness/runs/<run-id>/` with `plan.md`, `todo.md`, and `state.md`. Record the feature, repository, workspace, current stage, and handoff status. Record the pre-run Git status and relevant existing changes so later stages can distinguish the feature diff from work already in progress. Keep the project's existing `tasks/` files intact by using this run directory as the plan and checklist target.
3. Record Lead's kind as the run's default worker kind in `state.md`. Reconcile the two worker tabs using the procedure below. Record each role's assigned agent kind alongside its tab, pane, and terminal IDs. Verify all six workers before the first handoff.

## Reconcile worker tabs and panes

Run this on `develop`, on `resume` for an unfinished run, and before each handoff. Use `herdr tab list` and `herdr pane list --workspace <workspace-id>`. Match tab labels exactly within Lead's workspace. Pause if duplicate labels make ownership ambiguous, or if a replacement tab contains panes that cannot be assigned safely. Preserve existing terminals and their processes.

These are the default models for Codex workers when `.harness/config.json` has no entry for the pane label. OMP and OpenCode workers use their CLI's configured defaults.

| Tab | #1 (top) | #2 (bottom left) | #3 (bottom right) |
|---|---|---|---|
| Developer | `gpt-6-luna` | `gpt-6.2-sol` | `gpt-6-luna` |
| Dev + QA | `gpt-6.2-sol` | `gpt-6-luna` | `gpt-6-luna` |

1. Preserve any mapping whose pane and terminal IDs match the live inventory. For an existing complete tab with no saved mapping, use explicit Harness role labels if present. Otherwise use the pane order returned by Herdr. For a partial tab with no current mapping, first reuse assignments from the latest prior run in this repository and workspace whose tab, pane, and terminal IDs match. Identify remaining survivors by explicit role labels or an unambiguous layout. Use the expected model as additional evidence for Codex only when the config entry is an explicit model; `"auto"` is not evidence of a particular model. Adopt an existing worker only when its role, supported foreground kind, and repository can be verified. Record the actual kind for newly adopted roles. If an assigned pane's live kind differs from its recorded kind or ownership is ambiguous, pause and preserve the pane. Once established, assignments survive layout changes.
2. If the tab is gone, use `herdr tab create --workspace <workspace-id> --cwd <repo> --label <tab-label> --no-focus`. Read the tab ID and root pane from the response. Assign the root to #1, split it `down` for #2, then split #2 `right` for #3. Use `herdr pane split <pane-id> --direction <down|right> --cwd <repo> --no-focus` and read the new pane ID from the response. For a partial tab, split a surviving pane in that tab to fill each missing role in role order. Use `herdr pane layout --pane <pane-id>` to prefer a down split for a missing top or lower row and a right split when adding a second pane to the lower row. Keep each survivor assigned to its existing role.
3. Record creation intent before each tab or pane command. After it succeeds, record the role and new tab, pane, and terminal IDs in `state.md`, retaining the superseded IDs. Label new panes with their exact role label (`developer-1`, `developer-2`, `developer-3`, `devqa-1`, `devqa-2`, or `devqa-3`) using `herdr pane rename <pane-id> <role-label>`. If a command errors or times out, refresh the inventory before retrying. Adopt an unambiguous result of the recorded creation intent and pause if it cannot be identified safely. After validating an existing unlabeled worker pane, label it with its assigned role too. Preserve user-assigned labels; for model lookup, use the pane's exact preserved label as the config key.
4. For each new pane, use the role's recorded kind for a replacement or the run's default kind for a previously unassigned role. Record the kind before launch and wait for the interactive shell prompt. Start the worker with `herdr agent start <unique-agent-name> --kind <kind> --pane <pane-id> --timeout 45000`. For Codex only, append `-- -m <model> -c 'model_reasoning_effort="medium"' -c 'check_for_update_on_startup=false'` when the config explicitly names a model for that pane label or when using the role's default model because the config entry is absent. For `"auto"`, omit `-m` so the model manually configured for that Herdr pane remains in control. The update check override applies only to that launch. Use `developer-<role>-<pane-id>` or `devqa-<role>-<pane-id>` as the name, lowercasing the pane ID and replacing its colon with a hyphen. If startup is interrupted, inspect the pane and continue waiting on an existing startup. Retry startup only when the shell is ready and no agent is running. Use `herdr agent get <pane-id>`, the live pane inventory, and visible pane output as needed to confirm that the recorded terminal has the expected foreground agent in the same repo. For Codex, also confirm the matching model status line: the configured or default model at medium reasoning effort, or the manually selected model for `"auto"`. Verify readiness before dispatch and record verified replacements. Monitor an in-flight worker through the normal submission procedure.

If an already-submitted pane disappears, recreate the missing role and retain the interrupted submission record. Inspect saved reports and compare the current Git state with the recorded baseline and prior reports. Honor a validated, saved result for the interrupted attempt using the normal stage transition rules. Retry only if there is positive evidence the prompt was never delivered, or after the user resolves an uncertain outcome and authorizes how to proceed. A new pane's readiness and a clean or unchanged diff alone say nothing about the earlier delivery. When the outcome is uncertain, record what is known and follow the pause procedure with the replacement ready for the next handoff.

## Run the stages in order

| Stage | Role | Deliverable |
|---|---|---|
| 1 | Lead | Apply `planning-and-task-breakdown`. Write a decision-complete `plan.md` and ordered `todo.md` with acceptance criteria, dependencies, verification, and checkpoints. Proceed after the plan is ready unless a decision or approval is required. |
| 2 | Developer #1 | Implement the plan, preserve pre-existing work, update the checklist, and run relevant checks. Report edited paths, how to identify this run's diff, test results, and unresolved issues. |
| 3 | Developer #2 | Apply `code-simplification` in read-only planning mode to the run's changes. Specify each actionable simplification, its location, behavior to preserve, and verification. Return `NO_CHANGES` if there is no worthwhile simplification. |
| 4 | Developer #3 | Apply stage 3's plan incrementally and verify behavior. For `NO_CHANGES`, verify without editing source. Review the feature diff, resolve actionable findings in scope, and rerun affected checks after fixes. Report configured gates and any skipped checks with reasons. |
| 5 | Dev + QA #1 | Apply `code-review-and-quality` in read-only planning mode. Review the current run diff, its tests, and prior verification across the skill's five axes. Report each finding's severity, location, proposed fix, and verification. Identify required in-scope fixes for stage 6. Return `NO_CHANGES` when no such fixes are needed, including when findings are informational or optional. Source edits and active verification belong to the implementation and testing panes. |
| 6 | Dev + QA #2 | Implement the required in-scope fixes from stage 5 or regressions reported by stage 7. Preserve pre-existing work, update the checklist, and report edited paths and checks. On the initial pass, Lead records stage 6 as skipped when stage 5 returns `NO_CHANGES` and proceeds directly to stage 7. |
| 7 | Dev + QA #3 | Apply `astro-testing` to the current run diff, including when stage 6 was skipped. Run `pnpm check`, `pnpm build`, and relevant tests available in the repo. Report commands, results, skipped checks with reasons, and reproducible in-scope regressions. Leave source fixes to stage 6. |

For each Developer or Dev + QA handoff:

1. Reconcile the worker tabs and verify the target is ready. Include the run ID, stage, feature, full role instructions, relevant run file paths, prior results, and expected deliverable in the prompt. Refer to each required skill by name in plain text and include its absolute `SKILL.md` path. Resolve the path from the repository's `.agents/skills` or the installed user skill directories. Lead applies the same name-and-path approach to its planning skill. Use the worker's native skill loader or read the given file when the skill is absent from its catalog. For every new worker chat or session, also load the `caveman` skill from its absolute `SKILL.md` path and use it for the session. Tell the agent to work only on its assigned stage and return a final standalone line `HARNESS_RESULT <run-id> <stage> <OK|NO_CHANGES|BLOCKED>` after its report. Put the marker format on its own line in the prompt and require plain text without trailing punctuation. `NO_CHANGES` is valid only at stages 3 and 5. For `BLOCKED`, require the action needed, its reason, and whether the user must approve it.
2. Record submission intent, then submit with `herdr agent prompt <pane-id> <prompt> --wait --timeout 45000`. Pass the prompt as literal text. Read `herdr agent get <pane-id>` and `herdr agent read <pane-id> --source recent-unwrapped --lines 120`. If the read reports that the agent is still working, wait and read again. Advance only after the agent settles and its response to the current submission contains the matching final marker and required deliverable. Ignore markers in the echoed prompt. Save the report as `stage-<stage>.md` in the run directory before sending the next handoff. For a repeated stage, record the attempt number in state and prompt, require it in the report, and save that report as `stage-<stage>-attempt-<number>.md`.
3. On timeout or `agent_prompt_stalled`, inspect status and output before taking action. While the dispatched agent is working, continue monitoring using `herdr agent wait <pane-id> --timeout 45000`. If its pane disappears, reconcile the tabs and apply the interrupted submission procedure. If the agent settles without a valid result, ask for the missing report when the pane is ready. Only retry the original assignment when inspection confirms it was never delivered. If delivery cannot be determined, pause at that stage.

When stage 7 reports a reproducible in-scope regression, save the report and route the fix to stage 6. If the fix substantively changes the behavior or design reviewed in stage 5, repeat stage 5 on the revised diff and send any required fixes back to stage 6 before QA. Repeat affected checks in stage 7 after fixes and require a passing result for the current diff. Use the pause procedure for unresolved prerequisites that require the user.

## Pause and resume

When a stage is blocked, inspect its prompt or report and recover routine in-scope failures autonomously. For an actual approval or decision, ambiguous pane identity or interrupted delivery, or a model or startup issue that requires user action, record the issue and call `herdr notification show 'Harness needs input' --body <summary> --sound request`. Include the run ID, stage, pane ID when known, requested action, and reason. Surface the same request in Lead if the notification fails. Let the user resolve native approval dialogs in the owning pane and use the normal approval mechanism for any tool permissions. Do not send keystrokes to accept approvals for the user.

After the user resolves the issue, continue the active run or accept `resume <run-id>` through the Lead CLI's invocation above. Read `state.md` and reconcile the tabs for an unfinished run. For a legacy run without kind metadata, record `codex` as its default and for its existing role assignments before reconciliation. Preserve the recorded kinds across resumes from any supported Lead CLI. Resume monitoring a previously submitted stage in a surviving pane before considering a new submission. For a lost pane, follow the interrupted submission procedure above. Preserve completed stage reports and continue from the pending stage.

For an unfinished run created before Dev + QA was added, retain its existing pane assignments and reports. Discover, verify, and record the Dev + QA assignments before the first stage 5 handoff. A run already recorded as complete stays closed.

## Complete the run and start fresh worker chats

1. Finish only after Dev + QA #3 reports passing stage 7 verification for the current diff and all required review findings and gate failures are resolved. Save the final stage report and mark the run complete in `state.md` before clearing any worker context. Run this cleanup only as part of that completion. Paused and unfinished runs retain their chats, and resuming an already completed run leaves its chats alone.
2. Use the live Herdr inventory and `herdr agent get <pane-id>` to check all six recorded Developer and Dev + QA assignments, including skipped roles. Only send input when the workspace, tab, pane, terminal, and foreground kind match the recorded assignment and the worker is idle at an empty composer in the repository. Exclude the Lead pane and any pane outside the recorded worker assignments.
3. Start a fresh chat using the native `/new` command in Codex, OMP, or OpenCode. Enter it with `herdr pane send-text <pane-id> /new`, check that the worker's CLI recognizes it as the new-chat command, then submit with `herdr pane send-keys <pane-id> enter`. If the command opens a directory picker, choose the current repository. Keep the existing pane, terminal, and agent process. In each fresh chat, load the `caveman` skill from its absolute `SKILL.md` path and use it for the session.
4. Confirm the fresh chat from the CLI's empty conversation view or a changed session ID. An input acknowledgement alone is insufficient. In `state.md`, record the outcome for each role and the reason for any reset that was skipped or could not be verified. Leave missing, busy, blocked, or ambiguous panes alone and continue with the other workers. If submission is uncertain, inspect the pane before considering a retry. The run remains complete even if cleanup is incomplete.
5. In Lead, summarize the resulting changes, verification results, skipped checks, run ID, and any unresolved worker resets.
