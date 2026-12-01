# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command ignore-io
}

setup() {
	test_util.cd_test
	test_util.git_init
	printf '%s\n' 'base' > app.txt
	git add app.txt
	git commit -m 'A: initial commit'

	export XDG_CACHE_HOME="$BATS_TEST_TMPDIR/xdg-cache"
	mkdir -p "$XDG_CACHE_HOME/git-extras"
	printf '%s\n' 'Global/Vim' 'Python' 'Node' > "$XDG_CACHE_HOME/git-extras/gi_list"

	shim_dir="$BATS_TEST_TMPDIR/shim"
	mkdir -p "$shim_dir"
	cat > "$shim_dir/curl" <<'SH'
#!/usr/bin/env bash
url="${@: -1}"
case "$url" in
	*Global/Vim.gitignore)
		printf '%s\n' '### Vim ###' '*.swp'
		;;
	*Python.gitignore)
		printf '%s\n' '### Python ###' '__pycache__/'
		;;
	*trees/main*)
		printf '%s\n' '{"tree":[{"path":"Global/Vim.gitignore"},{"path":"Python.gitignore"},{"path":"Node.gitignore"}]}'
		;;
	*)
		exit 22
		;;
esac
SH
	chmod +x "$shim_dir/curl"
	ORIG_PATH="$PATH"
	PATH="$shim_dir:$ORIG_PATH"
}

@test "-h and direct --help print usage offline without touching network or cache" {
	rm -rf "$XDG_CACHE_HOME"
	run git ignore-io -h
	assert_success
	assert_line -p 'Usage:'
	assert_line -p '--append'
	assert_line -p '--replace'

	run git-ignore-io --help
	assert_success
	assert_line -p 'Usage:'
}

@test "--list-in-table and --list-alphabetically format cached types offline" {
	run git ignore-io --list-in-table
	assert_success
	assert_line -p 'Global/Vim'
	assert_line -p 'Python'

	run git ignore-io --list-alphabetically
	assert_success
	assert_line -n 0 'Global/Vim'
	assert_line -n 1 'Node'
	assert_line -n 2 'Python'
}

@test "--replace writes .gitignore and cleans up temporary files" {
	printf '%s\n' 'stale' > .gitignore
	run git ignore-io --replace vim python
	assert_success

	run cat .gitignore
	assert_success
	assert_line -p '### Vim ###'
	assert_line -p '### Python ###'
	refute_line -p 'stale'

	run bash -c 'ls .gitignore.tmp.* 2>/dev/null || true'
	assert_output ''
}

@test "--append appends to existing .gitignore and cleans up temporary files" {
	printf '%s\n' 'existing-entry' > .gitignore
	run git ignore-io --append python
	assert_success

	run cat .gitignore
	assert_success
	assert_line -n 0 'existing-entry'
	assert_line -p '### Python ###'

	run bash -c 'ls .gitignore.tmp.* 2>/dev/null || true'
	assert_output ''
}

@test "propagates failure on missing template and leaves existing .gitignore intact" {
	printf '%s\n' 'keep-me' > .gitignore
	run git ignore-io --replace nonexistent-type
	assert_failure
	assert_line -p 'Template not found: nonexistent-type'

	run cat .gitignore
	assert_success
	assert_output 'keep-me'

	run bash -c 'ls .gitignore.tmp.* 2>/dev/null || true'
	assert_output ''
}

@test "fails non-zero on missing type argument or unknown option" {
	run git ignore-io --append
	assert_failure
	assert_line -p 'There should be at least one type'

	run git ignore-io --unknown-flag
	assert_failure
	assert_line -p 'No Such option'
}
