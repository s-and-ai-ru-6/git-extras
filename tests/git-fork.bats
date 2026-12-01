# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command fork
}

setup() {
	test_util.cd_test

	test_util.git_init
	export GITHUB_TOKEN=test-token
	mkdir -p "$BATS_TEST_TMPDIR/bin"
	cat > "$BATS_TEST_TMPDIR/bin/curl" <<'EOF'
#!/usr/bin/env bash
exit 1
EOF
	chmod +x "$BATS_TEST_TMPDIR/bin/curl"
	PATH="$BATS_TEST_TMPDIR/bin:$PATH"
}

@test "reports a failed GitHub fork request without contacting GitHub" {
	before_branch="$(git branch --show-current)"
	before_remotes="$(git remote -v)"
	printf '%s\n' 'arguments: git fork https://github.com/upstream/project.git (stdin: test-user)'
	run bash -c 'printf "test-user\n" | git fork https://github.com/upstream/project.git'
	printf 'exit status: %s\n' "$status"
	assert_failure
	assert_output --partial 'fork failed; check the repository URL, token, and access'

	after_branch="$(git branch --show-current)"
	after_remotes="$(git remote -v)"
	printf 'branch before: %s; branch after: %s\n' "$before_branch" "$after_branch"
	printf 'remotes before: %s; remotes after: %s\n' "$before_remotes" "$after_remotes"
	[ "$before_branch" = "$after_branch" ]
	[ "$before_remotes" = "$after_remotes" ]
}
