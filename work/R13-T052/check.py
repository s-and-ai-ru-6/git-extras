#!/usr/bin/env python3
"""Verification check for R13-T052 (git-delete-branch argument boundaries)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TASK_ID = "R13-T052"
COMMAND_NAME = "git-delete-branch"
REPO_ROOT = Path(__file__).resolve().parents[2]
WORK_DIR = Path(__file__).resolve().parent


def run_cmd(cmd: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, text=True)


def collect_tool_versions() -> dict[str, str]:
    tools = {
        "git": ["git", "--version"],
        "bash": ["bash", "--version"],
        "bats": ["bats", "--version"],
        "make": ["make", "--version"],
        "python3": [sys.executable, "--version"],
    }
    versions: dict[str, str] = {}
    for name, cmd in tools.items():
        proc = subprocess.run(cmd, capture_output=True, text=True)
        out = (proc.stdout or proc.stderr).strip().splitlines()
        versions[name] = out[0] if out else f"exit={proc.returncode}"
    return versions


def list_branches(repo_dir: Path, env: dict[str, str]) -> list[str]:
    proc = run_cmd(["git", "for-each-ref", "--format=%(refname:short)", "refs/heads"], repo_dir, env)
    assert proc.returncode == 0, f"failed to list branches: {proc.stderr}"
    return sorted(line.strip() for line in proc.stdout.splitlines() if line.strip())


def setup_temp_repo(base: Path) -> tuple[Path, Path, dict[str, str]]:
    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(base / "global_gitconfig")
    env["PATH"] = f"{REPO_ROOT / 'bin'}{os.pathsep}{env.get('PATH', '')}"

    remote_dir = base / "remote.git"
    repo_dir = base / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)

    for cmd, wd in [
        (["git", "init", "--bare", "--initial-branch", "main", str(remote_dir)], base),
        (["git", "init", "--initial-branch", "main"], repo_dir),
        (["git", "config", "user.name", "Test User"], repo_dir),
        (["git", "config", "user.email", "test@example.com"], repo_dir),
    ]:
        proc = run_cmd(cmd, wd, env)
        assert proc.returncode == 0, f"setup failed for {cmd}: {proc.stderr}"

    (repo_dir / "a.txt").write_text("commit A\n", encoding="utf-8")
    for cmd in [
        ["git", "add", "a.txt"],
        ["git", "commit", "-m", "Commit A"],
        ["git", "remote", "add", "origin", str(remote_dir)],
        ["git", "push", "-u", "origin", "main"],
        ["git", "checkout", "-b", "topic"],
    ]:
        proc = run_cmd(cmd, repo_dir, env)
        assert proc.returncode == 0, f"setup failed for {cmd}: {proc.stderr}"

    (repo_dir / "b.txt").write_text("commit B\n", encoding="utf-8")
    for cmd in [
        ["git", "add", "b.txt"],
        ["git", "commit", "-m", "Commit B"],
        ["git", "push", "-u", "origin", "topic"],
        ["git", "checkout", "-b", "extra", "main"],
        ["git", "push", "-u", "origin", "extra"],
        ["git", "checkout", "main"],
    ]:
        proc = run_cmd(cmd, repo_dir, env)
        assert proc.returncode == 0, f"setup failed for {cmd}: {proc.stderr}"

    (repo_dir / "c.txt").write_text("commit C\n", encoding="utf-8")
    for cmd in [
        ["git", "add", "c.txt"],
        ["git", "commit", "-m", "Commit C"],
        ["git", "push", "origin", "main"],
    ]:
        proc = run_cmd(cmd, repo_dir, env)
        assert proc.returncode == 0, f"setup failed for {cmd}: {proc.stderr}"

    return repo_dir, remote_dir, env


def run_bats_suite() -> dict[str, object]:
    proc = subprocess.run(
        ["bats", "./tests/git-delete-branch.bats"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )
    tests: list[dict[str, object]] = []
    for line in proc.stdout.splitlines():
        m = re.match(r"^(ok|not ok)\s+(\d+)\s+(.*)$", line)
        if m:
            tests.append({"status": m.group(1), "index": int(m.group(2)), "name": m.group(3)})
    passed = proc.returncode == 0 and len(tests) > 0 and all(t["status"] == "ok" for t in tests)
    return {
        "command": "bats ./tests/git-delete-branch.bats",
        "exit_code": proc.returncode,
        "test_count": len(tests),
        "tests": tests,
        "passed": passed,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def main() -> int:
    bats_result = run_bats_suite()
    cases: list[dict[str, object]] = []

    # 1. Minimum accepted argument list: 1 branch
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, remote_dir, env = setup_temp_repo(Path(tmp))
        before_local = list_branches(repo_dir, env)
        before_remote = list_branches(remote_dir, env)
        args = ["git", "delete-branch", "topic"]
        proc = run_cmd(args, repo_dir, env)
        after_local = list_branches(repo_dir, env)
        after_remote = list_branches(remote_dir, env)
        ok = (
            proc.returncode == 0
            and "topic" not in after_local
            and "topic" not in after_remote
            and "main" in after_local
            and "extra" in after_local
        )
        cases.append({
            "name": "minimum_accepted_single_branch",
            "kind": "success",
            "args": args,
            "expected": {"exit_code": 0, "deleted": ["topic"], "preserved": ["extra", "main"]},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"local_branches": before_local, "remote_branches": before_remote},
            "after_state": {"local_branches": after_local, "remote_branches": after_remote},
            "passed": ok,
        })

    # 2. Optional additional branch argument: multiple branches
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, remote_dir, env = setup_temp_repo(Path(tmp))
        before_local = list_branches(repo_dir, env)
        before_remote = list_branches(remote_dir, env)
        args = ["git", "delete-branch", "topic", "extra"]
        proc = run_cmd(args, repo_dir, env)
        after_local = list_branches(repo_dir, env)
        after_remote = list_branches(remote_dir, env)
        ok = (
            proc.returncode == 0
            and after_local == ["main"]
            and after_remote == ["main"]
        )
        cases.append({
            "name": "optional_additional_branch_arguments",
            "kind": "success",
            "args": args,
            "expected": {"exit_code": 0, "deleted": ["topic", "extra"], "preserved": ["main"]},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"local_branches": before_local, "remote_branches": before_remote},
            "after_state": {"local_branches": after_local, "remote_branches": after_remote},
            "passed": ok,
        })

    # 3. Documented failure: missing required branch argument
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, remote_dir, env = setup_temp_repo(Path(tmp))
        before_local = list_branches(repo_dir, env)
        before_remote = list_branches(remote_dir, env)
        args = ["git", "delete-branch"]
        proc = run_cmd(args, repo_dir, env)
        after_local = list_branches(repo_dir, env)
        after_remote = list_branches(remote_dir, env)
        ok = (
            proc.returncode == 1
            and "branch required." in proc.stderr
            and after_local == before_local
            and after_remote == before_remote
        )
        cases.append({
            "name": "missing_branch_argument_fails",
            "kind": "failure",
            "args": args,
            "expected": {"exit_code": 1, "stderr_contains": "branch required.", "branches_unchanged": True},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"local_branches": before_local, "remote_branches": before_remote},
            "after_state": {"local_branches": after_local, "remote_branches": after_remote},
            "passed": ok,
        })

    # 4. Invalid combination: valid branch followed by empty branch name
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, remote_dir, env = setup_temp_repo(Path(tmp))
        before_local = list_branches(repo_dir, env)
        before_remote = list_branches(remote_dir, env)
        args = ["git", "delete-branch", "topic", ""]
        proc = run_cmd(args, repo_dir, env)
        after_local = list_branches(repo_dir, env)
        after_remote = list_branches(remote_dir, env)
        ok = (
            proc.returncode == 1
            and "branch required." in proc.stderr
            and after_local == before_local
            and after_remote == before_remote
        )
        cases.append({
            "name": "empty_trailing_branch_argument_fails_atomically",
            "kind": "failure",
            "args": args,
            "expected": {"exit_code": 1, "stderr_contains": "branch required.", "branches_unchanged": True},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"local_branches": before_local, "remote_branches": before_remote},
            "after_state": {"local_branches": after_local, "remote_branches": after_remote},
            "passed": ok,
        })

    # 5. Documented edge state: deleting currently checked-out branch fails locally
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, remote_dir, env = setup_temp_repo(Path(tmp))
        before_local = list_branches(repo_dir, env)
        args = ["git", "delete-branch", "main"]
        proc = run_cmd(args, repo_dir, env)
        after_local = list_branches(repo_dir, env)
        ok = (
            proc.returncode != 0
            and "main" in after_local
            and ("cannot delete branch 'main'" in proc.stderr.lower())
        )
        cases.append({
            "name": "checked_out_branch_local_deletion_fails",
            "kind": "failure",
            "args": args,
            "expected": {"exit_code_nonzero": True, "stderr_contains": "cannot delete branch 'main'", "main_preserved": True},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"local_branches": before_local},
            "after_state": {"local_branches": after_local},
            "passed": ok,
        })

    success_count = sum(1 for c in cases if c["kind"] == "success" and c["passed"])
    failure_count = sum(1 for c in cases if c["kind"] == "failure" and c["passed"])
    all_passed = bool(
        bats_result["passed"]
        and len(cases) > 0
        and success_count >= 1
        and failure_count >= 1
        and all(c["passed"] for c in cases)
    )

    report = {
        "task_id": TASK_ID,
        "command": COMMAND_NAME,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "tool_versions": collect_tool_versions(),
        "bats": bats_result,
        "cases": cases,
        "summary": {
            "total_cases": len(cases),
            "passed_cases": sum(1 for c in cases if c["passed"]),
            "success_cases_passed": success_count,
            "failure_cases_passed": failure_count,
            "all_passed": all_passed,
        },
    }

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    (WORK_DIR / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        f"# {TASK_ID} Verification Report (`{COMMAND_NAME}`)",
        "",
        "## Tool Versions",
        "",
        *[f"- `{k}`: `{v}`" for k, v in report["tool_versions"].items()],
        "",
        "## Native Bats Tests",
        "",
        f"- Command: `{bats_result['command']}`",
        f"- Exit Code: `{bats_result['exit_code']}`",
        f"- Tests Passed: `{bats_result['test_count']}`",
        *[f"  - `{t['status']}` {t['index']}: {t['name']}" for t in bats_result["tests"]],
        "",
        "## Isolated Scenario Checks",
        "",
        "| Case | Kind | Args | Exit | Passed |",
        "| --- | --- | --- | --- | --- |",
        *[
            f"| {c['name']} | {c['kind']} | `{' '.join(c['args'])}` | {c['actual']['exit_code']} | {c['passed']} |"
            for c in cases
        ],
        "",
    ]
    (WORK_DIR / "report.md").write_text("\n".join(md_lines), encoding="utf-8")

    print(json.dumps(report["summary"], indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
