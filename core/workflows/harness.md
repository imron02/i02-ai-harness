# Harness workflow

1. Read the project instructions and the skill for the current phase. Establish acceptance criteria during planning.
2. Implement the plan. Identify behavior-preserving simplifications and apply them only when actionable.
3. Review the run changes for correctness, security, performance, and maintainability. Remediate actionable findings. Unresolved critical or high findings block completion.
4. Run relevant tests in a safe environment and fix failures. After material changes, the harness reviews and validates the result again.
5. The harness runs configured quality gates and generates the report from recorded results. It can pause at optional approval checkpoints. Use the run ID with `status`, `resume`, or `report`.

## Existing AGENTS.md review

Read the current root `AGENTS.md`, this guide, the active framework templates named by setup, and the installed skills recorded in `.harness/config.json`. Check each skill link against its local `SKILL.md`.

Identify relevant changes to the workflow link, validation instructions, framework rules, and skill links. For each item, show the affected section, whether to add, replace, or retain it, the proposed text for edits, and the reason. Ask separately for approval before each addition or replacement. Preserve project-specific instructions and reuse any equivalent reference already present.

Read `AGENTS.md` again before applying approved edits. If the proposed target changed, show the updated proposal and ask again. Apply only the approved edits. Leave rejected and unanswered items as they are.
