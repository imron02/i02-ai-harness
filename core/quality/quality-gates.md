
# Quality Gates

## Objective

All code changes must meet the engineering quality
standards before being considered complete.

Quality takes priority over implementation speed.

## Gate 1: Requirement Validation

- Understand the task before implementation.
- Identify functional requirements.
- Identify edge cases.
- Identify potential breaking changes.
- Confirm acceptance criteria.

PASS:
All requirements are understood and addressed.

FAIL:
Implementation proceeds with unresolved critical ambiguity.

## Gate 2: Architecture & Design

- Follow existing project architecture.
- Reuse existing components and utilities.
- Avoid unnecessary abstractions.
- Maintain separation of concerns.
- Avoid introducing unnecessary dependencies.

PASS:
Implementation follows established architecture.

FAIL:
Unnecessary architectural complexity or violations.

## Gate 3: Implementation

- Use strict TypeScript where applicable.
- Avoid `any` unless justified.
- Handle errors explicitly.
- Handle loading and empty states.
- Avoid duplicated logic.
- Avoid hardcoded secrets.
- Keep changes scoped to the task.

PASS:
Implementation is correct, maintainable, and type-safe.

## Gate 4: Static Analysis

Run available project checks:

- Formatting
- Lint
- Type checking

PASS:
All available checks pass.

FAIL:
Any required check fails.

## Gate 5: Testing

- Add or update unit tests when applicable.
- Add integration tests when applicable.
- Test important edge cases.
- Verify affected existing functionality.
- Never remove tests simply to make checks pass.

PASS:
Relevant tests pass.

FAIL:
Tests fail or critical behavior remains unverified.

## Gate 6: Security

- No exposed credentials or secrets.
- Validate untrusted input.
- Check authorization boundaries.
- Avoid unsafe data handling.
- Review dependency changes.

PASS:
No unresolved critical security issues.

## Gate 7: Build & Integration

- Run production build when available.
- Verify imports and module resolution.
- Check for unintended changes.
- Review Git diff.

PASS:
Build succeeds and changes are scoped.

## Final Quality Decision

A task can only be marked COMPLETE when:

- All applicable quality gates pass.
- No unresolved Critical or High findings remain.
- Required tests pass.
- Build passes when applicable.
- Evidence of verification is reported.

Skipped checks must be explicitly reported
with the reason.
