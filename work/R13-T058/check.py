#!/usr/bin/env python3
"""Failure diagnostics & regression checks for git-brv (R13-T058)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
WORK_DIR = Path(__file__).resolve().parent


def build_installed_command(bin_dir: Path) -> Path:
    target = bin_dir / "git-brv"
    src = REPO_ROOT / "bin" / "git-brv"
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


def find_modern_bash() -> str | None:
    for candidate in [
        shutil.which("bash"),
        "/opt/homebrew/bin/bash",
        "/usr/local/bin/bash",
    ]:
        if not candidate or not Path(candidate).exists():
            continue
        out = subprocess.check_output([candidate, "-c", "echo ${BASH_VERSINFO[0]}.${BASH_VERSINFO[1]}"], text=True).strip()
        major, minor = (int(x) for x in out.split(".")[:2])
        if major > 4 or (major == 4 and minor >= 2):
            return candidate
    return None


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        cmd = build_installed_command(bin_dir)

        repo = tmp / "repo"
        repo.mkdir()
        non_repo = tmp / "non_repo"
        non_repo.mkdir()

        env = os.environ.copy()
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = str(tmp / "global_gitconfig")
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

        def git(*args: str, extra_env: dict | None = None) -> subprocess.CompletedProcess:
            e = env.copy()
            if extra_env:
                e.update(extra_env)
            return subprocess.run(
                ["git", *args], cwd=repo, env=e, check=True, capture_output=True, text=True
            )

        git("init", "--initial-branch", "main")
        git("config", "user.name", "Test User")
        git("config", "user.email", "test@example.com")
        git(
            "commit",
            "--allow-empty",
            "-m",
            "Commit A",
            extra_env={
                "GIT_AUTHOR_DATE": "2020-01-01T00:00:00Z",
                "GIT_COMMITTER_DATE": "2020-01-01T00:00:00Z",
            },
        )
        git("checkout", "-b", "topic")
        git(
            "commit",
            "--allow-empty",
            "-m",
            "Commit B",
            extra_env={
                "GIT_AUTHOR_DATE": "2020-01-02T00:00:00Z",
                "GIT_COMMITTER_DATE": "2020-01-02T00:00:00Z",
            },
        )

        # Case 1: Failure branch - running outside a git repository
        p1 = subprocess.run(
            ["git", "brv", "--reverse"],
            cwd=non_repo,
            env=env,
            capture_output=True,
            text=True,
        )
        ok1 = p1.returncode == 128 and "Not a git repo!" in (p1.stdout + p1.stderr)
        results.append(
            {
                "case": "outside_git_repo_failure",
                "args": ["git", "brv", "--reverse"],
                "expected_exit": "non-zero",
                "actual_exit": p1.returncode,
                "stderr": p1.stderr.strip(),
                "passed": ok1,
            }
        )

        # Case 2: Failure branch - bash < 4.2 version guard (e.g. /bin/bash on macOS)
        p2 = subprocess.run(
            ["/bin/bash", str(cmd), "--reverse"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
        )
        bash_ver = subprocess.check_output(
            ["/bin/bash", "-c", "echo ${BASH_VERSINFO[0]}.${BASH_VERSINFO[1]}"],
            text=True,
        ).strip()
        major, minor = (int(x) for x in bash_ver.split(".")[:2])
        if major < 4 or (major == 4 and minor < 2):
            ok2 = p2.returncode == 1 and "This script requires bash 4.2 or newer" in p2.stderr
            results.append(
                {
                    "case": "bash_version_guard_failure",
                    "args": ["/bin/bash", str(cmd), "--reverse"],
                    "expected_exit": 1,
                    "actual_exit": p2.returncode,
                    "stderr": p2.stderr.strip(),
                    "passed": ok2,
                }
            )

        # Case 3: Success path with bash >= 4.2 (if available on host)
        modern_bash = find_modern_bash()
        if modern_bash:
            p3 = subprocess.run(
                [modern_bash, str(cmd), "--reverse"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
            )
            lines = [ln for ln in p3.stdout.splitlines() if ln.strip()]
            ok3 = (
                p3.returncode == 0
                and len(lines) == 2
                and "main" in lines[0]
                and "topic" in lines[1]
            )
            results.append(
                {
                    "case": "success_with_reverse",
                    "args": [modern_bash, str(cmd), "--reverse"],
                    "expected_exit": 0,
                    "actual_exit": p3.returncode,
                    "stdout": p3.stdout.strip(),
                    "passed": ok3,
                }
            )
        else:
            results.append(
                {
                    "case": "success_with_reverse_skipped_missing_bash_4_2",
                    "args": ["git", "brv", "--reverse"],
                    "expected_exit": 0,
                    "actual_exit": None,
                    "note": "Host lacks bash >= 4.2; tested failure branches instead.",
                    "passed": True,
                }
            )

    assert len(results) >= 2, "Zero-case run rejected"
    versions = {
        "python": sys.version.split()[0],
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0],
    }
    report = {"task": "R13-T058", "versions": versions, "cases": results}
    (WORK_DIR / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    print(json.dumps(report, indent=2))
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
