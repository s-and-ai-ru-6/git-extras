#!/usr/bin/env python3
"""R13-T046 check for git-lock.

Runs the focused Bats suite (`tests/git-lock.bats`), repository integrity and
checkstyle checks, and isolated temporary-repo scenarios with commits A/B/C,
branches main/topic, and a local bare remote while prepending this checkout's
`bin/` to PATH. Saves inputs, expected vs actual results, and tool versions to
`work/R13-T046/results.json`. Exits non-zero if any assertion fails.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BIN_DIR = ROOT / "bin"
BATS_FILE = ROOT / "tests" / "git-lock.bats"
MIN_BATS_TESTS = 6

failures = []
results = {
    "tool_versions": {},
    "bats": {},
    "integrity": {},
    "checkstyle": {},
    "scenarios": [],
}


def check(name, condition, detail=""):
    prefix = "PASS " if condition else "FAIL "
    suffix = f" -- {detail}" if detail and not condition else ""
    print(prefix + name + suffix)
    if not condition:
        failures.append(name)


def version(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except Exception as exc:
        return f"unavailable: {exc}"


def global_git_config():
    out = subprocess.run(
        ["git", "config", "--global", "--list"],
        capture_output=True,
        text=True,
    )
    return out.stdout


def git(cwd, env, *args):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )


def setup_temp_repo(tmp):
    bare = tmp / "remote.git"
    repo = tmp / "repo"
    repo.mkdir()
    git_cfg = tmp / "isolated_gitconfig"
    git_cfg.write_text("")
    env = {
        "HOME": str(tmp / "home"),
        "GIT_CONFIG_GLOBAL": str(git_cfg),
        "GIT_CONFIG_NOSYSTEM": "1",
        "PATH": f"{BIN_DIR}:{os.environ['PATH']}",
    }
    (tmp / "home").mkdir()

    subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(bare)], env=env, check=True)
    subprocess.run(["git", "init", "--quiet", "--initial-branch=main", str(repo)], env=env, check=True)
    git(repo, env, "config", "user.name", "Test User")
    git(repo, env, "config", "user.email", "test@example.com")
    git(repo, env, "remote", "add", "origin", str(bare))

    (repo / "config").mkdir()
    (repo / "config" / "database.yml").write_text("host=localhost\n")
    (repo / "my config.yml").write_text("secret=1\n")
    (repo / "other.txt").write_text("alpha\n")
    git(repo, env, "add", "config/database.yml", "my config.yml", "other.txt")
    git(repo, env, "commit", "-q", "-m", "A: initial commit")

    (repo / "other.txt").write_text("alpha\nbeta\n")
    git(repo, env, "commit", "-q", "-am", "B: update other")

    git(repo, env, "checkout", "-q", "-b", "topic")
    (repo / "other.txt").write_text("alpha\nbeta\ngamma\n")
    git(repo, env, "commit", "-q", "-am", "C: topic commit")

    git(repo, env, "push", "-q", "origin", "main", "topic")
    git(repo, env, "checkout", "-q", "main")
    (repo / "untracked.txt").write_text("local only\n")
    return repo, env


results["tool_versions"] = {
    "git": version(["git", "--version"]),
    "bash": version(["bash", "--version"]),
    "bats": version(["bats", "--version"]),
    "python": sys.version.split()[0],
}

before_config = global_git_config()

check("bats test file exists", BATS_FILE.exists(), str(BATS_FILE))
bats_proc = subprocess.run(
    ["bats", "--tap", str(BATS_FILE)],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
ok_lines = [line for line in bats_proc.stdout.splitlines() if line.startswith("ok ")]
bad_lines = [line for line in bats_proc.stdout.splitlines() if line.startswith("not ok ")]
results["bats"] = {
    "command": f"bats --tap {BATS_FILE.relative_to(ROOT)}",
    "exit_status": bats_proc.returncode,
    "passed": ok_lines,
    "failed": bad_lines,
}
print(f"bats: exit={bats_proc.returncode} passed={len(ok_lines)} failed={len(bad_lines)}")
check("bats exits 0", bats_proc.returncode == 0, bats_proc.stdout[-500:])
check(
    f"at least {MIN_BATS_TESTS} bats tests ran (zero-case run rejected)",
    len(ok_lines) >= MIN_BATS_TESTS,
    f"ran {len(ok_lines)}",
)
check("no bats test failed", not bad_lines, "; ".join(bad_lines))

integrity_proc = subprocess.run(
    ["./check_integrity.sh", "lock"],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
results["integrity"] = {
    "command": "./check_integrity.sh lock",
    "exit_status": integrity_proc.returncode,
    "stdout": integrity_proc.stdout.strip(),
    "stderr": integrity_proc.stderr.strip(),
}
check("check_integrity.sh lock passes", integrity_proc.returncode == 0, integrity_proc.stderr.strip())

checkstyle_proc = subprocess.run(
    ["python3", "./scripts/checkstyle.py", "bin/git-lock", "tests/git-lock.bats"],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
results["checkstyle"] = {
    "command": "python3 ./scripts/checkstyle.py bin/git-lock tests/git-lock.bats",
    "exit_status": checkstyle_proc.returncode,
    "stdout": checkstyle_proc.stdout.strip(),
}
check("checkstyle passes on git-lock files", checkstyle_proc.returncode == 0, checkstyle_proc.stdout.strip())


def run_scenario(
    name,
    args,
    expect_status,
    expect_stderr_substr="",
    expect_ls_before=None,
    expect_ls_after=None,
    edit_after=None,
):
    with tempfile.TemporaryDirectory() as tmp:
        repo, env = setup_temp_repo(pathlib.Path(tmp))
        before_ls = git(repo, env, "ls-files", "-v").stdout.strip().splitlines()
        before_status = git(repo, env, "status", "--short").stdout.strip().splitlines()

        proc = git(repo, env, "lock", *args)

        after_ls = git(repo, env, "ls-files", "-v").stdout.strip().splitlines()
        edited_status = None
        if edit_after is not None:
            target_path, new_text = edit_after
            (repo / target_path).write_text(new_text)
            edited_status = git(repo, env, "status", "--short").stdout.strip().splitlines()
        after_status = git(repo, env, "status", "--short").stdout.strip().splitlines()

        record = {
            "case": name,
            "args": args,
            "expected_status": expect_status,
            "actual_status": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "before_ls_files_v": before_ls,
            "after_ls_files_v": after_ls,
            "before_status_short": before_status,
            "after_status_short": after_status,
            "edited_status_short": edited_status,
        }
        results["scenarios"].append(record)
        print(
            f"case {name}: args={args!r} exit={proc.returncode} "
            f"ls_before={before_ls} ls_after={after_ls}"
        )

        if expect_status == "nonzero":
            check(f"{name}: non-zero exit status", proc.returncode != 0, f"got {proc.returncode}")
        else:
            check(f"{name}: exit status == {expect_status}", proc.returncode == expect_status, f"got {proc.returncode}")

        if expect_stderr_substr:
            check(f"{name}: stderr contains {expect_stderr_substr!r}", expect_stderr_substr in proc.stderr, proc.stderr)
        if expect_ls_before is not None:
            check(f"{name}: before index contains {expect_ls_before!r}", expect_ls_before in before_ls, str(before_ls))
        if expect_ls_after is not None:
            check(f"{name}: after index contains {expect_ls_after!r}", expect_ls_after in after_ls, str(after_ls))
        if edit_after is not None:
            check(f"{name}: local edit hidden from git status", edited_status == ["?? untracked.txt"], str(edited_status))


run_scenario(
    name="lock-tracked-file",
    args=["config/database.yml"],
    expect_status=0,
    expect_ls_before="H config/database.yml",
    expect_ls_after="S config/database.yml",
    edit_after=("config/database.yml", "host=127.0.0.1\n"),
)
run_scenario(
    name="lock-spaced-filename",
    args=["my config.yml"],
    expect_status=0,
    expect_ls_before="H my config.yml",
    expect_ls_after="S my config.yml",
    edit_after=("my config.yml", "secret=changed\n"),
)
run_scenario(
    name="missing-filename",
    args=[],
    expect_status=1,
    expect_stderr_substr="filename required.",
    expect_ls_before="H config/database.yml",
    expect_ls_after="H config/database.yml",
)
run_scenario(
    name="empty-filename",
    args=[""],
    expect_status=1,
    expect_stderr_substr="filename required.",
    expect_ls_before="H config/database.yml",
    expect_ls_after="H config/database.yml",
)
run_scenario(
    name="untracked-file",
    args=["untracked.txt"],
    expect_status="nonzero",
    expect_stderr_substr="Unable to mark file",
    expect_ls_after="H config/database.yml",
)
run_scenario(
    name="nonexistent-file",
    args=["does-not-exist.txt"],
    expect_status="nonzero",
    expect_stderr_substr="Unable to mark file",
    expect_ls_after="H config/database.yml",
)

success_count = sum(1 for s in results["scenarios"] if s["actual_status"] == 0)
failure_count = sum(1 for s in results["scenarios"] if s["actual_status"] != 0)
check("at least one success scenario ran", success_count >= 1, f"got {success_count}")
check("at least one failure/edge scenario ran", failure_count >= 1, f"got {failure_count}")
check("global git config unchanged", global_git_config() == before_config)

results["failures"] = failures
(HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")
print(f"\nSaved {HERE / 'results.json'}")
if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("ALL CHECKS PASSED")
