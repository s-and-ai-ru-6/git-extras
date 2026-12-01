# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

bats_require_minimum_version 1.5.0

setup_file() {
	test_util.setup_file
	test_util.install_command obliterate
}

setup() {
	test_util.cd_test
	export FILTER_BRANCH_SQUELCH_WARNING=1

	test_util.git_init
	printf '%s\n' 'keep' > keep.txt
	git add keep.txt
	git commit -m "A: add keep.txt"

	printf '%s\n' 'secret' > .secret
	git add .secret
	git commit -m "B: add .secret"

	printf '%s\n' 'v2' >> keep.txt
	git commit -am "C: update keep.txt"
}

@test "documented usage example: obliterates .secret from history and working tree" {
	run git log --oneline main
	assert_success
	assert_line --partial 'C: update keep.txt'
	assert_line --partial 'B: add .secret'
	assert_line --partial 'A: add keep.txt'

	run git obliterate .secret
	assert_success
	assert_line --partial "rm '.secret'"
	assert_line "Ref 'refs/heads/main' was rewritten"

	run git log --oneline main
	assert_success
	assert_line --partial 'C: update keep.txt'
	assert_line --partial 'A: add keep.txt'
	refute_line --partial 'B: add .secret'

	run git log --oneline -- .secret
	assert_success
	assert_output ''

	[ ! -e .secret ]
}

@test "restricts obliterate to rev-list range after --" {
	git checkout -b topic
	printf '%s\n' 'topic-secret' > topic.secret
	git add topic.secret
	git commit -m "D: add topic.secret"

	run git obliterate topic.secret -- topic ^main
	assert_success
	assert_line --partial "rm 'topic.secret'"
	assert_line "Ref 'refs/heads/topic' was rewritten"

	run git log --oneline topic -- topic.secret
	assert_success
	assert_output ''
	[ ! -e topic.secret ]

	git checkout main
	[ -e .secret ]
	run git log --oneline main -- .secret
	assert_success
	assert_line --partial 'B: add .secret'
}

@test "obliterates multiple files passed before --" {
	printf '%s\n' 'extra' > extra.secret
	git add extra.secret
	git commit -m "D: add extra.secret"

	run git obliterate .secret extra.secret
	assert_success
	assert_line "Ref 'refs/heads/main' was rewritten"

	run git log --oneline main -- .secret extra.secret
	assert_success
	assert_output ''
	[ ! -e .secret ]
	[ ! -e extra.secret ]
}

@test "fails with 'file required.' when no file argument is given" {
	run git obliterate
	assert_failure 1
	assert_output 'file required.'

	[ -e .secret ]
}

@test "fails with 'file required.' when only -- and a range are given" {
	run git obliterate -- main
	assert_failure 1
	assert_output 'file required.'

	[ -e .secret ]
}

@test "fails outside a git repository" {
	mkdir -p "$BATS_FILE_TMPDIR/non-repo"
	cd "$BATS_FILE_TMPDIR/non-repo"

	run git obliterate .secret
	assert_failure
	assert_output --partial 'Not a git repo!'
}
