# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
  test_util.setup_file
}

setup() {
  test_util.cd_test
  shim="$BATS_TEST_TMPDIR/shim"
  mkdir -p "$shim"
  cat > "$shim/git" <<'SH'
#!/usr/bin/env bash
python3 -c 'import json,os,sys; open(os.environ["GIT_ARGS_FILE"], "a").write(json.dumps(sys.argv[1:]) + chr(10))' "$@"
SH
  chmod +x "$shim/git"
  export GIT_ARGS_FILE="$BATS_TEST_TMPDIR/git-args.jsonl"
  PATH="$shim:$PATH"
}

@test "pr passes URLs with spaces and wildcards as one literal argument" {
  url='https://github.com/course work/repo*/pull/42'
  run "$BATS_TEST_DIRNAME/../bin/git-pr" "$url"
  assert_success

  run cat "$GIT_ARGS_FILE"
  assert_success
  assert_line -p '["fetch", "-fu", "https://github.com/course work/repo*.git", "refs/pull/42/head:pr/42"]'
}

@test "pr reports a malformed URL without invoking git" {
  run "$BATS_TEST_DIRNAME/../bin/git-pr" 'https://github.com/course work/repo*'
  assert_failure
  assert_output "https://github.com/course work/repo* doesn't match the pr id pattern."
  [ ! -e "$GIT_ARGS_FILE" ]
}
