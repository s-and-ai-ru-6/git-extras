# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command extras
}

setup() {
	test_util.cd_test
	test_util.git_init
	printf '%s\n' 'base' > file.txt
	git add file.txt
	git commit -m 'A: initial commit'

	stub_dir="$BATS_TEST_TMPDIR/stubs"
	mkdir -p "$stub_dir"
	ORIG_PATH="$PATH"
}

@test "reports version with -v and --version" {
	run git extras -v
	assert_success
	assert_output '7.6.0-dev'

	run git extras --version
	assert_success
	assert_output '7.6.0-dev'
}

@test "reports concise usage with -h and direct --help without installed manpages" {
	run git extras -h
	assert_success
	assert_output 'usage: git extras [-v,--version] [-h,--help] [update]'

	run git-extras --help
	assert_success
	assert_output 'usage: git extras [-v,--version] [-h,--help] [update]'
}

@test "resolves default branch from local config --add without touching global config" {
	git config --local --add git-extras.default-branch release-branch
	run bash -c "source '$BATS_TEST_DIRNAME/../helper/git-extra-utility' && git_extra_default_branch"
	assert_success
	assert_output 'release-branch'
}

@test "update succeeds deterministically with stubbed uname and curl" {
	cat > "$stub_dir/uname" <<'SH'
#!/usr/bin/env bash
printf '%s\n' 'Linux'
SH
	cat > "$stub_dir/curl" <<'SH'
#!/usr/bin/env bash
printf 'echo "installed into $PREFIX"\n'
SH
	chmod +x "$stub_dir/uname" "$stub_dir/curl"

	PATH="$stub_dir:$ORIG_PATH" run git extras update
	assert_success
	assert_line -p "installed into $BATS_FILE_TMPDIR"
	assert_line -p '... updated git-extras 7.6.0-dev -> 7.6.0-dev'
}

@test "update fails cleanly when curl dependency is missing" {
	cat > "$stub_dir/uname" <<'SH'
#!/usr/bin/env bash
printf '%s\n' 'Linux'
SH
	chmod +x "$stub_dir/uname"

	local isolated_bin="$BATS_TEST_TMPDIR/isolated-bin"
	mkdir -p "$isolated_bin"
	ln -s "$(command -v git)" "$isolated_bin/git"
	ln -s "$(command -v bash)" "$isolated_bin/bash"

	PATH="$BATS_FILE_TMPDIR/bin:$stub_dir:$isolated_bin" run git extras update
	assert_failure
	assert_line -p 'ERROR: curl is required to update git-extras'
}

@test "update fails cleanly when curl download fails" {
	cat > "$stub_dir/uname" <<'SH'
#!/usr/bin/env bash
printf '%s\n' 'Linux'
SH
	cat > "$stub_dir/curl" <<'SH'
#!/usr/bin/env bash
exit 22
SH
	chmod +x "$stub_dir/uname" "$stub_dir/curl"

	PATH="$stub_dir:$ORIG_PATH" run git extras update
	assert_failure
}

@test "windows update fails cleanly when git dependency is missing" {
	cat > "$stub_dir/uname" <<'SH'
#!/usr/bin/env bash
printf '%s\n' 'MINGW64_NT-10.0'
SH
	chmod +x "$stub_dir/uname"

	local isolated_bin="$BATS_TEST_TMPDIR/isolated-bin"
	mkdir -p "$isolated_bin"
	ln -s "$(command -v bash)" "$isolated_bin/bash"

	PATH="$BATS_FILE_TMPDIR/bin:$stub_dir:$isolated_bin" run git-extras update
	assert_failure
	assert_line -p 'ERROR: git is required to update git-extras'
}
