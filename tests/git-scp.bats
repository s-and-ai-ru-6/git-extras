# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command scp
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'hello' > tracked.txt
	git add tracked.txt
	git commit -m 'Initial commit'

	# never created: neither test below should ever touch it
	git remote add fake "$BATS_TEST_TMPDIR/never-created"

	printf '%s\n' 'world' >> tracked.txt
}

@test "dry-run previews the sync without changing anything" {
	run git scp -n fake
	assert_success
	assert_line -p 'tracked.txt'
	assert_line -p 'DRY RUN'

	run git status --short
	assert_line -p 'M tracked.txt'

	run test -e "$BATS_TEST_TMPDIR/never-created"
	assert_failure
}

@test "interactive mode aborts without syncing when declined" {
	run bash -c 'echo n | git scp -i fake'
	assert_success
	assert_line -p 'Aborted, nothing synced.'

	run git status --short
	assert_line -p 'M tracked.txt'

	run test -e "$BATS_TEST_TMPDIR/never-created"
	assert_failure
}

@test "complete documented --verbose usage example syncs file and stages it" {
	local work_repo="$BATS_TEST_TMPDIR/work"
	local staging_dir="$BATS_TEST_TMPDIR/staging-dir"
	mkdir -p "$work_repo" "$staging_dir"
	cd "$work_repo"

	test_util.git_init
	printf '%s\n' 'initial' > app.txt
	git add app.txt
	git commit -m 'Initial commit'
	git remote add staging "$staging_dir"
	printf '%s\n' 'updated' >> app.txt

	run git scp --verbose staging
	assert_success
	assert_line -p 'diff --git a/app.txt b/app.txt'
	assert_line -p '+updated'
	assert_line -p "Pushing to staging ($staging_dir)"
	assert_line -p 'app.txt'

	run cat "$staging_dir/app.txt"
	assert_success
	assert_line -n 0 'initial'
	assert_line -n 1 'updated'

	run git status --short
	assert_success
	assert_output 'M  app.txt'
}

@test "runs configured extras.scp.sanitize hook via --get-all in isolated global config" {
	local work_repo="$BATS_TEST_TMPDIR/sanitize-work"
	local staging_dir="$BATS_TEST_TMPDIR/sanitize-staging"
	local stub_dir="$BATS_TEST_TMPDIR/stubs"
	local hook_log="$BATS_TEST_TMPDIR/dos2unix.log"
	mkdir -p "$work_repo" "$staging_dir" "$stub_dir"
	export hook_log

	cat > "$stub_dir/dos2unix" <<'SH'
#!/usr/bin/env bash
printf '%s\n' "$@" > "$hook_log"
SH
	chmod +x "$stub_dir/dos2unix"

	cd "$work_repo"
	test_util.git_init
	printf '%s\n' 'initial' > app.txt
	git add app.txt
	git commit -m 'Initial commit'
	git remote add staging "$staging_dir"
	git config --global --add extras.scp.sanitize dos2unix
	printf '%s\n' 'sanitized' >> app.txt

	PATH="$stub_dir:$PATH" run git scp staging
	assert_success

	run cat "$hook_log"
	assert_success
	assert_output 'app.txt'
	assert [ -f "$staging_dir/app.txt" ]
}

@test "fails cleanly when remote name is omitted or unknown" {
	run git scp --verbose
	assert_failure
	assert_line -p 'ERROR: Remote name is required'

	run git scp --verbose missing-remote
	assert_failure
	assert_line -p 'Remote missing-remote does not exist in your git config'
}
