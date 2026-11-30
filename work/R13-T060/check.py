#!/usr/bin/env python3
"""Regression and mutant-rejection checks for git-wip (R13-T060)."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WORK_DIR = Path(__file__).resolve().parent


def build_installed_command(bin_dir: Path, custom_body: str | None = None) -> Path:
    target = bin_dir / "git-wip"
    src = REPO_ROOT / "bin" / "git-wip"
    lines = src.read_text().splitlines(keepends=True)
    body = custom_body if custom_body is not None else "".join(lines[1:])
    parts = [
        lines[0],
        (REPO_ROOT / "helper" / "reset-env").read_text(),
        (REPO_ROOT / "helper" / "git-extra-utility").read_text(),
        (REPO_ROOT / "helper" / "is-git-repo").read_text(),
        body,
    ]
    target.write_text("".join(parts))
    target.chmod(0o755)
    return target


def init_repo(repo: Path, env: dict) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    for args in [
        ["init", "--initial-branch", "main"],
        ["config", "user.name", "Test User"],
        ["config", "user.email", "test@example.com"],
    ]:
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    (repo / "tracked").write_text("a\n")
    subprocess.run(["git", "add", "tracked"], cwd=repo, env=env, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "Initial commit"],
        cwd=repo,
        env=env,
        check=True,
        capture_output=True,
    )


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        build_installed_command(bin_dir)

        env = os.environ.copy()
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = str(tmp / "global_gitconfig")
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

        # Case 1: Real bin/git-wip commits tracked + untracked files with message "WIP"
        repo1 = tmp / "repo1"
        init_repo(repo1, env)
        (repo1 / "tracked").write_text("a\nb\n")
        (repo1 / "untracked").write_text("u\n")

        p1 = subprocess.run(
            ["git", "wip"], cwd=repo1, env=env, capture_output=True, text=True
        )
        msg1 = subprocess.check_output(
            ["git", "log", "-1", "--pretty=%s"], cwd=repo1, env=env, text=True
        ).strip()
        files1 = subprocess.check_output(
            ["git", "show", "--name-only", "--format=", "HEAD"],
            cwd=repo1,
            env=env,
            text=True,
        ).splitlines()
        ok1 = (
            p1.returncode == 0
            and msg1 == "WIP"
            and "tracked" in files1
            and "untracked" in files1
        )
        results.append(
            {
                "case": "wip_commits_all_including_untracked",
                "args": ["git", "wip"],
                "expected_exit": 0,
                "actual_exit": p1.returncode,
                "commit_subject": msg1,
                "committed_files": files1,
                "passed": ok1,
            }
        )

        # Case 2: Failure on clean working tree
        p2 = subprocess.run(
            ["git", "wip"], cwd=repo1, env=env, capture_output=True, text=True
        )
        ok2 = p2.returncode != 0 and "nothing to commit" in (p2.stdout + p2.stderr)
        results.append(
            {
                "case": "wip_clean_tree_failure",
                "args": ["git", "wip"],
                "expected_exit": "non-zero",
                "actual_exit": p2.returncode,
                "stdout": p2.stdout.strip(),
                "passed": ok2,
            }
        )

        # Case 3: Temporary one-condition mutant (omitting `git add --all`) is rejected
        mutant_bin = tmp / "mutant_bin"
        mutant_bin.mkdir()
        build_installed_command(
            mutant_bin,
            custom_body='git commit --all --message="WIP"\n',
        )
        mutant_env = env.copy()
        mutant_env["PATH"] = f"{mutant_bin}:{os.environ.get('PATH', '')}"

        repo3 = tmp / "repo3"
        init_repo(repo3, mutant_env)
        (repo3 / "tracked").write_text("a\nb\n")
        (repo3 / "untracked").write_text("u\n")

        p3 = subprocess.run(
            ["git", "wip"], cwd=repo3, env=mutant_env, capture_output=True, text=True
        )
        files3 = subprocess.check_output(
            ["git", "show", "--name-only", "--format=", "HEAD"],
            cwd=repo3,
            env=mutant_env,
            text=True,
        ).splitlines()
        mutant_rejected = "untracked" not in files3
        results.append(
            {
                "case": "mutant_omitting_git_add_all_rejected",
                "args": ["git", "wip"],
                "expected_mutant_rejected": True,
                "actual_exit": p3.returncode,
                "committed_files_under_mutant": files3,
                "passed": mutant_rejected,
            }
        )

    assert len(results) >= 2, "Zero-case run rejected"
    versions = {
        "python": sys.version.split()[0],
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0],
    }
    report = {"task": "R13-T060", "versions": versions, "cases": results}
    (WORK_DIR / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    print(json.dumps(report, indent=2))
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
