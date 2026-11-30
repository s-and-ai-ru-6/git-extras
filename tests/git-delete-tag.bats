# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
  test_util.setup_file
  test_util.install_command delete-tag
}

setup() {
  test_util.cd_test
  test_util.git_init
  git commit --allow-empty -m base
  git init --bare --initial-branch=main "$BATS_TEST_TMPDIR/remote.git" >/dev/null
  git remote add origin "$BATS_TEST_TMPDIR/remote.git"
  git push --set-upstream origin main >/dev/null
}

@test "delete-tag explains a missing local tag, then removes an existing local and remote tag" {
  run git delete-tag missing-tag
  assert_failure 1
  assert_output "error: local tag 'missing-tag' does not exist; create it or pass an existing tag."

  run git tag --list
  assert_output ''
  run git ls-remote --refs origin refs/tags/missing-tag
  assert_output ''

  git tag v1
  git push origin v1 >/dev/null
  run git delete-tag v1
  assert_success

  run git tag --list
  assert_output ''
  run git ls-remote --refs origin refs/tags/v1
  assert_output ''
}
