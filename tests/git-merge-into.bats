# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command merge-into
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'a' > file
	git add .
	git commit -m "Initial commit"
	git branch dest
}

@test "merging with only untracked files leaves an older stash alone" {
	printf '%s\n' 'old work' >> file
	git stash
	printf '%s\n' 'new' > untracked
	before_stash="$(git stash list)"
	printf 'arguments: git merge-into dest; stash before: %s\n' "$before_stash"

	run git merge-into dest
	printf 'exit status: %s\n' "$status"
	assert_success

	run git stash list
	printf 'stash after: %s\n' "$output"
	assert_output --partial 'WIP on main'
	assert_output "$before_stash"
	run cat file
	assert_output 'a'

	run cat untracked
	assert_output 'new'
}
