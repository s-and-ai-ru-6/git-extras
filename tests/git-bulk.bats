# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
  test_util.setup_file
  test_util.install_command bulk
}

setup() {
  test_util.cd_test
  export TERM=xterm
  workspace="$BATS_TEST_TMPDIR/workspace"
  mkdir -p "$workspace/visible" "$workspace/.hidden"
  for repo in "$workspace/visible/repo" "$workspace/.hidden/repo"; do
    mkdir -p "$repo"
    git -C "$repo" init --initial-branch=main >/dev/null
    git -C "$repo" config user.name Test
    git -C "$repo" config user.email test@example.invalid
    git -C "$repo" commit --allow-empty -m fixture >/dev/null
  done
  git bulk --addworkspace test-workspace "$workspace"
}

@test "no-follow-hidden updates visible repositories and preserves hidden repository state" {
  visible_before="$(git -C "$workspace/visible/repo" config --local --get task.marker || true)"
  hidden_before="$(git -C "$workspace/.hidden/repo" config --local --get task.marker || true)"

  run git bulk --no-follow-hidden -w test-workspace config --local task.marker changed
  assert_success

  visible_after="$(git -C "$workspace/visible/repo" config --local --get task.marker)"
  hidden_after="$(git -C "$workspace/.hidden/repo" config --local --get task.marker || true)"
  [ "$visible_before" = "" ]
  [ "$hidden_before" = "" ]
  [ "$visible_after" = "changed" ]
  [ "$hidden_after" = "" ]
}
