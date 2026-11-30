# R13-T053 Verification Report (`git-reauthor`)

## Tool Versions

- `git`: `git version 2.55.0`
- `bash`: `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- `bats`: `Bats 1.14.0`
- `make`: `GNU Make 3.81`
- `python3`: `Python 3.15.2`

## Native Bats Tests

- Command: `bats ./tests/git-reauthor.bats`
- Exit Code: `0`
- Tests Passed: `6`
  - `ok` 1: rewrites matching old email and leaves unrelated commits and files unchanged
  - `ok` 2: --all --use-config applies local git config and allows --correct-email override
  - `ok` 3: --type author rewrites author while preserving committer identity
  - `ok` 4: errors and prints usage as git reauthor when target is missing
  - `ok` 5: errors when --all and --old-email are combined
  - `ok` 6: errors when --use-config is used without configured user values

## Isolated Scenario Checks

| Case | Kind | Args | Exit | Passed |
| --- | --- | --- | --- | --- |
| selective_rewrite_preserves_unrelated_commit_and_files | success | `git reauthor --old-email old@example.com --correct-email new@example.com --correct-name New Name` | 0 | True |
| all_with_use_config_and_email_override | success | `git reauthor --all --use-config --correct-email override@example.com` | 0 | True |
| ambiguous_target_rejected_and_state_unchanged | failure | `git reauthor --all --old-email old@example.com --correct-email new@example.com` | 1 | True |
| use_config_without_values_fails_cleanly | failure | `git reauthor --all --use-config` | 1 | True |
