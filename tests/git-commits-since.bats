# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command commits-since
}

setup() {
	test_util.cd_test

	repo_dir="$BATS_TEST_TMPDIR/repo with spaces"
	mkdir -p "$repo_dir"
	cd "$repo_dir"

	test_util.git_init
	printf '%s\n' 'alpha' > "file with spaces.txt"
	git add "file with spaces.txt"
	git commit -m "Commit A"

	printf '%s\n' 'unrelated' > "unrelated.txt"
	printf '%s\n' 'glob' > "star*.txt"
	git add "unrelated.txt" "star*.txt"
	git commit -m "Commit B"

	git checkout -b topic
	printf '%s\n' 'topic change' > "file with spaces.txt"
	git add "file with spaces.txt"
	git commit -m "Commit C"
}

@test "lists commits since a quoted date inside a path containing spaces" {
	run git commits-since "1 week ago"
	assert_success
	assert_line -p "Commit A"
	assert_line -p "Commit B"
	assert_line -p "Commit C"
}

@test "lists commits since --ref without affecting unrelated files" {
	local unrelated_before
	unrelated_before=$(cat "unrelated.txt")

	run git commits-since --ref main
	assert_success
	assert_line -p "Commit C"
	refute_line -p "Commit A"
	refute_line -p "Commit B"
	assert [ "$(cat "unrelated.txt")" = "$unrelated_before" ]
}

@test "preserves wildcard argument boundary with --ref and rejects bad revision" {
	local unrelated_before
	unrelated_before=$(cat "unrelated.txt")

	run git commits-since --ref '*'
	assert_failure
	assert_line -p "fatal: bad revision '*..HEAD'"
	refute_line -p "unrelated.txt"
	assert [ "$(cat "unrelated.txt")" = "$unrelated_before" ]
}

@test "preserves wildcard argument without shell expansion into filenames" {
	local unrelated_before
	unrelated_before=$(cat "unrelated.txt")

	run git commits-since '*'
	assert_success
	refute_line -p "unrelated.txt"
	refute_line -p "star*.txt"
	assert [ "$(cat "unrelated.txt")" = "$unrelated_before" ]
}

@test "rejects missing --ref argument and mutually exclusive --ref with date" {
	run git commits-since --ref
	assert_failure
	assert_output "error: option --ref requires an argument"

	run git commits-since --ref main yesterday
	assert_failure
	assert_output "error: '--ref <ref>' and '<date>' are mutually exclusive"
}
