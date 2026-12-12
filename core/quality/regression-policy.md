
# Regression Policy

## Objective

Every change must preserve existing functionality
unless explicitly requested otherwise.

## Before Implementation

- Inspect related existing implementations.
- Identify affected modules and dependencies.
- Identify critical user flows.
- Review existing tests.

## During Implementation

- Avoid modifying unrelated modules.
- Preserve existing public interfaces.
- Maintain backward compatibility where possible.
- Do not silently change API contracts.
- Avoid unnecessary dependency upgrades.

## After Implementation

- Run tests for affected modules.
- Run relevant integration tests.
- Check for unintended behavior changes.
- Review Git diff.
- Verify important user flows.

## Breaking Changes

Any breaking change must:

1. Be explicitly required or approved.
2. Be documented.
3. Identify affected consumers.
4. Include migration guidance when necessary.

## Regression Severity

CRITICAL:
Core application functionality is broken.

HIGH:
Important user workflows are broken.

MEDIUM:
Non-critical functionality is affected.

LOW:
Minor UI or behavioral inconsistencies.

Critical and High regressions must be resolved
before task completion.
