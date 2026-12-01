#!/usr/bin/env python3
"""R13-T048 check for git-pr.

Runs the focused Bats suite (`tests/git-pr.bats`), integrity and checkstyle
checks, and isolated temporary-repo scenarios with commits A/B/C, branches
main/topic, and a local bare remote while prepending this checkout's `bin/` to
PATH. Verifies failing invocations, diagnostics, corrected invocations, and
unchanged global Git config. Saves results to `work/R13-T048/results.json`.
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
BATS_FILE = ROOT / "tests" / "git-pr.bats"
MIN_BATS_TESTS = 4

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
    home = tmp / "home"
    home.mkdir()
    env = {
        "HOME": str(home),
        "GIT_CONFIG_GLOBAL": str(git_cfg),
        "GIT_CONFIG_NOSYSTEM": "1",
        "PATH": f"{BIN_DIR}:{os.environ['PATH']}",
    }

    subprocess.run(
        ["git", "init", "--quiet", "--bare", "--initial-branch=main", str(bare)],
        env=env,
        check=True,
    )
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=main", str(repo)],
        env=env,
        check=True,
    )
    git(repo, env, "config", "user.name", "Test User")
    git(repo, env, "config", "user.email", "test@example.com")
    git(repo, env, "remote", "add", "origin", str(bare))

    (repo / "file.txt").write_text("alpha\n")
    git(repo, env, "add", "file.txt")
    git(repo, env, "commit", "-q", "-m", "A: initial commit")

    (repo / "file.txt").write_text("alpha\nbeta\n")
    git(repo, env, "commit", "-q", "-am", "B: update on main")

    git(repo, env, "checkout", "-q", "-b", "topic")
    (repo / "file.txt").write_text("alpha\nbeta\ngamma\n")
    git(repo, env, "commit", "-q", "-am", "C: topic PR commit")

    git(repo, env, "push", "-q", "origin", "main:refs/heads/main")
    git(repo, env, "push", "-q", "origin", "topic:refs/pull/51/head")
    git(repo, env, "push", "-q", "origin", "topic:refs/pull/52/head")
    git(repo, env, "push", "-q", "origin", "topic:refs/pull/52/merge")

    git(repo, env, "checkout", "-q", "main")
    git(
        repo,
        env,
        "config",
        "--local",
        f"url.{bare}.insteadOf",
        "https://github.com/owner/repo.git",
    )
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
    ["./check_integrity.sh", "pr"],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
results["integrity"] = {
    "command": "./check_integrity.sh pr",
    "exit_status": integrity_proc.returncode,
    "stdout": integrity_proc.stdout.strip(),
    "stderr": integrity_proc.stderr.strip(),
}
check("check_integrity.sh pr passes", integrity_proc.returncode == 0, integrity_proc.stderr.strip())

checkstyle_proc = subprocess.run(
    ["python3", "./scripts/checkstyle.py", "bin/git-pr", "tests/git-pr.bats"],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
results["checkstyle"] = {
    "command": "python3 ./scripts/checkstyle.py bin/git-pr tests/git-pr.bats",
    "exit_status": checkstyle_proc.returncode,
    "stdout": checkstyle_proc.stdout.strip(),
}
check("checkstyle passes on git-pr files", checkstyle_proc.returncode == 0, checkstyle_proc.stdout.strip())


def branch_state(repo, env):
    head = git(repo, env, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    branches = git(
        repo, env, "for-each-ref", "refs/heads", "--format=%(refname:short)"
    ).stdout.strip().splitlines()
    return {"head": head, "branches": sorted(branches)}


def run_step(
    repo,
    env,
    case_name,
    args,
    expect_status,
    expect_stderr_substr="",
    expect_head_after=None,
):
    before = branch_state(repo, env)
    proc = git(repo, env, "pr", *args)
    after = branch_state(repo, env)
    record = {
        "case": case_name,
        "args": args,
        "expected_status": expect_status,
        "actual_status": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "before_state": before,
        "after_state": after,
    }
    results["scenarios"].append(record)
    print(
        f"case {case_name}: args={args!r} exit={proc.returncode} "
        f"head {before['head']}->{after['head']} branches={after['branches']}"
    )
    if expect_status == "nonzero":
        check(f"{case_name}: non-zero exit status", proc.returncode != 0, f"got {proc.returncode}")
    else:
        check(
            f"{case_name}: exit status == {expect_status}",
            proc.returncode == expect_status,
            f"got {proc.returncode}",
        )
    if expect_stderr_substr:
        check(
            f"{case_name}: stderr contains {expect_stderr_substr!r}",
            expect_stderr_substr in proc.stderr,
            proc.stderr,
        )
    if expect_head_after is not None:
        check(
            f"{case_name}: HEAD is {expect_head_after!r}",
            after["head"] == expect_head_after,
            f"got {after['head']}",
        )


with tempfile.TemporaryDirectory() as tmp:
    repo, env = setup_temp_repo(pathlib.Path(tmp))
    run_step(
        repo,
        env,
        "missing-pr-number",
        [],
        expect_status=1,
        expect_stderr_substr="pr number required.",
        expect_head_after="main",
    )
    run_step(
        repo,
        env,
        "invalid-issue-url",
        ["https://github.com/owner/repo/issues/51"],
        expect_status=1,
        expect_stderr_substr="Expected <number>",
        expect_head_after="main",
    )
    run_step(
        repo,
        env,
        "missing-merge-ref",
        ["51", "--merge"],
        expect_status="nonzero",
        expect_stderr_substr="retry without --merge",
        expect_head_after="main",
    )
    run_step(
        repo,
        env,
        "corrected-pr-number",
        ["51"],
        expect_status=0,
        expect_head_after="pr/51",
    )
    run_step(
        repo,
        env,
        "corrected-pull-url",
        ["https://github.com/owner/repo/pull/51"],
        expect_status=0,
        expect_head_after="pr/51",
    )
    run_step(
        repo,
        env,
        "merge-ref-available",
        ["origin:52", "--merge"],
        expect_status=0,
        expect_head_after="pr/52",
    )

success_count = sum(1 for s in results["scenarios"] if s["actual_status"] == 0)
failure_count = sum(1 for s in results["scenarios"] if s["actual_status"] != 0)
check("at least one success scenario ran", success_count >= 1, f"got {success_count}")
check("at least one failure scenario ran", failure_count >= 1, f"got {failure_count}")
check("global git config unchanged", global_git_config() == before_config)

results["failures"] = failures
(HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")
print(f"\nSaved {HERE / 'results.json'}")
if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("ALL CHECKS PASSED")
