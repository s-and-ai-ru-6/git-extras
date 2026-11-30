#!/usr/bin/env python3
"""Executable documentation & regression checks for git-squash (R13-T057)."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WORK_DIR = Path(__file__).resolve().parent


def build_installed_command(bin_dir: Path) -> Path:
    target = bin_dir / "git-squash"
    src = REPO_ROOT / "bin" / "git-squash"
    lines = src.read_text().splitlines(keepends=True)
    parts = [
        lines[0],
        (REPO_ROOT / "helper" / "reset-env").read_text(),
        (REPO_ROOT / "helper" / "git-extra-utility").read_text(),
        (REPO_ROOT / "helper" / "is-git-repo").read_text(),
        (REPO_ROOT / "helper" / "has-git-commit").read_text(),
        "".join(lines[1:]),
    ]
    target.write_text("".join(parts))
    target.chmod(0o755)
    return target


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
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
        (repo / "file").write_text("a\n")
        git("add", "file")
        git("commit", "-m", "Commit A")

        git("checkout", "-b", "topic", "main")
        with (repo / "file").open("a") as f:
            f.write("b\n")
        git("add", "file")
        git("commit", "-m", "Commit B")

        with (repo / "file").open("a") as f:
            f.write("c\n")
        git("add", "file")
        git("commit", "-m", "Commit C")

        before_count = git("rev-list", "--count", "main..HEAD").stdout.strip()

        # Case 1: Documented --squash-msg example
        p1 = subprocess.run(
            ["git", "squash", "--squash-msg", "@~2"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
        after_count = git("rev-list", "--count", "main..HEAD").stdout.strip()
        body = git("log", "-1", "--format=%B").stdout.strip()
        ok1 = (
            p1.returncode == 0
            and before_count == "2"
            and after_count == "1"
            and "Commit B" in body
            and "Commit C" in body
            and "[topic " in p1.stdout
        )
        results.append(
            {
                "case": "documented_squash_msg_example",
                "args": ["git", "squash", "--squash-msg", "@~2"],
                "before_commits_on_topic": before_count,
                "after_commits_on_topic": after_count,
                "expected_exit": 0,
                "actual_exit": p1.returncode,
                "stdout": p1.stdout.strip(),
                "commit_body": body,
                "passed": ok1,
            }
        )

        # Case 2: Failure case (--squash-msg with explicit commit message)
        p2 = subprocess.run(
            ["git", "squash", "--squash-msg", "@~1", "explicit"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
        ok2 = (
            p2.returncode != 0
            and "When commit message is given, --squash-msg is not allowed."
            in p2.stderr
        )
        results.append(
            {
                "case": "reject_squash_msg_with_message",
                "args": ["git", "squash", "--squash-msg", "@~1", "explicit"],
                "expected_exit": "non-zero",
                "actual_exit": p2.returncode,
                "stderr": p2.stderr.strip(),
                "passed": ok2,
            }
        )

    assert len(results) >= 2, "Zero-case run rejected"
    versions = {
        "python": sys.version.split()[0],
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0],
    }
    report = {"task": "R13-T057", "versions": versions, "cases": results}
    (WORK_DIR / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    print(json.dumps(report, indent=2))
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
