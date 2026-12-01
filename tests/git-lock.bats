# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

bats_require_minimum_version 1.5.0

setup_file() {
	test_util.setup_file
	test_util.install_command lock
}

setup() {
	test_util.cd_test

	test_util.git_init
	mkdir -p config
	printf '%s\n' 'host=localhost' > config/database.yml
	printf '%s\n' 'alpha' > other.txt
	git add config/database.yml other.txt
	git commit -m "A: initial commit"

	printf '%s\n' 'beta' >> other.txt
	git commit -am "B: update other"

	git checkout -b topic
	printf '%s\n' 'gamma' >> other.txt
	git commit -am "C: topic commit"
	git checkout main
}

@test "locks a tracked file with --skip-worktree and hides local edits from status" {
	run git ls-files -v config/database.yml
	assert_success
	assert_output 'H config/database.yml'

	run git lock config/database.yml
	assert_success
	assert_output ''

	run git ls-files -v config/database.yml
	assert_success
	assert_output 'S config/database.yml'

	printf '%s\n' 'host=127.0.0.1' > config/database.yml
	run git status --short
	assert_success
	assert_output ''

	run git ls-files -v other.txt
	assert_success
	assert_output 'H other.txt'
}

@test "locks a tracked file whose name contains spaces" {
	printf '%s\n' 'secret=1' > "my config.yml"
	git add "my config.yml"
	git commit -m "Add spaced filename"

	run git lock "my config.yml"
	assert_success
	assert_output ''

	run git ls-files -v "my config.yml"
	assert_success
	assert_output 'S my config.yml'
}

@test "fails with 'filename required.' when no filename is given" {
	run git lock
	assert_failure 1
	assert_output 'filename required.'

	run git ls-files -v config/database.yml
	assert_success
	assert_output 'H config/database.yml'
}

@test "fails with 'filename required.' when an empty filename is given" {
	run git lock ""
	assert_failure 1
	assert_output 'filename required.'

	run git ls-files -v config/database.yml
	assert_success
	assert_output 'H config/database.yml'
}

@test "fails when the target file is untracked or missing" {
	printf '%s\n' 'untracked' > untracked.txt

	run git lock untracked.txt
	assert_failure
	assert_output --partial 'Unable to mark file'

	run git lock does-not-exist.txt
	assert_failure
	assert_output --partial 'Unable to mark file'
}

@test "fails outside a git repository" {
	mkdir -p "$BATS_FILE_TMPDIR/non-repo"
	cd "$BATS_FILE_TMPDIR/non-repo"

	run git lock config/database.yml
	assert_failure
	assert_output --partial 'Not a git repo!'
}
