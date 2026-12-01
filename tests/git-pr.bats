# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

bats_require_minimum_version 1.5.0

setup_file() {
	test_util.setup_file
	test_util.install_command pr
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'alpha' > file.txt
	git add file.txt
	git commit -m 'A: initial commit'

	printf '%s\n' 'beta' >> file.txt
	git commit -am 'B: update on main'

	git checkout -b topic
	printf '%s\n' 'gamma' >> file.txt
	git commit -am 'C: topic PR commit'

	remote_dir="$BATS_TEST_TMPDIR/remote.git"
	git init --bare --initial-branch main "$remote_dir"
	git push "$remote_dir" main:refs/heads/main
	git push "$remote_dir" topic:refs/pull/51/head
	git push "$remote_dir" topic:refs/pull/52/head
	git push "$remote_dir" topic:refs/pull/52/merge

	git checkout main
	git remote add origin "$remote_dir"
}

@test "fails with diagnostic when PR number is missing and succeeds once supplied" {
	run git pr
	assert_failure 1
	assert_output --partial 'pr number required.'
	assert_output --partial 'Usage: git pr'

	run git rev-parse --abbrev-ref HEAD
	assert_output 'main'

	run git pr 51
	assert_success
	assert_output --partial 'refs/pull/51/head'

	run git rev-parse --abbrev-ref HEAD
	assert_output 'pr/51'

	run git config --get branch.pr/51.merge
	assert_output 'refs/pull/51/head'

	run git config --get branch.pr/51.remote
	assert_output 'origin'
}

@test "fails with diagnostic on invalid PR pattern and succeeds with pull URL" {
	git config --local url."$remote_dir".insteadOf "https://github.com/owner/repo.git"

	run git pr "https://github.com/owner/repo/issues/51"
	assert_failure 1
	assert_output --partial "doesn't match the pr id pattern."
	assert_output --partial 'Expected <number>'

	run git rev-parse --abbrev-ref HEAD
	assert_output 'main'

	run git pr "https://github.com/owner/repo/pull/51"
	assert_success
	assert_output --partial 'refs/pull/51/head'

	run git rev-parse --abbrev-ref HEAD
	assert_output 'pr/51'

	run git config --get branch.pr/51.remote
	assert_output 'https://github.com/owner/repo.git'
}

@test "fails with troubleshooting hint when --merge ref is absent and succeeds without --merge" {
	run git pr 51 --merge
	assert_failure
	assert_output --partial "failed to fetch 'refs/pull/51/merge' from 'origin'"
	assert_output --partial 'retry without --merge'

	run git show-ref --verify --quiet refs/heads/pr/51
	assert_failure

	run git pr 51
	assert_success

	run git rev-parse --abbrev-ref HEAD
	assert_output 'pr/51'
}

@test "checks out --merge ref when available and cleans pr/* branches" {
	run git pr origin:52 --merge
	assert_success
	assert_output --partial 'refs/pull/52/merge'

	run git rev-parse --abbrev-ref HEAD
	assert_output 'pr/52'

	run git config --get branch.pr/52.merge
	assert_output 'refs/pull/52/merge'

	git checkout main
	run git pr clean
	assert_success
	assert_output --partial 'Deleted branch pr/52'

	run git show-ref --verify --quiet refs/heads/pr/52
	assert_failure
}
