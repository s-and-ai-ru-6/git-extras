#!/usr/bin/env python3
"""Verification check for R13-T055 (git-sed environment isolation)."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TASK_ID = "R13-T055"
COMMAND_NAME = "git-sed"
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


def install_temp_command(install_bin: Path) -> None:
    install_bin.mkdir(parents=True, exist_ok=True)
    src_lines = (REPO_ROOT / "bin" / COMMAND_NAME).read_text(encoding="utf-8").splitlines(keepends=True)
    parts = [
        src_lines[0],
        (REPO_ROOT / "helper" / "reset-env").read_text(encoding="utf-8"),
        (REPO_ROOT / "helper" / "git-extra-utility").read_text(encoding="utf-8"),
        (REPO_ROOT / "helper" / "is-git-repo").read_text(encoding="utf-8"),
        "".join(src_lines[1:]),
    ]
    target = install_bin / COMMAND_NAME
    target.write_text("".join(parts), encoding="utf-8")
    target.chmod(0o755)


def make_restricted_bin(target_dir: Path, omit_tool: str) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    for tool in ["bash", "git", "grep", "tr", "mktemp", "rm", "dirname", "basename", "cat", "sed", "xargs"]:
        if tool == omit_tool:
            continue
        found = shutil.which(tool)
        assert found is not None, f"required system tool {tool} not found"
        (target_dir / tool).symlink_to(found)


def setup_temp_repo(base: Path) -> tuple[Path, Path, dict[str, str]]:
    install_bin = base / "bin"
    install_temp_command(install_bin)

    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(base / "global_gitconfig")
    env["PATH"] = f"{install_bin}{os.pathsep}{env.get('PATH', '')}"

    repo_dir = base / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    for cmd in [
        ["git", "init", "--initial-branch", "main"],
        ["git", "config", "user.name", "Test User"],
        ["git", "config", "user.email", "test@example.com"],
    ]:
        assert run_cmd(cmd, repo_dir, env).returncode == 0

    (repo_dir / "tracked.txt").write_text("foo one foo\n", encoding="utf-8")
    (repo_dir / "untracked.txt").write_text("foo untracked\n", encoding="utf-8")
    assert run_cmd(["git", "add", "tracked.txt"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "commit", "-m", "Commit A"], repo_dir, env).returncode == 0

    assert run_cmd(["git", "checkout", "-b", "topic"], repo_dir, env).returncode == 0
    (repo_dir / "tracked.txt").write_text("foo one foo\nfoo two foo\n", encoding="utf-8")
    assert run_cmd(["git", "add", "tracked.txt"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "commit", "-m", "Commit B"], repo_dir, env).returncode == 0

    assert run_cmd(["git", "checkout", "main"], repo_dir, env).returncode == 0
    (repo_dir / "other.txt").write_text("keep\n", encoding="utf-8")
    assert run_cmd(["git", "add", "other.txt"], repo_dir, env).returncode == 0
    assert run_cmd(["git", "commit", "-m", "Commit C"], repo_dir, env).returncode == 0

    return repo_dir, install_bin, env


def run_bats_suite() -> dict[str, object]:
    proc = subprocess.run(
        ["bats", "./tests/git-sed.bats"],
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
        "command": "bats ./tests/git-sed.bats",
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

    # 1. Success with stubbed sed & xargs + --flags
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        repo_dir, _, env = setup_temp_repo(base)
        stub_bin = base / "stub_bin"
        stub_bin.mkdir(parents=True, exist_ok=True)
        stub_log = base / "stub.log"
        real_sed = shutil.which("sed")
        real_xargs = shutil.which("xargs")
        assert real_sed and real_xargs

        for tool, real_path in [("sed", real_sed), ("xargs", real_xargs)]:
            wrapper = stub_bin / tool
            wrapper.write_text(
                f"#!/usr/bin/env bash\nprintf '{tool}:%s\\n' \"$*\" >> \"{stub_log}\"\nexec \"{real_path}\" \"$@\"\n",
                encoding="utf-8",
            )
            wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)

        stub_env = {**env, "PATH": f"{stub_bin}{os.pathsep}{env['PATH']}"}
        before_tracked = (repo_dir / "tracked.txt").read_text(encoding="utf-8")
        before_untracked = (repo_dir / "untracked.txt").read_text(encoding="utf-8")
        args = ["git", "sed", "--flags", "g", "foo", "bar"]
        proc = run_cmd(args, repo_dir, stub_env)
        after_tracked = (repo_dir / "tracked.txt").read_text(encoding="utf-8")
        after_untracked = (repo_dir / "untracked.txt").read_text(encoding="utf-8")
        stub_calls = stub_log.read_text(encoding="utf-8").splitlines() if stub_log.exists() else []
        ok = (
            proc.returncode == 0
            and after_tracked == "bar one bar\n"
            and after_untracked == before_untracked
            and any(line.startswith("sed:") for line in stub_calls)
            and any(line.startswith("xargs:") for line in stub_calls)
        )
        cases.append({
            "name": "stubbed_sed_xargs_with_flags",
            "kind": "success",
            "args": args,
            "expected": {"exit_code": 0, "tracked_txt": "bar one bar\n", "untracked_unchanged": True},
            "actual": {
                "exit_code": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "stub_calls": stub_calls,
            },
            "before_state": {"tracked.txt": before_tracked, "untracked.txt": before_untracked},
            "after_state": {"tracked.txt": after_tracked, "untracked.txt": after_untracked},
            "passed": ok,
        })

    # 2. Success with --commit
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, _, env = setup_temp_repo(Path(tmp))
        (repo_dir / "untracked.txt").unlink()
        head_before = run_cmd(["git", "rev-parse", "HEAD"], repo_dir, env).stdout.strip()
        args = ["git", "sed", "--commit", "--flags", "g", "foo", "bar"]
        proc = run_cmd(args, repo_dir, env)
        head_after = run_cmd(["git", "rev-parse", "HEAD"], repo_dir, env).stdout.strip()
        msg_after = run_cmd(["git", "log", "-1", "--pretty=%s"], repo_dir, env).stdout.strip()
        ok = (
            proc.returncode == 0
            and head_after != head_before
            and msg_after == "replace foo with bar"
            and (repo_dir / "tracked.txt").read_text(encoding="utf-8") == "bar one bar\n"
        )
        cases.append({
            "name": "commit_flag_creates_deterministic_commit",
            "kind": "success",
            "args": args,
            "expected": {"exit_code": 0, "commit_subject": "replace foo with bar"},
            "actual": {"exit_code": proc.returncode, "commit_subject": msg_after, "stdout": proc.stdout},
            "before_state": {"head": head_before},
            "after_state": {"head": head_after},
            "passed": ok,
        })

    # 3. Success: --help
    with tempfile.TemporaryDirectory() as tmp:
        repo_dir, _, env = setup_temp_repo(Path(tmp))
        args = ["git-sed", "--help"]
        proc = run_cmd(args, repo_dir, env)
        ok = proc.returncode == 0 and "usage: git sed" in proc.stdout
        cases.append({
            "name": "help_option_prints_usage",
            "kind": "success",
            "args": args,
            "expected": {"exit_code": 0, "stdout_contains": "usage: git sed"},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {},
            "after_state": {},
            "passed": ok,
        })

    # 4. Missing dependency: sed omitted from restricted PATH
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        repo_dir, install_bin, env = setup_temp_repo(base)
        no_sed = base / "no_sed"
        make_restricted_bin(no_sed, "sed")
        restricted_env = {**env, "PATH": f"{install_bin}{os.pathsep}{no_sed}"}
        before_tracked = (repo_dir / "tracked.txt").read_text(encoding="utf-8")
        args = ["git", "sed", "foo", "bar"]
        proc = run_cmd(args, repo_dir, restricted_env)
        after_tracked = (repo_dir / "tracked.txt").read_text(encoding="utf-8")
        ok = (
            proc.returncode == 1
            and "required command 'sed' not found" in proc.stderr
            and after_tracked == before_tracked
        )
        cases.append({
            "name": "missing_sed_dependency_fails_cleanly",
            "kind": "failure",
            "args": args,
            "expected": {"exit_code": 1, "stderr_contains": "required command 'sed' not found"},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"tracked.txt": before_tracked},
            "after_state": {"tracked.txt": after_tracked},
            "passed": ok,
        })

    # 5. Missing dependency: xargs omitted from restricted PATH
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        repo_dir, install_bin, env = setup_temp_repo(base)
        no_xargs = base / "no_xargs"
        make_restricted_bin(no_xargs, "xargs")
        restricted_env = {**env, "PATH": f"{install_bin}{os.pathsep}{no_xargs}"}
        before_tracked = (repo_dir / "tracked.txt").read_text(encoding="utf-8")
        args = ["git", "sed", "foo", "bar"]
        proc = run_cmd(args, repo_dir, restricted_env)
        after_tracked = (repo_dir / "tracked.txt").read_text(encoding="utf-8")
        ok = (
            proc.returncode == 1
            and "required command 'xargs' not found" in proc.stderr
            and after_tracked == before_tracked
        )
        cases.append({
            "name": "missing_xargs_dependency_fails_cleanly",
            "kind": "failure",
            "args": args,
            "expected": {"exit_code": 1, "stderr_contains": "required command 'xargs' not found"},
            "actual": {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr},
            "before_state": {"tracked.txt": before_tracked},
            "after_state": {"tracked.txt": after_tracked},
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
