# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

bats_require_minimum_version 1.5.0

setup_file() {
	test_util.setup_file
	test_util.install_command mr
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'alpha' > tracked
	git add ./tracked
	git commit -m 'A: initial commit'

	printf '%s\n' 'beta' >> tracked
	git commit -am 'B: update on main'

	git checkout -b topic
	printf '%s\n' 'gamma' >> tracked
	git commit -am 'C: topic MR commit'

	# Local bare "remote" standing in for a real GitLab/Forgejo instance,
	# with a merge-requests ref and a pull ref pointing at the topic commit.
	remote_dir="$BATS_TEST_TMPDIR/remote.git"
	git init --bare --initial-branch main "$remote_dir"
	git push "$remote_dir" main:refs/heads/main
	git push "$remote_dir" topic:refs/merge-requests/51/head
	git push "$remote_dir" topic:refs/pull/51/head

	git checkout main
	git remote add origin "$remote_dir"
}

@test "checks out a merge request by numeric id" {
	run git mr 51
	assert_success
	assert_output --partial "refs/merge-requests/51/head"

	run git rev-parse --abbrev-ref HEAD
	assert_output 'mr/51'

	run git config --get branch.mr/51.merge
	assert_output 'refs/merge-requests/51/head'
}

@test "checks out a merge request by numeric id and explicit remote" {
	run git mr 51 "$remote_dir"
	assert_success
	assert_output --partial "refs/merge-requests/51/head"

	run git rev-parse --abbrev-ref HEAD
	assert_output 'mr/51'
}

@test "checks out a Forgejo/Codeberg pull request by URL" {
	# git-mr only recognizes http(s) URLs, so rewrite the fake Codeberg URL
	# to our local bare "remote" via insteadOf rather than needing a real
	# HTTP(S) endpoint.
	git config --local url."$remote_dir".insteadOf "https://codeberg.org/owner/repository.git"

	run git mr "https://codeberg.org/owner/repository/pulls/51"
	assert_success
	assert_output --partial "refs/pull/51/head"

	run git rev-parse --abbrev-ref HEAD
	assert_output 'mr/51'

	run git config --get branch.mr/51.merge
	assert_output 'refs/pull/51/head'

	run git config --get branch.mr/51.remote
	assert_output 'https://codeberg.org/owner/repository.git'
}

@test "checks out a GitLab merge request by URL" {
	git config --local url."$remote_dir".insteadOf "https://gitlab.example.com/owner/repository.git"

	run git mr "https://gitlab.example.com/owner/repository/merge_requests/51"
	assert_success
	assert_output --partial "refs/merge-requests/51/head"

	run git rev-parse --abbrev-ref HEAD
	assert_output 'mr/51'

	run git config --get branch.mr/51.merge
	assert_output 'refs/merge-requests/51/head'

	run git config --get branch.mr/51.remote
	assert_output 'https://gitlab.example.com/owner/repository.git'
}

@test "prints usage and exits 0 for -h and --help" {
	run git mr -h
	assert_success
	assert_output --partial "Usage: git mr"

	run git-mr --help
	assert_success
	assert_output --partial "Usage: git mr"
}

@test "fails when no mr number or URL is given" {
	run git mr
	assert_failure 1
	assert_output --partial "mr number or URL required. See --help for usage."
}

@test "cleans checked-out mr/* branches" {
	run git mr 51
	assert_success

	git checkout main
	run git mr clean
	assert_success
	assert_output --partial "Deleted branch mr/51"

	run git show-ref --verify --quiet refs/heads/mr/51
	assert_failure
}

@test "propagates failure when merge request ref does not exist" {
	run git mr 999
	assert_failure

	run git show-ref --verify --quiet refs/heads/mr/999
	assert_failure
}

@test "fails outside a git repository" {
	mkdir -p "$BATS_FILE_TMPDIR/non-repo"
	cd "$BATS_FILE_TMPDIR/non-repo"

	run git mr 51
	assert_failure
	assert_output --partial "Not a git repo!"
}
