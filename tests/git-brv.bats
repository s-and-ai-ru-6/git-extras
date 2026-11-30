# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command brv
}

setup() {
	test_util.cd_test

	test_util.git_init
	GIT_COMMITTER_DATE="2020-01-01T00:00:00Z" GIT_AUTHOR_DATE="2020-01-01T00:00:00Z" \
		git commit --allow-empty -m "Commit A"
	git checkout -b topic
	GIT_COMMITTER_DATE="2020-01-02T00:00:00Z" GIT_AUTHOR_DATE="2020-01-02T00:00:00Z" \
		git commit --allow-empty -m "Commit B"
}

@test "fails outside a git repository with diagnostic" {
	cd "$BATS_TEST_TMPDIR"
	mkdir non_repo
	cd non_repo

	run git brv --reverse
	assert_failure
	assert_output --partial "Not a git repo!"
}

@test "lists branches newest first by default and oldest first with --reverse" {
	run git brv
	assert_success
	assert_line --index 0 --partial "topic"
	assert_line --index 1 --partial "main"

	run git brv --reverse
	assert_success
	assert_line --index 0 --partial "main"
	assert_line --index 1 --partial "topic"
}
