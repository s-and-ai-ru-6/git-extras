#!/usr/bin/env python3
"""Repeatable test entry point for git-missing (R13-T059)."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WORK_DIR = Path(__file__).resolve().parent


def build_installed_command(bin_dir: Path) -> Path:
    target = bin_dir / "git-missing"
    src = REPO_ROOT / "bin" / "git-missing"
    lines = src.read_text().splitlines(keepends=True)
    parts = [
        lines[0],
        (REPO_ROOT / "helper" / "reset-env").read_text(),
        (REPO_ROOT / "helper" / "git-extra-utility").read_text(),
        (REPO_ROOT / "helper" / "is-git-repo").read_text(),
        "".join(lines[1:]),
    ]
    target.write_text("".join(parts))
    target.chmod(0o755)
    return target


def main() -> int:
    results = []
    temp_path_checked = None
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        temp_path_checked = tmp
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        build_installed_command(bin_dir)

        repo = tmp / "repo"
        repo.mkdir()
        env = os.environ.copy()
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = str(tmp / "global_gitconfig")
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

        def git(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(
                ["git", *args],
                cwd=repo,
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )

        git("init", "--initial-branch", "main")
        git("config", "user.name", "Test User")
        git("config", "user.email", "test@example.com")
        git("commit", "--allow-empty", "-m", "Commit A")

        git("checkout", "-b", "topic")
        git("commit", "--allow-empty", "-m", "Commit B")

        git("checkout", "main")
        git("checkout", "-b", "side")
        git("commit", "--allow-empty", "-m", "Commit C")
        git("checkout", "main")
        git("merge", "--no-ff", "-m", "Merge side", "side")

        # Case 1: Success with --no-merges
        p1 = subprocess.run(
            ["git", "missing", "main", "topic", "--no-merges"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
        ok1 = (
            p1.returncode == 0
            and "Commit B" in p1.stdout
            and "Commit C" in p1.stdout
            and "Merge side" not in p1.stdout
        )
        results.append(
            {
                "case": "missing_with_no_merges",
                "args": ["git", "missing", "main", "topic", "--no-merges"],
                "expected_exit": 0,
                "actual_exit": p1.returncode,
                "stdout": p1.stdout.strip(),
                "passed": ok1,
            }
        )

        # Case 2: Failure when no branch is provided alongside --no-merges
        p2 = subprocess.run(
            ["git", "missing", "--no-merges"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
        ok2 = p2.returncode == 1 and "error: at least one branch required" in p2.stderr
        results.append(
            {
                "case": "missing_no_branch_failure",
                "args": ["git", "missing", "--no-merges"],
                "expected_exit": 1,
                "actual_exit": p2.returncode,
                "stderr": p2.stderr.strip(),
                "passed": ok2,
            }
        )

        # Case 3: Failure when no arguments are provided
        p3 = subprocess.run(
            ["git", "missing"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
        ok3 = p3.returncode == 1 and "usage: git missing" in p3.stderr
        results.append(
            {
                "case": "missing_no_args_usage_failure",
                "args": ["git", "missing"],
                "expected_exit": 1,
                "actual_exit": p3.returncode,
                "stderr": p3.stderr.strip(),
                "passed": ok3,
            }
        )

    assert not temp_path_checked.exists(), "Temporary directory was not cleaned up"
    assert len(results) >= 2, "Zero-case run rejected"
    versions = {
        "python": sys.version.split()[0],
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0],
    }
    report = {
        "task": "R13-T059",
        "temp_cleaned_up": not temp_path_checked.exists(),
        "versions": versions,
        "cases": results,
    }
    (WORK_DIR / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    print(json.dumps(report, indent=2))
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
