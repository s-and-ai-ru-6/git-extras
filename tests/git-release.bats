# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command release
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'initial' > file
	git add file
	git commit -m 'Initial commit'

	remote_dir="$BATS_TEST_TMPDIR/remote.git"
	git init --bare --initial-branch main "$remote_dir"
	git remote add origin "$remote_dir"
	git push -u origin main
}

@test "rejects extra positional arguments before creating a release" {
	printf '%s\n' 'arguments: git release 1.0.0 unexpected'
	before_head="$(git rev-parse HEAD)"
	before_tags="$(git tag --list)"

	run git release 1.0.0 unexpected
	printf 'exit status: %s\n' "$status"
	assert_failure
	assert_output --partial "only one release tag may be specified"

	run git tag --list
	printf 'tags before: %s; tags after: %s\n' "$before_tags" "$output"
	assert_output ''

	run git rev-parse HEAD
	printf 'HEAD before: %s; HEAD after: %s\n' "$before_head" "$output"
	assert_output "$before_head"
}

@test "requires a value for options that take an argument" {
	printf '%s\n' 'arguments: git release -m'
	run git release -m
	printf 'exit status: %s\n' "$status"
	assert_failure
	assert_output --partial "option '-m' requires a value"
}

@test "accepts the minimum tag argument and rejects conflicting signing options" {
	printf '%s\n' 'arguments: git release 1.0.0'
	run git release 1.0.0
	printf 'exit status: %s\n' "$status"
	assert_success

	run git tag --list
	printf 'tags after minimum invocation: %s\n' "$output"
	assert_output '1.0.0'

	printf '%s\n' 'arguments: git release -s -u test-key 2.0.0'
	run git release -s -u test-key 2.0.0
	printf 'exit status: %s\n' "$status"
	assert_failure
	assert_output --partial "Please use '-s' OR '-u'"
}

@test "preserves hook argument boundaries after the separator" {
	cat > .git/hooks/pre-release <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > pre-release-args
EOF
	cat > .git/hooks/post-release <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > post-release-args
EOF
	chmod +x .git/hooks/pre-release .git/hooks/post-release

	printf '%s\n' "arguments: git release 1.0.0 -- 'two words' '*'"
	run git release 1.0.0 -- "two words" '*'
	printf 'exit status: %s\n' "$status"
	assert_success

	run cat pre-release-args
	printf 'pre-release hook arguments: %s\n' "$output"
	assert_output "$(printf '1.0.0\ntwo words\n*')"

	run cat post-release-args
	printf 'post-release hook arguments: %s\n' "$output"
	assert_output "$(printf '1.0.0\ntwo words\n*')"
}
