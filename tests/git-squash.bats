# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command squash
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'a' > file
	printf '%s\n' 'a' > other
	git add .
	git commit -m "Initial commit"
	git checkout -b feature
	printf '%s\n' 'b' >> file
	git commit -am "b"
	printf '%s\n' 'c' >> file
	git commit -am "c"
	printf '%s\n' 'not ready' >> other
}

@test "squashing a branch does not commit unstaged changes" {
	git checkout main
	run git squash feature "squashed"
	assert_success

	run git diff --name-only
	assert_output 'other'
	run git show --name-only --format= HEAD
	assert_output 'file'
}

@test "squashing commits on the current branch does not commit unstaged changes" {
	run git squash HEAD~2 "squashed"
	assert_success

	run git diff --name-only
	assert_output 'other'
	run git show --name-only --format= HEAD
	assert_output 'file'
}

@test "documented --squash-msg example squashes commits and concatenates messages" {
	git checkout -q main
	git checkout -q -b topic main
	printf 'b\n' >> file
	git add file
	git commit -q -m "Commit B"
	printf 'c\n' >> file
	git add file
	git commit -q -m "Commit C"

	run git squash --squash-msg @~2
	assert_success
	assert_output --partial "[topic "
	assert_output --partial "Commit B"

	run git rev-list --count main..HEAD
	assert_output '1'

	run git log -1 --format=%B
	assert_output $'Commit B\n\nCommit C'
}

@test "rejects --squash-msg when commit message is also given" {
	run git squash --squash-msg HEAD~2 "explicit message"
	assert_failure
	assert_output "When commit message is given, --squash-msg is not allowed."
}
