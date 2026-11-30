#!/usr/bin/env python3
"""Verification check for R13-T050 (git-browse-ci regression mutation)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TASK_ID = "R13-T050"
COMMAND_NAME = "git-browse-ci"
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


def setup_temp_repo(base: Path, bin_dir: Path) -> tuple[Path, dict[str, str]]:
    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(base / "global_gitconfig")
    env["OSTYPE"] = "darwin"
    env["PATH"] = f"{REPO_ROOT / 'tests' / 'bin'}{os.pathsep}{bin_dir}{os.pathsep}{env.get('PATH', '')}"

    repo_dir = base / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    for cmd in [
        ["git", "init", "--initial-branch", "main"],
        ["git", "config", "user.name", "Test User"],
        ["git", "config", "user.email", "test@example.com"],
    ]:
        assert run_cmd(cmd, repo_dir, env).returncode == 0

    for label in ["A", "B"]:
        (repo_dir / f"{label}.txt").write_text(f"{label}\n", encoding="utf-8")
        assert run_cmd(["git", "add", f"{label}.txt"], repo_dir, env).returncode == 0
        assert run_cmd(["git", "commit", "-m", f"Commit {label}"], repo_dir, env).returncode == 0

    assert run_cmd(["git", "checkout", "-b", "topic"], repo_dir, env).returncode == 0
    (repo_dir / "C.txt").write_text("C\n", encoding="utf-8")
    assert run_cmd(["git", "add", "C.txt"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "commit", "-m", "Commit C"], repo_dir, env).returncode == 0

    assert run_cmd(["git", "remote", "add", "origin", "https://github.com/example/origin-repo"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "remote", "add", "upstream", "https://github.com/example/upstream-repo"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "config", "branch.topic.remote", "upstream"], repo_dir, env).returncode == 0

    return repo_dir, env


def run_bats_suite() -> dict[str, object]:
    proc = subprocess.run(
        ["bats", "./tests/git-browse-ci.bats"],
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
        "command": "bats ./tests/git-browse-ci.bats",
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

    # 1. Success: default remote resolution via --abbrev-ref on branch 'topic'
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        repo_dir, env = setup_temp_repo(base, REPO_ROOT / "bin")
        branch = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo_dir, env).stdout.strip()
        cfg_remote = run_cmd(["git", "config", f"branch.{branch}.remote"], repo_dir, env).stdout.strip()
        args = ["git", "browse-ci"]
        proc = run_cmd(args, repo_dir, env)
        expected_out = "open https://github.com/example/upstream-repo/actions\n"
        ok = proc.returncode == 0 and proc.stdout == expected_out
        cases.append({
            "name": "default_remote_resolves_branch_configured_remote",
            "kind": "success",
            "args": args,
            "expected": {"exit_code": 0, "stdout": expected_out},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"branch": branch, "branch_remote": cfg_remote},
            "after_state": {"branch": branch, "opened_url": proc.stdout.strip()},
            "passed": ok,
        })

    # 2. Failure: unknown remote name fails cleanly
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        repo_dir, env = setup_temp_repo(base, REPO_ROOT / "bin")
        args = ["git", "browse-ci", "nonexistent"]
        proc = run_cmd(args, repo_dir, env)
        ok = proc.returncode != 0 and "No such remote 'nonexistent'" in proc.stderr
        cases.append({
            "name": "unknown_remote_fails",
            "kind": "failure",
            "args": args,
            "expected": {"exit_code_nonzero": True, "stderr_contains": "No such remote 'nonexistent'"},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"remote": "nonexistent"},
            "after_state": {"exit_code": proc.returncode},
            "passed": ok,
        })

    # 3. Temporary one-condition mutant 1: invert `[[ $1 == "" ]]` -> `[[ $1 != "" ]]`
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        mutant_bin = base / "mutant_bin"
        mutant_bin.mkdir(parents=True, exist_ok=True)
        src_text = (REPO_ROOT / "bin" / COMMAND_NAME).read_text(encoding="utf-8")
        mutant_text = src_text.replace('if [[ $1 == "" ]]', 'if [[ $1 != "" ]]', 1)
        assert mutant_text != src_text, "failed to create one-condition mutant 1"
        mutant_cmd = mutant_bin / COMMAND_NAME
        mutant_cmd.write_text(mutant_text, encoding="utf-8")
        mutant_cmd.chmod(0o755)

        repo_dir, env = setup_temp_repo(base, mutant_bin)
        args = ["git", "browse-ci"]
        proc = run_cmd(args, repo_dir, env)
        rejected = not (proc.returncode == 0 and proc.stdout == "open https://github.com/example/upstream-repo/actions\n")
        cases.append({
            "name": "mutant_inverted_empty_arg_condition_rejected",
            "kind": "failure",
            "args": args,
            "expected": {"mutant_rejected": True, "would_not_open_upstream": True},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr, "mutant_rejected": rejected},
            "before_state": {"mutation": 'if [[ $1 == "" ]] -> if [[ $1 != "" ]]'},
            "after_state": {"mutant_rejected": rejected},
            "passed": rejected,
        })

    # 4. Temporary one-condition mutant 2: `--abbrev-ref` stdout discarded (`2> /dev/null || true` -> `&> /dev/null`)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        mutant_bin = base / "mutant_bin"
        mutant_bin.mkdir(parents=True, exist_ok=True)
        src_text = (REPO_ROOT / "bin" / COMMAND_NAME).read_text(encoding="utf-8")
        mutant_text = src_text.replace(
            "branch=$(git rev-parse --abbrev-ref HEAD 2> /dev/null || true)",
            "branch=$(git rev-parse --abbrev-ref HEAD &> /dev/null)",
            1,
        )
        assert mutant_text != src_text, "failed to create one-condition mutant 2"
        mutant_cmd = mutant_bin / COMMAND_NAME
        mutant_cmd.write_text(mutant_text, encoding="utf-8")
        mutant_cmd.chmod(0o755)

        repo_dir, env = setup_temp_repo(base, mutant_bin)
        args = ["git", "browse-ci"]
        proc = run_cmd(args, repo_dir, env)
        rejected = proc.stdout != "open https://github.com/example/upstream-repo/actions\n"
        cases.append({
            "name": "mutant_abbrev_ref_discarded_stdout_rejected",
            "kind": "failure",
            "args": args,
            "expected": {"mutant_rejected": True, "expected_url": "https://github.com/example/upstream-repo/actions"},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr, "mutant_rejected": rejected},
            "before_state": {"mutation": "2> /dev/null || true -> &> /dev/null"},
            "after_state": {"mutant_rejected": rejected},
            "passed": rejected,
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
