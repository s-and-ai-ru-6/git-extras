# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command delete-branch
}

setup() {
	test_util.cd_test

	remote_dir="$BATS_TEST_TMPDIR/remote.git"
	git init --bare --initial-branch main "$remote_dir"

	mkdir "$BATS_TEST_TMPDIR/repo"
	cd "$BATS_TEST_TMPDIR/repo"
	test_util.git_init
	printf '%s\n' 'A' > file.txt
	git add file.txt
	git commit -m "Commit A"
	git remote add origin "$remote_dir"
	git push -u origin main

	git checkout -b topic
	printf '%s\n' 'B' > topic.txt
	git add topic.txt
	git commit -m "Commit B"
	git push -u origin topic

	git checkout main
	printf '%s\n' 'C' > main.txt
	git add main.txt
	git commit -m "Commit C"
	git push origin main
}

@test "deletes a single local and remote branch (minimum arguments)" {
	run git delete-branch topic
	assert_success

	run git show-ref --verify --quiet refs/heads/topic
	assert_failure

	run git --git-dir="$remote_dir" show-ref --verify --quiet refs/heads/topic
	assert_failure

	run git show-ref --verify --quiet refs/heads/main
	assert_success
}

@test "deletes multiple branches passed as optional additional arguments" {
	git checkout -b second-topic main
	git push -u origin second-topic
	git checkout main

	run git delete-branch topic second-topic
	assert_success

	run git branch --list
	refute_line -p "topic"
	refute_line -p "second-topic"
	assert_line -p "main"

	run git --git-dir="$remote_dir" branch --list
	refute_line -p "topic"
	refute_line -p "second-topic"
	assert_line -p "main"
}

@test "preserves local upstream when branch remote is '.'" {
	git checkout -b local-child --track main
	git checkout main

	run git delete-branch local-child
	assert_success

	run git show-ref --verify --quiet refs/heads/local-child
	assert_failure
	run git show-ref --verify --quiet refs/heads/main
	assert_success
}

@test "fails when no branch argument is provided" {
	run git delete-branch
	assert_failure
	assert_output "branch required."
}

@test "fails when an empty branch argument is provided without deleting preceding branch" {
	run git delete-branch topic ""
	assert_failure
	assert_output "branch required."

	run git show-ref --verify --quiet refs/heads/topic
	assert_success
}

@test "fails local deletion when branch is checked out" {
	run git delete-branch main
	assert_failure
	assert_line -e "[Cc]annot delete branch 'main'"

	run git show-ref --verify --quiet refs/heads/main
	assert_success
}
