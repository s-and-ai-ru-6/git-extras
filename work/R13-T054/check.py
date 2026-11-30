#!/usr/bin/env python3
"""Verification check for R13-T054 (git-commits-since quoted arguments)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TASK_ID = "R13-T054"
COMMAND_NAME = "git-commits-since"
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


def snapshot_files(repo_dir: Path) -> dict[str, str]:
    return {
        name: (repo_dir / name).read_text(encoding="utf-8")
        for name in sorted(os.listdir(repo_dir))
        if (repo_dir / name).is_file()
    }


def setup_temp_repo(base: Path) -> tuple[Path, dict[str, str]]:
    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(base / "global_gitconfig")
    env["PATH"] = f"{REPO_ROOT / 'bin'}{os.pathsep}{env.get('PATH', '')}"

    repo_dir = base / "repo with spaces"
    repo_dir.mkdir(parents=True, exist_ok=True)
    for cmd in [
        ["git", "init", "--initial-branch", "main"],
        ["git", "config", "user.name", "Test User"],
        ["git", "config", "user.email", "test@example.com"],
    ]:
        proc = run_cmd(cmd, repo_dir, env)
        assert proc.returncode == 0, proc.stderr

    (repo_dir / "file with spaces.txt").write_text("commit A\n", encoding="utf-8")
    assert run_cmd(["git", "add", "file with spaces.txt"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "commit", "-m", "Commit A"], repo_dir, env).returncode == 0

    (repo_dir / "unrelated.txt").write_text("keep me untouched\n", encoding="utf-8")
    (repo_dir / "star*.txt").write_text("literal star\n", encoding="utf-8")
    assert run_cmd(["git", "add", "unrelated.txt", "star*.txt"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "commit", "-m", "Commit B"], repo_dir, env).returncode == 0

    assert run_cmd(["git", "checkout", "-b", "topic"], repo_dir, env).returncode == 0
    (repo_dir / "file with spaces.txt").write_text("commit C\n", encoding="utf-8")
    assert run_cmd(["git", "add", "file with spaces.txt"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "commit", "-m", "Commit C"], repo_dir, env).returncode == 0

    return repo_dir, env


def run_bats_suite() -> dict[str, object]:
    proc = subprocess.run(
        ["bats", "./tests/git-commits-since.bats"],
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
        "command": "bats ./tests/git-commits-since.bats",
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

    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, env = setup_temp_repo(Path(tmp))
        before_files = snapshot_files(repo_dir)

        # 1. Success: quoted date inside path with spaces
        args = ["git", "commits-since", "1 week ago"]
        proc = run_cmd(args, repo_dir, env)
        after_files = snapshot_files(repo_dir)
        ok = (
            proc.returncode == 0
            and "Commit A" in proc.stdout
            and "Commit B" in proc.stdout
            and "Commit C" in proc.stdout
            and after_files == before_files
        )
        cases.append({
            "name": "quoted_date_in_path_with_spaces",
            "kind": "success",
            "args": args,
            "cwd": str(repo_dir),
            "expected": {"exit_code": 0, "contains": ["Commit A", "Commit B", "Commit C"], "files_unchanged": True},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"files": before_files},
            "after_state": {"files": after_files},
            "passed": ok,
        })

        # 2. Success: --ref main on topic branch
        args = ["git", "commits-since", "--ref", "main"]
        proc = run_cmd(args, repo_dir, env)
        after_files = snapshot_files(repo_dir)
        ok = (
            proc.returncode == 0
            and "Commit C" in proc.stdout
            and "Commit A" not in proc.stdout
            and "Commit B" not in proc.stdout
            and after_files == before_files
        )
        cases.append({
            "name": "ref_main_lists_only_topic_commit",
            "kind": "success",
            "args": args,
            "cwd": str(repo_dir),
            "expected": {"exit_code": 0, "contains": ["Commit C"], "excludes": ["Commit A", "Commit B"]},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"files": before_files},
            "after_state": {"files": after_files},
            "passed": ok,
        })

        # 3. Failure/Boundary: wildcard in --ref '*' preserves boundary and rejects bad revision
        args = ["git", "commits-since", "--ref", "*"]
        proc = run_cmd(args, repo_dir, env)
        after_files = snapshot_files(repo_dir)
        ok = (
            proc.returncode != 0
            and "bad revision '*..HEAD'" in proc.stderr
            and "unrelated.txt" not in proc.stdout
            and "unrelated.txt" not in proc.stderr
            and after_files == before_files
        )
        cases.append({
            "name": "wildcard_ref_preserves_boundary_and_rejects_bad_revision",
            "kind": "failure",
            "args": args,
            "cwd": str(repo_dir),
            "expected": {"exit_code_nonzero": True, "stderr_contains": "bad revision '*..HEAD'", "files_unchanged": True},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"files": before_files},
            "after_state": {"files": after_files},
            "passed": ok,
        })

        # 4. Failure: mutually exclusive --ref and <date>
        args = ["git", "commits-since", "--ref", "main", "yesterday"]
        proc = run_cmd(args, repo_dir, env)
        after_files = snapshot_files(repo_dir)
        ok = (
            proc.returncode == 1
            and "mutually exclusive" in proc.stderr
            and after_files == before_files
        )
        cases.append({
            "name": "mutually_exclusive_ref_and_date_rejected",
            "kind": "failure",
            "args": args,
            "cwd": str(repo_dir),
            "expected": {"exit_code": 1, "stderr_contains": "mutually exclusive", "files_unchanged": True},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"files": before_files},
            "after_state": {"files": after_files},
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
