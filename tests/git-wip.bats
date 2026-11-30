# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command wip
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'a' > tracked
	git add tracked
	git commit -m "Initial commit"
}

@test "commits tracked modifications and untracked files with WIP message" {
	printf '%s\n' 'b' >> tracked
	printf '%s\n' 'u' > untracked

	run git wip
	assert_success

	run git log -1 --pretty=%s
	assert_output "WIP"

	run git show --name-only --format= HEAD
	assert_line "tracked"
	assert_line "untracked"
}

@test "fails when working tree has nothing to commit" {
	run git wip
	assert_failure
	assert_output --partial "nothing to commit"
}
