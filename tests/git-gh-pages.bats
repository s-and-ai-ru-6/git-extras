# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

bats_require_minimum_version 1.5.0

setup_file() {
	test_util.setup_file
}

setup() {
	test_util.cd_test
	export GIT_TERMINAL_PROMPT=0

	test_util.git_init
	printf '%s\n' 'v1' > notes.txt
	git add notes.txt
	git commit -m "Initial commit"

	# The command pushes to https://github.com/<user>/<repo>.git. Redirect that
	# to a local bare repository so the test never touches the network.
	REMOTE_ROOT="$BATS_FILE_TMPDIR/remotes"
	REMOTE="$REMOTE_ROOT/alice/repo1.git"
	rm -rf "$REMOTE_ROOT"
	git init --quiet --bare "$REMOTE"
	git config --global url."$REMOTE_ROOT/".insteadOf "https://github.com/"
}

@test "creates gh-pages with index.html, stashes local changes and pushes" {
	printf '%s\n' 'v2' > notes.txt

	run git gh-pages <<< $'alice\nrepo1'
	assert_success
	assert_output --partial 'Complete'

	run git branch --show-current
	assert_output 'gh-pages'
	run cat index.html
	assert_output 'My Page'
	run git config --get remote.origin.url
	assert_output 'https://github.com/alice/repo1.git'
	run git show 'stash@{0}:notes.txt'
	assert_output 'v2'
	run git --git-dir="$REMOTE" log -1 --format=%s gh-pages
	assert_output 'Initial commit'
}

@test "stops before pushing when the gh-pages branch already exists" {
	git branch gh-pages

	run git gh-pages <<< $'alice\nrepo1'
	assert_failure
	assert_output --partial 'already exists'

	[ ! -e index.html ]
	run git remote
	refute_output
	run git --git-dir="$REMOTE" rev-parse --verify --quiet refs/heads/gh-pages
	assert_failure
}

@test "exits with 127 and a clear message when git is not on PATH" {
	mkdir -p "$BATS_TEST_TMPDIR/empty-path"

	run -127 env PATH="$BATS_TEST_TMPDIR/empty-path" /bin/bash "$BATS_TEST_DIRNAME/../bin/git-gh-pages" <<< $'alice\nrepo1'
	assert_output --partial 'git is required'

	[ ! -e index.html ]
	run git remote
	refute_output
}

@test "ignores positional arguments; names come from the prompts" {
	run git gh-pages ignored-user ignored-repo <<< $'alice\nrepo1'
	assert_success

	run git config --get remote.origin.url
	assert_output 'https://github.com/alice/repo1.git'
}
