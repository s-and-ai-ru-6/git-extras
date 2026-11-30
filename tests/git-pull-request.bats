# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command pull-request
}

setup() {
	test_util.cd_test

	test_util.git_init
	touch ./a
	git add ./a
	git commit -m 'Commit A'

	remote_dir="$BATS_TEST_TMPDIR/remote.git"
	git init --bare --initial-branch main "$remote_dir"
	git remote add origin "https://github.com/octocat/hello-world.git"
	git config --local url."$remote_dir".insteadOf "https://github.com/octocat/hello-world.git"

	git checkout -b topic
	touch ./b
	git add ./b
	git commit -m 'Commit B'

	stub_bin="$BATS_TEST_TMPDIR/stub_bin"
	mkdir -p "$stub_bin"
	cat > "$stub_bin/curl" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$@" > "$CURL_CAPTURE_FILE"
echo '{"number": 1}'
EOF
	chmod +x "$stub_bin/curl"
	export CURL_CAPTURE_FILE="$BATS_TEST_TMPDIR/curl_args.txt"
	PATH="$stub_bin:$PATH"
}

@test "aborts when no GitHub token is configured" {
	unset GITHUB_TOKEN
	run git pull-request
	assert_failure
	assert_output "GITHUB_TOKEN or git config git-extras.github-personal-access-token required"
}

@test "aborts when branch upstream remote is local (.)" {
	export GITHUB_TOKEN="test-token"
	git branch --set-upstream-to=main
	run git pull-request
	assert_failure
	assert_output "the upstream should be a remote branch."
}

@test "pushes current branch and creates PR with default base branch" {
	export GITHUB_TOKEN="test-token"
	run git pull-request <<< $'My PR title\nMy PR body\n\n'
	assert_success
	assert_output --partial "no upstream found, push to origin as default"
	assert_output --partial "create pull-request for octocat/hello-world 'topic'"
	assert_output --partial "base [main]:"

	run git ls-remote --heads "$remote_dir" topic
	assert_success
	assert_output --partial "refs/heads/topic"

	run cat "$CURL_CAPTURE_FILE"
	assert_output --partial "https://api.github.com/repos/octocat/hello-world/pulls"
	assert_output --partial '"title": "My PR title"'
	assert_output --partial '"body": "My PR body"'
	assert_output --partial '"head": "topic"'
	assert_output --partial '"base": "main"'
}

@test "uses git config token, explicit branch arg, and custom base branch" {
	unset GITHUB_TOKEN
	git config --local git-extras.github-personal-access-token "config-token"
	git checkout main

	run git pull-request topic <<< $'Custom title\nCustom body\ndevelop\n123456'
	assert_success
	assert_output --partial "create pull-request for octocat/hello-world 'topic'"

	run cat "$CURL_CAPTURE_FILE"
	assert_output --partial "Authorization: token config-token"
	assert_output --partial "X-GitHub-OTP: 123456"
	assert_output --partial '"head": "topic"'
	assert_output --partial '"base": "develop"'
}
