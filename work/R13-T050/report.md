# R13-T050 Verification Report (`git-browse-ci`)

## Tool Versions

- `git`: `git version 2.55.0`
- `bash`: `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- `bats`: `Bats 1.14.0`
- `make`: `GNU Make 3.81`
- `python3`: `Python 3.15.2`

## Native Bats Tests

- Command: `bats ./tests/git-browse-ci.bats`
- Exit Code: `0`
- Tests Passed: `22`
  - `ok` 1: works with mac and github
  - `ok` 2: works with mac and gitlab
  - `ok` 3: works with mac and bitbucket
  - `ok` 4: works with windows and github
  - `ok` 5: works with windows and gitlab
  - `ok` 6: works with windows and bitbucket
  - `ok` 7: works with linux and github
  - `ok` 8: works with WSL and github
  - `ok` 9: works with WSL and gitlab
  - `ok` 10: works with WSL and bitbucket
  - `ok` 11: works with linux without Microsoft kernel and github
  - `ok` 12: works with linux without Microsoft kernel and gitlab
  - `ok` 13: works with linux without Microsoft kernel and bitbucket
  - `ok` 14: falls back to xdg-open on an unknown OS with github
  - `ok` 15: falls back to xdg-open on an unknown OS with gitlab
  - `ok` 16: falls back to xdg-open on an unknown OS with bitbucket
  - `ok` 17: opens an empty URL for an unknown site
  - `ok` 18: works with linux and gitlab
  - `ok` 19: works with linux and bitbucket
  - `ok` 20: uses current branch's configured remote when no remote argument is given
  - `ok` 21: falls back to origin when no remote argument is given and branch has no remote
  - `ok` 22: fails when specified remote does not exist

## Isolated Scenario Checks

| Case | Kind | Args | Exit | Passed |
| --- | --- | --- | --- | --- |
| default_remote_resolves_branch_configured_remote | success | `git browse-ci` | 0 | True |
| unknown_remote_fails | failure | `git browse-ci nonexistent` | 2 | True |
| mutant_inverted_empty_arg_condition_rejected | failure | `git browse-ci` | 1 | True |
| mutant_abbrev_ref_discarded_stdout_rejected | failure | `git browse-ci` | 0 | True |
