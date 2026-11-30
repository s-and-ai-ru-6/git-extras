# shellcheck shell=bash

source "$BATS_TEST_DIRNAME/test_util.sh"

setup_file() {
	test_util.setup_file
	test_util.install_command sed
}

setup() {
	test_util.cd_test

	test_util.git_init
	printf '%s\n' 'foo one foo' > tracked.txt
	printf '%s\n' 'foo untracked' > untracked.txt
	git add tracked.txt
	git commit -m "Commit A"

	git checkout -b topic
	printf '%s\n' 'foo two foo' >> tracked.txt
	git add tracked.txt
	git commit -m "Commit B"

	git checkout main
	printf '%s\n' 'keep' > other.txt
	git add other.txt
	git commit -m "Commit C"
}

make_restricted_bin() {
	local target_dir="$1"
	local omit_tool="$2"
	local tool tool_path

	mkdir -p "$target_dir"
	for tool in bash git grep tr mktemp rm dirname basename cat sed xargs; do
		if [[ "$tool" = "$omit_tool" ]]; then
			continue
		fi
		tool_path=$(command -v "$tool")
		ln -sf "$tool_path" "$target_dir/$tool"
	done
}

@test "-h and git-sed --help print usage and exit cleanly" {
	run git sed -h
	assert_success
	assert_line -p "usage: git sed"

	run git-sed --help
	assert_success
	assert_line -p "usage: git sed"
}

@test "replaces pattern deterministically with stubbed sed and xargs" {
	local stub_bin="$BATS_TEST_TMPDIR/stub_bin"
	local log_file="$BATS_TEST_TMPDIR/stub.log"
	local real_sed real_xargs
	real_sed=$(command -v sed)
	real_xargs=$(command -v xargs)

	mkdir -p "$stub_bin"
	cat > "$stub_bin/xargs" <<EOF
#!/usr/bin/env bash
printf 'xargs:%s\n' "\$*" >> "$log_file"
exec "$real_xargs" "\$@"
EOF
	cat > "$stub_bin/sed" <<EOF
#!/usr/bin/env bash
printf 'sed:%s\n' "\$*" >> "$log_file"
exec "$real_sed" "\$@"
EOF
	chmod +x "$stub_bin/xargs" "$stub_bin/sed"

	PATH="$stub_bin:$PATH" run git sed --flags g foo bar
	assert_success
	assert_output ""
	assert [ "$(cat tracked.txt)" = "bar one bar" ]
	assert [ "$(cat untracked.txt)" = "foo untracked" ]
	run cat "$log_file"
	assert_line -p "xargs:"
	assert_line -p "sed:"
}

@test "--commit refuses dirty working tree via git status --porcelain" {
	printf '%s\n' 'dirty change' >> tracked.txt
	local head_before
	head_before=$(git rev-parse HEAD)

	run git sed --commit foo bar
	assert_failure
	assert_line -p "you need to commit your changes before running with --commit"
	assert [ "$(git rev-parse HEAD)" = "$head_before" ]
}

@test "--commit replaces pattern and records deterministic commit" {
	rm -f untracked.txt

	run git sed --commit --flags g foo bar
	assert_success
	assert [ "$(cat tracked.txt)" = "bar one bar" ]
	run git log -1 --pretty=%s
	assert_output "replace foo with bar"
}

@test "fails when required sed dependency is missing from PATH" {
	local no_sed_bin="$BATS_TEST_TMPDIR/no_sed_bin"
	make_restricted_bin "$no_sed_bin" "sed"

	PATH="$BATS_FILE_TMPDIR/bin:$no_sed_bin" run git sed foo bar
	assert_failure
	assert_output "error: required command 'sed' not found"
	assert [ "$(cat tracked.txt)" = "foo one foo" ]
}

@test "fails when required xargs dependency is missing from PATH" {
	local no_xargs_bin="$BATS_TEST_TMPDIR/no_xargs_bin"
	make_restricted_bin "$no_xargs_bin" "xargs"

	PATH="$BATS_FILE_TMPDIR/bin:$no_xargs_bin" run git sed foo bar
	assert_failure
	assert_output "error: required command 'xargs' not found"
	assert [ "$(cat tracked.txt)" = "foo one foo" ]
}
