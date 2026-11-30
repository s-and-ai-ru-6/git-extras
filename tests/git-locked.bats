# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
  test_util.setup_file
  test_util.install_command locked
}

setup() {
  test_util.cd_test
  test_util.git_init
  printf 'tracked\n' > tracked.txt
  git add tracked.txt
  git commit -m 'Initial commit'
}

@test "locked succeeds with no locked files and lists a skip-worktree file" {
  run git locked
  assert_success
  assert_output ''

  git update-index --skip-worktree tracked.txt
  run git locked
  assert_success
  assert_output 'tracked.txt'
}

@test "locked rejects an unsupported optional argument" {
  run git locked tracked.txt
  assert_failure 2
  assert_output 'usage: git locked'
}
