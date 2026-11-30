# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command reauthor
	export FILTER_BRANCH_SQUELCH_WARNING=1
}

setup() {
	test_util.cd_test

	test_util.git_init
	git config user.name "Initial Name"
	git config user.email "old@example.com"

	printf '%s\n' 'A' > a.txt
	git add a.txt
	GIT_AUTHOR_NAME="Old User" GIT_AUTHOR_EMAIL="old@example.com" \
	GIT_COMMITTER_NAME="Old User" GIT_COMMITTER_EMAIL="old@example.com" \
		git commit -m "Commit A"

	printf '%s\n' 'B' > b.txt
	git add b.txt
	GIT_AUTHOR_NAME="Other User" GIT_AUTHOR_EMAIL="other@example.com" \
	GIT_COMMITTER_NAME="Other User" GIT_COMMITTER_EMAIL="other@example.com" \
		git commit -m "Commit B"

	git checkout -b topic
	printf '%s\n' 'C' > c.txt
	git add c.txt
	GIT_AUTHOR_NAME="Old User" GIT_AUTHOR_EMAIL="old@example.com" \
	GIT_COMMITTER_NAME="Old User" GIT_COMMITTER_EMAIL="old@example.com" \
		git commit -m "Commit C"
	git checkout main
}

@test "rewrites matching old email and leaves unrelated commits and files unchanged" {
	local other_before_oid file_before
	other_before_oid=$(git rev-parse main)
	file_before=$(cat a.txt)

	run git reauthor --old-email old@example.com --correct-email new@example.com --correct-name "New User"
	assert_success

	run git log -1 --format='%an <%ae> | %cn <%ce>' topic
	assert_output "New User <new@example.com> | New User <new@example.com>"

	run git log -1 --format='%an <%ae> | %cn <%ce>' main
	assert_output "Other User <other@example.com> | Other User <other@example.com>"

	run git log -1 --format='%an <%ae> | %cn <%ce>' main~1
	assert_output "New User <new@example.com> | New User <new@example.com>"

	assert [ "$(git rev-parse main)" != "$other_before_oid" ]
	assert [ "$(cat a.txt)" = "$file_before" ]
}

@test "--all --use-config applies local git config and allows --correct-email override" {
	git config user.name "Config Name"
	git config user.email "config@example.com"

	run git reauthor --all --use-config --correct-email override@example.com
	assert_success

	run git log --branches --tags --format='%an <%ae> | %cn <%ce>'
	assert_line "Config Name <override@example.com> | Config Name <override@example.com>"
	refute_line -p "old@example.com"
	refute_line -p "other@example.com"
}

@test "--type author rewrites author while preserving committer identity" {
	run git reauthor --all --correct-name "Author Only" --correct-email author@example.com --type author
	assert_success

	run git log -1 --format='%an <%ae> | %cn <%ce>' main
	assert_output "Author Only <author@example.com> | Other User <other@example.com>"
}

@test "errors and prints usage as git reauthor when target is missing" {
	local head_before
	head_before=$(git rev-parse HEAD)

	run git reauthor --correct-email new@example.com
	assert_failure
	assert_line -p "error: missing target of the rewrite"
	assert_line "usage: git reauthor [<options>]"
	assert [ "$(git rev-parse HEAD)" = "$head_before" ]
}

@test "errors when --all and --old-email are combined" {
	run git reauthor --all --old-email old@example.com --correct-email new@example.com
	assert_failure
	assert_line -p "error: ambiguous target of the rewrite"
}

@test "errors when --use-config is used without configured user values" {
	git config --unset user.name
	git config --unset user.email

	run git reauthor --all --use-config
	assert_failure
	assert_line -p "error: missing correct email and/or name to set"
}
