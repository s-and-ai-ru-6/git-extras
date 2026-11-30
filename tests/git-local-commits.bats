# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
  test_util.setup_file
  test_util.install_command local-commits
}

setup() {
  test_util.cd_test
  test_util.git_init
  remote="$BATS_TEST_TMPDIR/upstream.git"
  git init --bare --initial-branch=main "$remote" >/dev/null
  git remote add origin "$remote"
  git commit --allow-empty -m base
  git push --set-upstream origin main >/dev/null

  git clone "$remote" "$BATS_TEST_TMPDIR/upstream-work" >/dev/null
  git -C "$BATS_TEST_TMPDIR/upstream-work" config user.name Test
  git -C "$BATS_TEST_TMPDIR/upstream-work" config user.email test@example.invalid
  git -C "$BATS_TEST_TMPDIR/upstream-work" commit --allow-empty -m upstream-only
  git -C "$BATS_TEST_TMPDIR/upstream-work" push origin main >/dev/null
  git fetch origin >/dev/null

  git commit --allow-empty -m local-only
}

@test "local-commits excludes commits reachable only from its upstream" {
  run git local-commits --format=%s
  assert_success
  assert_output 'local-only'
}
