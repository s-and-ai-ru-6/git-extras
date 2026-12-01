# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command stamp
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'content' > file
	git add file
	git commit -m 'Fix timezone bug'
}

@test "appends stamps and replaces only the matching identifier" {
	printf '%s\n' 'arguments: git stamp Issue FOO-123'
	run git stamp Issue FOO-123
	printf 'exit status: %s\n' "$status"
	assert_success

	printf '%s\n' 'arguments: git stamp Review https://reviews.example.test/456'
	run git stamp Review https://reviews.example.test/456
	assert_success

	before_message="$(git log -1 --pretty=%B)"
	printf 'message before replacement: %s\n' "$before_message"
	printf '%s\n' 'arguments: git stamp --replace issue BAR-456'
	run git stamp --replace issue BAR-456
	printf 'exit status: %s\n' "$status"
	assert_success

	run git log -1 --pretty=%B
	printf 'message after replacement: %s\n' "$output"
	assert_output "$(printf 'Fix timezone bug\n\nReview https://reviews.example.test/456\n\nissue BAR-456')"
}

@test "replacement treats the identifier literally and preserves similar identifiers" {
	run git stamp 'Tag.v1' first
	assert_success

	run git stamp TagXv1 preserve
	assert_success

	run git stamp --replace 'Tag.v1' second
	assert_success

	run git log -1 --pretty=%B
	assert_output "$(printf 'Fix timezone bug\n\nTagXv1 preserve\n\nTag.v1 second')"
}
