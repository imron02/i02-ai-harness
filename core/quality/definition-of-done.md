
# Definition of Done (DoD)

A task is considered complete only when all applicable
criteria below are satisfied.

## Functional

- [ ] All acceptance criteria are implemented.
- [ ] Expected behavior works correctly.
- [ ] Edge cases are handled.
- [ ] Error states are handled.
- [ ] Existing functionality is preserved.

## Code Quality

- [ ] Code follows project conventions.
- [ ] No unnecessary duplication.
- [ ] No unnecessary dependencies.
- [ ] No unexplained `any` types.
- [ ] No debugging code or temporary workarounds.
- [ ] No unrelated changes.

## Verification

- [ ] Formatting check passes.
- [ ] Lint passes.
- [ ] Type checking passes.
- [ ] Relevant tests pass.
- [ ] Production build passes when applicable.

## Security

- [ ] No secrets exposed.
- [ ] Input validation is appropriate.
- [ ] Authorization is respected.
- [ ] No obvious security vulnerabilities introduced.

## Documentation

- [ ] Documentation updated when necessary.
- [ ] Important architectural decisions documented.
- [ ] Breaking changes documented.

## Completion Report

The agent must report:

1. What was implemented.
2. Files changed.
3. Tests executed.
4. Verification results.
5. Known limitations.
6. Skipped checks and reasons.

## Completion Status

COMPLETE:
All applicable criteria satisfied.

PARTIAL:
Implementation exists but some criteria remain
unverified or incomplete.

BLOCKED:
Cannot proceed due to external dependency,
missing information, or unresolved blocker.
