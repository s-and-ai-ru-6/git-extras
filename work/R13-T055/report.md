# R13-T055 Verification Report (`git-sed`)

## Tool Versions

- `git`: `git version 2.55.0`
- `bash`: `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- `bats`: `Bats 1.14.0`
- `make`: `GNU Make 3.81`
- `python3`: `Python 3.15.2`

## Native Bats Tests

- Command: `bats ./tests/git-sed.bats`
- Exit Code: `0`
- Tests Passed: `6`
  - `ok` 1: -h and git-sed --help print usage and exit cleanly
  - `ok` 2: replaces pattern deterministically with stubbed sed and xargs
  - `ok` 3: --commit refuses dirty working tree via git status --porcelain
  - `ok` 4: --commit replaces pattern and records deterministic commit
  - `ok` 5: fails when required sed dependency is missing from PATH
  - `ok` 6: fails when required xargs dependency is missing from PATH

## Isolated Scenario Checks

| Case | Kind | Args | Exit | Passed |
| --- | --- | --- | --- | --- |
| stubbed_sed_xargs_with_flags | success | `git sed --flags g foo bar` | 0 | True |
| commit_flag_creates_deterministic_commit | success | `git sed --commit --flags g foo bar` | 0 | True |
| help_option_prints_usage | success | `git-sed --help` | 0 | True |
| missing_sed_dependency_fails_cleanly | failure | `git sed foo bar` | 1 | True |
| missing_xargs_dependency_fails_cleanly | failure | `git sed foo bar` | 1 | True |
