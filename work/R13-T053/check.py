#!/usr/bin/env python3
"""Verification check for R13-T053 (git-reauthor state transitions)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TASK_ID = "R13-T053"
COMMAND_NAME = "git-reauthor"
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


def snapshot_state(repo_dir: Path, env: dict[str, str]) -> dict[str, object]:
    refs_proc = run_cmd(
        ["git", "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads", "refs/tags"],
        repo_dir,
        env,
    )
    assert refs_proc.returncode == 0, refs_proc.stderr
    log_proc = run_cmd(
        ["git", "log", "--branches", "--tags", "--format=%H|%s|%an|%ae|%cn|%ce"],
        repo_dir,
        env,
    )
    assert log_proc.returncode == 0, log_proc.stderr
    files = {
        f: (repo_dir / f).read_text(encoding="utf-8")
        for f in sorted(os.listdir(repo_dir))
        if (repo_dir / f).is_file()
    }
    return {
        "refs": sorted(refs_proc.stdout.splitlines()),
        "commits": log_proc.stdout.splitlines(),
        "files": files,
    }


def setup_temp_repo(base: Path) -> tuple[Path, dict[str, str]]:
    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(base / "global_gitconfig")
    env["PATH"] = f"{REPO_ROOT / 'bin'}{os.pathsep}{env.get('PATH', '')}"
    env["FILTER_BRANCH_SQUELCH_WARNING"] = "1"

    repo_dir = base / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    for cmd in [
        ["git", "init", "--initial-branch", "main"],
        ["git", "config", "user.name", "Config User"],
        ["git", "config", "user.email", "config@example.com"],
    ]:
        proc = run_cmd(cmd, repo_dir, env)
        assert proc.returncode == 0, proc.stderr

    # Commit A on main (target old email)
    (repo_dir / "a.txt").write_text("alpha\n", encoding="utf-8")
    run_cmd(["git", "add", "a.txt"], repo_dir, env)
    c_env = {
        **env,
        "GIT_AUTHOR_NAME": "Old Name",
        "GIT_AUTHOR_EMAIL": "old@example.com",
        "GIT_COMMITTER_NAME": "Old Name",
        "GIT_COMMITTER_EMAIL": "old@example.com",
    }
    assert run_cmd(["git", "commit", "-m", "Commit A"], repo_dir, c_env).returncode == 0

    # Commit B on main (unrelated author/email)
    (repo_dir / "b.txt").write_text("beta\n", encoding="utf-8")
    run_cmd(["git", "add", "b.txt"], repo_dir, env)
    o_env = {
        **env,
        "GIT_AUTHOR_NAME": "Unrelated Author",
        "GIT_AUTHOR_EMAIL": "unrelated@example.com",
        "GIT_COMMITTER_NAME": "Unrelated Author",
        "GIT_COMMITTER_EMAIL": "unrelated@example.com",
    }
    assert run_cmd(["git", "commit", "-m", "Commit B"], repo_dir, o_env).returncode == 0

    # Commit C on topic branch (target old email)
    assert run_cmd(["git", "checkout", "-b", "topic"], repo_dir, env).returncode == 0
    (repo_dir / "c.txt").write_text("gamma\n", encoding="utf-8")
    run_cmd(["git", "add", "c.txt"], repo_dir, env)
    assert run_cmd(["git", "commit", "-m", "Commit C"], repo_dir, c_env).returncode == 0
    assert run_cmd(["git", "checkout", "main"], repo_dir, env).returncode == 0

    return repo_dir, env


def run_bats_suite() -> dict[str, object]:
    proc = subprocess.run(
        ["bats", "./tests/git-reauthor.bats"],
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
        "command": "bats ./tests/git-reauthor.bats",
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

    # 1. Selective rewrite with --old-email, --correct-email, --correct-name
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, env = setup_temp_repo(Path(tmp))
        before = snapshot_state(repo_dir, env)
        args = [
            "git",
            "reauthor",
            "--old-email",
            "old@example.com",
            "--correct-email",
            "new@example.com",
            "--correct-name",
            "New Name",
        ]
        proc = run_cmd(args, repo_dir, env)
        after = snapshot_state(repo_dir, env)

        after_by_subject = {c.split("|")[1]: c.split("|") for c in after["commits"]}
        ok = (
            proc.returncode == 0
            and after_by_subject["Commit A"][2:6] == ["New Name", "new@example.com", "New Name", "new@example.com"]
            and after_by_subject["Commit C"][2:6] == ["New Name", "new@example.com", "New Name", "new@example.com"]
            and after_by_subject["Commit B"][2:6] == [
                "Unrelated Author",
                "unrelated@example.com",
                "Unrelated Author",
                "unrelated@example.com",
            ]
            and after["files"] == before["files"]
        )
        cases.append({
            "name": "selective_rewrite_preserves_unrelated_commit_and_files",
            "kind": "success",
            "args": args,
            "expected": {
                "exit_code": 0,
                "rewritten_commits": ["Commit A", "Commit C"],
                "unchanged_commit_identity": "Commit B (Unrelated Author <unrelated@example.com>)",
                "files_unchanged": True,
            },
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": before,
            "after_state": after,
            "passed": ok,
        })

    # 2. Full rewrite using --all and --use-config with --correct-email override
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, env = setup_temp_repo(Path(tmp))
        before = snapshot_state(repo_dir, env)
        args = ["git", "reauthor", "--all", "--use-config", "--correct-email", "override@example.com"]
        proc = run_cmd(args, repo_dir, env)
        after = snapshot_state(repo_dir, env)
        identities = [c.split("|")[2:6] for c in after["commits"]]
        ok = (
            proc.returncode == 0
            and all(i == ["Config User", "override@example.com", "Config User", "override@example.com"] for i in identities)
            and after["files"] == before["files"]
        )
        cases.append({
            "name": "all_with_use_config_and_email_override",
            "kind": "success",
            "args": args,
            "expected": {
                "exit_code": 0,
                "all_commits_identity": "Config User <override@example.com>",
                "files_unchanged": True,
            },
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": before,
            "after_state": after,
            "passed": ok,
        })

    # 3. Documented failure: ambiguous target (--all + --old-email)
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, env = setup_temp_repo(Path(tmp))
        before = snapshot_state(repo_dir, env)
        args = ["git", "reauthor", "--all", "--old-email", "old@example.com", "--correct-email", "new@example.com"]
        proc = run_cmd(args, repo_dir, env)
        after = snapshot_state(repo_dir, env)
        ok = (
            proc.returncode == 1
            and "ambiguous target of the rewrite" in proc.stderr
            and "usage: git reauthor [<options>]" in proc.stdout
            and after == before
        )
        cases.append({
            "name": "ambiguous_target_rejected_and_state_unchanged",
            "kind": "failure",
            "args": args,
            "expected": {
                "exit_code": 1,
                "stderr_contains": "ambiguous target of the rewrite",
                "usage_prefix": "usage: git reauthor [<options>]",
                "state_unchanged": True,
            },
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": before,
            "after_state": after,
            "passed": ok,
        })

    # 4. Documented edge/failure: --use-config without configured user values
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, env = setup_temp_repo(Path(tmp))
        assert run_cmd(["git", "config", "--unset", "user.name"], repo_dir, env).returncode == 0
        assert run_cmd(["git", "config", "--unset", "user.email"], repo_dir, env).returncode == 0
        before = snapshot_state(repo_dir, env)
        args = ["git", "reauthor", "--all", "--use-config"]
        proc = run_cmd(args, repo_dir, env)
        after = snapshot_state(repo_dir, env)
        ok = (
            proc.returncode == 1
            and "missing correct email and/or name to set" in proc.stderr
            and after == before
        )
        cases.append({
            "name": "use_config_without_values_fails_cleanly",
            "kind": "failure",
            "args": args,
            "expected": {
                "exit_code": 1,
                "stderr_contains": "missing correct email and/or name to set",
                "state_unchanged": True,
            },
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": before,
            "after_state": after,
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
