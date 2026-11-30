# R13-T054 Verification Report (`git-commits-since`)

## Tool Versions

- `git`: `git version 2.55.0`
- `bash`: `GNU bash, version 5.3.20(1)-release (aarch64-apple-darwin27.0.0)`
- `bats`: `Bats 1.14.0`
- `make`: `GNU Make 3.81`
- `python3`: `Python 3.15.2`

## Native Bats Tests

- Command: `bats ./tests/git-commits-since.bats`
- Exit Code: `0`
- Tests Passed: `5`
  - `ok` 1: lists commits since a quoted date inside a path containing spaces
  - `ok` 2: lists commits since --ref without affecting unrelated files
  - `ok` 3: preserves wildcard argument boundary with --ref and rejects bad revision
  - `ok` 4: preserves wildcard argument without shell expansion into filenames
  - `ok` 5: rejects missing --ref argument and mutually exclusive --ref with date

## Isolated Scenario Checks

| Case | Kind | Args | Exit | Passed |
| --- | --- | --- | --- | --- |
| quoted_date_in_path_with_spaces | success | `git commits-since 1 week ago` | 0 | True |
| ref_main_lists_only_topic_commit | success | `git commits-since --ref main` | 0 | True |
| wildcard_ref_preserves_boundary_and_rejects_bad_revision | failure | `git commits-since --ref *` | 128 | True |
| mutually_exclusive_ref_and_date_rejected | failure | `git commits-since --ref main yesterday` | 1 | True |
