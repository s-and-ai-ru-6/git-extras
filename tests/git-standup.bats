# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command standup
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'content' > file
	git add file
	git commit -m 'Initial commit'
}

@test "reports non-numeric day ranges as an invalid invocation" {
	printf '%s\n' 'arguments: git standup -d yesterday'
	run git standup -d yesterday
	printf 'exit status: %s\n' "$status"
	assert_failure
	assert_output --partial "Specify a positive number of days with -d"
}

@test "reports non-numeric directory depths as an invalid invocation" {
	printf '%s\n' 'arguments: git standup -m deep'
	run git standup -m deep
	printf 'exit status: %s\n' "$status"
	assert_failure
	assert_output --partial "Specify a non-negative directory depth with -m"
}

@test "corrects the invalid day range with a successful invocation" {
	printf '%s\n' 'arguments: git standup -d 1'
	run git standup -d 1
	printf 'exit status: %s\n' "$status"
	assert_success
}
