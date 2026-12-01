# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command paste
}

setup() {
	test_util.cd_test

	bare_remote="$BATS_TEST_TMPDIR/remote.git"
	git init --bare --initial-branch main "$bare_remote"

	repo_dir="$BATS_TEST_TMPDIR/repo"
	mkdir -p "$repo_dir"
	cd "$repo_dir"

	test_util.git_init
	mkdir -p "dir with spaces"
	printf '%s\n' 'base spaced' > "dir with spaces/my file.txt"
	printf '%s\n' 'base wildcard' > "wild*card.txt"
	printf '%s\n' 'base unrelated match' > "wild1card.txt"
	printf '%s\n' 'base unrelated' > "unrelated.txt"
	git add -- "dir with spaces/my file.txt" "wild*card.txt" "wild1card.txt" "unrelated.txt"
	git commit -m "A: initial files"

	git remote add origin "$bare_remote"
	git push -u origin main

	git switch -c topic
	printf '%s\n' 'topic spaced' >> "dir with spaces/my file.txt"
	printf '%s\n' 'topic wildcard' >> "wild*card.txt"
	git add -- "dir with spaces/my file.txt" "wild*card.txt"
	git commit -m "B: update spaced and literal wildcard files"

	printf '%s\n' 'topic unrelated match' >> "wild1card.txt"
	printf '%s\n' 'topic unrelated' >> "unrelated.txt"
	git add -- "wild1card.txt" "unrelated.txt"
	git commit -m "C: update unrelated files"

	shim_dir="$BATS_TEST_TMPDIR/shim"
	mkdir -p "$shim_dir"
	paste_args_file="$BATS_TEST_TMPDIR/pastebinit-args.json"
	paste_body_file="$BATS_TEST_TMPDIR/pastebinit-stdin.patch"
	export paste_args_file paste_body_file

	cat > "$shim_dir/pastebinit" <<'SH'
#!/usr/bin/env bash
python3 -c 'import json,os,sys; open(os.environ["paste_args_file"], "w").write(json.dumps(sys.argv[1:]))' "$@"
cat > "$paste_body_file"
printf '%s\n' 'https://paste.local/123'
SH
	chmod +x "$shim_dir/pastebinit"
	ORIG_PATH="$PATH"
	PATH="$shim_dir:$PATH"
}

@test "passes @{u} when invoked without arguments" {
	git branch --set-upstream-to=origin/main topic
	run git paste
	assert_success
	assert_output 'https://paste.local/123'

	run cat "$paste_args_file"
	assert_success
	assert_output '["-f", "diff"]'

	run cat "$paste_body_file"
	assert_success
	assert_line -p 'B: update spaced and literal wildcard files'
	assert_line -p 'C: update unrelated files'
}

@test "preserves quoted paths with spaces and literal wildcards without expanding unrelated files" {
	run git paste --subject-prefix='RFC *' main..topic -- 'dir with spaces/my file.txt' ':(literal)wild*card.txt'
	assert_success
	assert_output 'https://paste.local/123'

	run cat "$paste_body_file"
	assert_success
	assert_line -p 'Subject: [RFC *] B: update spaced and literal wildcard files'
	assert_line -p 'dir with spaces/my file.txt'
	assert_line -p 'wild*card.txt'
	refute_line -p 'wild1card.txt'
	refute_line -p 'unrelated.txt'
}

@test "forwards exact argument boundaries to git format-patch without shell expansion" {
	local spy_dir="$BATS_TEST_TMPDIR/spy"
	local git_args_file="$BATS_TEST_TMPDIR/git-args.json"
	mkdir -p "$spy_dir"
	export git_args_file
	REAL_GIT="$(command -v git)"
	export REAL_GIT

	cat > "$spy_dir/git" <<'SH'
#!/usr/bin/env bash
if [ "$1" = "format-patch" ]; then
	python3 -c 'import json,os,sys; open(os.environ["git_args_file"], "w").write(json.dumps(sys.argv[1:]))' "$@"
	printf '%s\n' 'stub patch output'
	exit 0
fi
exec "$REAL_GIT" "$@"
SH
	chmod +x "$spy_dir/git"

	PATH="$spy_dir:$shim_dir:$ORIG_PATH" run git-paste --subject-prefix='RFC *' main..topic -- 'dir with spaces/my file.txt' 'wild*.txt'
	assert_success

	run cat "$git_args_file"
	assert_success
	assert_output '["format-patch", "--stdout", "--subject-prefix=RFC *", "main..topic", "--", "dir with spaces/my file.txt", "wild*.txt"]'
}

@test "fails cleanly when pastebinit is missing" {
	local isolated_dir="$BATS_TEST_TMPDIR/no-pastebinit"
	mkdir -p "$isolated_dir"
	ln -s "$(command -v git)" "$isolated_dir/git"
	local install_bin="$BATS_FILE_TMPDIR/bin"
	PATH="$install_bin:$isolated_dir:/usr/bin:/bin" run git paste -1
	assert_failure
	assert_line -p "To run 'git paste', you need to install pastebinit in your system"
}

@test "fails when no upstream is configured and no arguments are given" {
	run git paste
	assert_failure
	assert_line -p 'no upstream configured'
}
