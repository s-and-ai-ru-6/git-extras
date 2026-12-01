#!/usr/bin/env python3
"""R13-T047 check for git-obliterate.

Runs the focused Bats suite (`tests/git-obliterate.bats`), integrity and
checkstyle checks, doc-sync assertions, and isolated temporary-repo scenarios
with commits A/B/C, branches main/topic, and a local bare remote while
prepending this checkout's `bin/` to PATH. Saves inputs, expected vs actual
results, and tool versions to `work/R13-T047/results.json`. Exits non-zero if
any assertion fails.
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
BATS_FILE = ROOT / "tests" / "git-obliterate.bats"
MAN_MD = ROOT / "man" / "git-obliterate.md"
MAN_1 = ROOT / "man" / "git-obliterate.1"
MAN_HTML = ROOT / "man" / "git-obliterate.html"
MIN_BATS_TESTS = 6

failures = []
results = {
    "tool_versions": {},
    "bats": {},
    "integrity": {},
    "checkstyle": {},
    "docs": {},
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
    sys_path = os.environ["PATH"]
    env = {
        "HOME": str(tmp / "home"),
        "GIT_CONFIG_GLOBAL": str(git_cfg),
        "GIT_CONFIG_NOSYSTEM": "1",
        "FILTER_BRANCH_SQUELCH_WARNING": "1",
        "PATH": f"{BIN_DIR}:{sys_path}",
    }
    (tmp / "home").mkdir()

    subprocess.run(["git", "init", "--quiet", "--bare", "--initial-branch=main", str(bare)], env=env, check=True)
    subprocess.run(["git", "init", "--quiet", "--initial-branch=main", str(repo)], env=env, check=True)
    git(repo, env, "config", "user.name", "Test User")
    git(repo, env, "config", "user.email", "test@example.com")
    git(repo, env, "remote", "add", "origin", str(bare))

    (repo / "keep.txt").write_text("keep\n")
    git(repo, env, "add", "keep.txt")
    git(repo, env, "commit", "-q", "-m", "A: add keep.txt")

    (repo / ".secret").write_text("secret\n")
    git(repo, env, "add", ".secret")
    git(repo, env, "commit", "-q", "-m", "B: add .secret")

    (repo / "keep.txt").write_text("keep\nv2\n")
    git(repo, env, "commit", "-q", "-am", "C: update keep.txt")

    git(repo, env, "checkout", "-q", "-b", "topic")
    (repo / "topic.secret").write_text("topic-secret\n")
    git(repo, env, "add", "topic.secret")
    git(repo, env, "commit", "-q", "-m", "D: add topic.secret")

    git(repo, env, "push", "-q", "origin", "main", "topic")
    git(repo, env, "checkout", "-q", "main")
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
    ["./check_integrity.sh", "obliterate"],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
results["integrity"] = {
    "command": "./check_integrity.sh obliterate",
    "exit_status": integrity_proc.returncode,
    "stdout": integrity_proc.stdout.strip(),
    "stderr": integrity_proc.stderr.strip(),
}
check("check_integrity.sh obliterate passes", integrity_proc.returncode == 0, integrity_proc.stderr.strip())

checkstyle_proc = subprocess.run(
    ["python3", "./scripts/checkstyle.py", "bin/git-obliterate", "tests/git-obliterate.bats"],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
results["checkstyle"] = {
    "command": "python3 ./scripts/checkstyle.py bin/git-obliterate tests/git-obliterate.bats",
    "exit_status": checkstyle_proc.returncode,
    "stdout": checkstyle_proc.stdout.strip(),
}
check("checkstyle passes on git-obliterate files", checkstyle_proc.returncode == 0, checkstyle_proc.stdout.strip())

md_text = MAN_MD.read_text()
roff_text = MAN_1.read_text()
html_text = MAN_HTML.read_text()
docs_checks = {
    "md_has_example": "git obliterate .secret" in md_text and "git obliterate .secret -- topic ^main" in md_text,
    "md_has_failure_doc": "file required." in md_text,
    "roff_synced": "Ref \\'refs/heads/main\\' was rewritten" in roff_text and "file required\\." in roff_text,
    "html_synced": "Ref 'refs/heads/main' was rewritten" in html_text and "file required." in html_text,
}
results["docs"] = docs_checks
for key, ok in docs_checks.items():
    check(f"docs: {key}", ok)


def run_scenario(
    name,
    args,
    expect_status,
    expect_stdout_substr="",
    expect_stderr_substr="",
    check_branch="main",
    target_file=".secret",
    expect_removed_on_branch=False,
    expect_main_secret_kept=False,
):
    with tempfile.TemporaryDirectory() as tmp:
        repo, env = setup_temp_repo(pathlib.Path(tmp))
        before_log = git(repo, env, "log", "--format=%s", check_branch).stdout.strip().splitlines()
        before_exists = (repo / ".secret").exists()

        proc = git(repo, env, "obliterate", *args)

        after_log = git(repo, env, "log", "--format=%s", check_branch).stdout.strip().splitlines()
        after_target_log = git(repo, env, "log", "--format=%s", check_branch, "--", target_file).stdout.strip().splitlines()
        after_secret_exists = (repo / ".secret").exists()
        after_main_secret_log = git(repo, env, "log", "--format=%s", "main", "--", ".secret").stdout.strip().splitlines()

        record = {
            "case": name,
            "args": args,
            "expected_status": expect_status,
            "actual_status": proc.returncode,
            "stdout_lines": proc.stdout.strip().splitlines(),
            "stderr_lines": proc.stderr.strip().splitlines(),
            "before": {
                "branch": check_branch,
                "log_subjects": before_log,
                "secret_exists": before_exists,
            },
            "after": {
                "branch": check_branch,
                "log_subjects": after_log,
                "target_log_subjects": after_target_log,
                "secret_exists": after_secret_exists,
                "main_secret_log_subjects": after_main_secret_log,
            },
        }
        results["scenarios"].append(record)
        print(
            f"case {name}: args={args!r} exit={proc.returncode} "
            f"before={before_log} after={after_log}"
        )

        check(f"{name}: exit status == {expect_status}", proc.returncode == expect_status, f"got {proc.returncode}")
        if expect_stdout_substr:
            check(f"{name}: stdout contains {expect_stdout_substr!r}", expect_stdout_substr in proc.stdout, proc.stdout)
        if expect_stderr_substr:
            check(f"{name}: stderr contains {expect_stderr_substr!r}", expect_stderr_substr in proc.stderr, proc.stderr)
        if expect_removed_on_branch:
            check(f"{name}: {target_file} removed from {check_branch} history", after_target_log == [], str(after_target_log))
            if target_file == ".secret":
                check(f"{name}: .secret removed from working tree", not after_secret_exists)
        if expect_main_secret_kept:
            check(f"{name}: .secret kept on main", after_main_secret_log == ["B: add .secret"], str(after_main_secret_log))
            check(f"{name}: .secret exists in main working tree", after_secret_exists)


run_scenario(
    name="usage-example-obliterate-all",
    args=[".secret"],
    expect_status=0,
    expect_stdout_substr="Ref 'refs/heads/main' was rewritten",
    check_branch="main",
    target_file=".secret",
    expect_removed_on_branch=True,
)
run_scenario(
    name="range-after-double-dash",
    args=["topic.secret", "--", "topic", "^main"],
    expect_status=0,
    expect_stdout_substr="Ref 'refs/heads/topic' was rewritten",
    check_branch="topic",
    target_file="topic.secret",
    expect_removed_on_branch=True,
    expect_main_secret_kept=True,
)
run_scenario(
    name="missing-file-arg",
    args=[],
    expect_status=1,
    expect_stderr_substr="file required.",
    check_branch="main",
    target_file=".secret",
    expect_main_secret_kept=True,
)
run_scenario(
    name="only-double-dash-and-range",
    args=["--", "main"],
    expect_status=1,
    expect_stderr_substr="file required.",
    check_branch="main",
    target_file=".secret",
    expect_main_secret_kept=True,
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
