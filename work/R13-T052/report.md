# R13-T052 Verification Report (`git-delete-branch`)

## Tool Versions

- `git`: `git version 2.55.0`
- `bash`: `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- `bats`: `Bats 1.14.0`
- `make`: `GNU Make 3.81`
- `python3`: `Python 3.15.2`

## Native Bats Tests

- Command: `bats ./tests/git-delete-branch.bats`
- Exit Code: `0`
- Tests Passed: `6`
  - `ok` 1: deletes a single local and remote branch (minimum arguments)
  - `ok` 2: deletes multiple branches passed as optional additional arguments
  - `ok` 3: preserves local upstream when branch remote is '.'
  - `ok` 4: fails when no branch argument is provided
  - `ok` 5: fails when an empty branch argument is provided without deleting preceding branch
  - `ok` 6: fails local deletion when branch is checked out

## Isolated Scenario Checks

| Case | Kind | Args | Exit | Passed |
| --- | --- | --- | --- | --- |
| minimum_accepted_single_branch | success | `git delete-branch topic` | 0 | True |
| optional_additional_branch_arguments | success | `git delete-branch topic extra` | 0 | True |
| missing_branch_argument_fails | failure | `git delete-branch` | 1 | True |
| empty_trailing_branch_argument_fails_atomically | failure | `git delete-branch topic ` | 1 | True |
| checked_out_branch_local_deletion_fails | failure | `git delete-branch main` | 1 | True |
