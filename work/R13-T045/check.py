#!/usr/bin/env python3
"""R13-T045 check for git-gh-pages.

Runs the real Bats tests, then replays the script in an isolated temp
directory with a stubbed `git`, and records inputs, expected vs actual
results and tool versions in this folder. Exits non-zero on any failure.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = ROOT / "bin" / "git-gh-pages"
BATS_FILE = ROOT / "tests" / "git-gh-pages.bats"
MIN_BATS_TESTS = 4

failures = []
results = {"tool_versions": {}, "bats": {}, "scenarios": []}


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f" -- {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def version(cmd):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except Exception as exc:
        return f"unavailable: {exc}"


def global_git_config():
    out = subprocess.run(["git", "config", "--global", "--list"], capture_output=True, text=True)
    return out.stdout


results["tool_versions"] = {
    "git": version(["git", "--version"]),
    "bash": version(["bash", "--version"]),
    "bats": version(["bats", "--version"]),
    "python": sys.version.split()[0],
}

before_config = global_git_config()

check("bats test file exists", BATS_FILE.exists(), str(BATS_FILE))
bats = subprocess.run(["bats", "--tap", str(BATS_FILE)], capture_output=True, text=True)
ok_lines = [l for l in bats.stdout.splitlines() if l.startswith("ok ")]
bad_lines = [l for l in bats.stdout.splitlines() if l.startswith("not ok ")]
results["bats"] = {
    "command": f"bats --tap {BATS_FILE.relative_to(ROOT)}",
    "exit_status": bats.returncode,
    "passed": ok_lines,
    "failed": bad_lines,
}
print(f"bats: exit={bats.returncode} passed={len(ok_lines)} failed={len(bad_lines)}")
check("bats exits 0", bats.returncode == 0, bats.stdout[-500:])
check(f"at least {MIN_BATS_TESTS} bats tests ran (zero-case run rejected)", len(ok_lines) >= MIN_BATS_TESTS)
check("no bats test failed", not bad_lines, "; ".join(bad_lines))

integrity = subprocess.run(["./check_integrity.sh", "gh-pages"], cwd=ROOT, capture_output=True, text=True)
results["integrity"] = {
    "command": "./check_integrity.sh gh-pages",
    "exit_status": integrity.returncode,
    "stdout": integrity.stdout.strip(),
    "stderr": integrity.stderr.strip(),
}
check("check_integrity.sh gh-pages passes", integrity.returncode == 0, integrity.stderr.strip())

checkstyle = subprocess.run(
    ["python3", "./scripts/checkstyle.py", "bin/git-gh-pages", "tests/git-gh-pages.bats"],
    cwd=ROOT,
    capture_output=True,
    text=True,
)
results["checkstyle"] = {
    "command": "python3 ./scripts/checkstyle.py bin/git-gh-pages tests/git-gh-pages.bats",
    "exit_status": checkstyle.returncode,
    "stdout": checkstyle.stdout.strip(),
}
check("checkstyle passes on git-gh-pages files", checkstyle.returncode == 0, checkstyle.stdout.strip())

STUB = '#!/bin/sh\nprintf \'%s\\n\' "$*" >> "$STUB_LOG"\n[ "$1" = "${STUB_FAIL_ON:-}" ] && exit 1\nexit 0\n'


def run_case(name, args, stdin, fail_on, use_stub, expect_status, expect_index, expect_calls):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "home").mkdir()
        (tmp / "work").mkdir()
        (tmp / "empty").mkdir()
        (tmp / "stubs").mkdir()
        stub = tmp / "stubs" / "git"
        stub.write_text(STUB)
        stub.chmod(0o755)
        log = tmp / "git-calls.log"
        env = {
            "HOME": str(tmp / "home"),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "STUB_LOG": str(log),
            "STUB_FAIL_ON": fail_on,
            "PATH": f"{tmp / 'stubs'}:{os.environ['PATH']}" if use_stub else str(tmp / "empty"),
        }
        shell = "bash" if use_stub else "/bin/bash"
        before = sorted(p.name for p in (tmp / "work").iterdir())
        proc = subprocess.run([shell, str(SCRIPT), *args], input=stdin, env=env,
                              cwd=tmp / "work", capture_output=True, text=True)
        after = sorted(p.name for p in (tmp / "work").iterdir())
        calls = log.read_text().splitlines() if log.exists() else []
        index = tmp / "work" / "index.html"
        record = {
            "case": name, "args": args, "stdin": stdin, "stub_fail_on": fail_on,
            "git_stubbed": use_stub, "exit_status": proc.returncode,
            "expected_status": expect_status, "files_before": before, "files_after": after,
            "git_calls": calls, "expected_git_calls": expect_calls,
        }
        results["scenarios"].append(record)
        print(f"case {name}: args={args} exit={proc.returncode} files {before}->{after} calls={calls}")
        status_ok = proc.returncode == expect_status if expect_status is not None else proc.returncode != 0
        check(f"{name}: exit status", status_ok, f"got {proc.returncode}")
        check(f"{name}: index.html presence", index.exists() == expect_index)
        if expect_index:
            check(f"{name}: index.html content", index.read_text().strip() == "My Page")
        check(f"{name}: git calls", calls == expect_calls, str(calls))
        return proc


full = ["stash", "checkout -b gh-pages", "add .", "commit -a -m Initial commit",
        "remote add origin https://github.com/alice/repo1.git", "push -u origin gh-pages"]
inp = "alice\nrepo1\n"
run_case("success", [], inp, "", True, 0, True, full)
run_case("checkout-fails", [], inp, "checkout", True, None, False, ["stash", "checkout -b gh-pages"])
proc = run_case("git-missing", [], inp, "", False, 127, False, [])
check("git-missing: error mentions git", "git" in proc.stderr, proc.stderr)
run_case("args-ignored", ["ignored-user", "ignored-repo"], inp, "", True, 0, True, full)

check("at least one success and one failure scenario ran", len(results["scenarios"]) >= 2)
check("global git config unchanged", global_git_config() == before_config)

results["failures"] = failures
(HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")
print(f"\nSaved {HERE / 'results.json'}")
if failures:
    print(f"{len(failures)} check(s) FAILED")
    sys.exit(1)
print("ALL CHECKS PASSED")
