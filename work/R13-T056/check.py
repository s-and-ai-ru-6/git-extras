#!/usr/bin/env python3
"""Characterization and regression checks for git-pull-request (R13-T056)."""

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
    """Assemble git-pull-request the same way Makefile / test_util.install_command does."""
    target = bin_dir / "git-pull-request"
    src = REPO_ROOT / "bin" / "git-pull-request"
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


def setup_temp_repo(tmp: Path, stub_bin: Path) -> tuple[Path, Path]:
    repo = tmp / "repo"
    repo.mkdir()
    remote = tmp / "remote.git"

    def git(*args: str, cwd: Path = repo) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
        )

    git("init", "--initial-branch", "main")
    git("config", "user.name", "Test User")
    git("config", "user.email", "test@example.com")
    (repo / "a.txt").write_text("A\n")
    git("add", "a.txt")
    git("commit", "-m", "A")

    subprocess.run(
        ["git", "init", "--bare", "--initial-branch", "main", str(remote)],
        check=True,
        capture_output=True,
        text=True,
    )
    git("remote", "add", "origin", "https://github.com/octocat/hello-world.git")
    git(
        "config",
        "--local",
        f"url.{remote}.insteadOf",
        "https://github.com/octocat/hello-world.git",
    )

    git("checkout", "-b", "topic")
    (repo / "b.txt").write_text("B\n")
    git("add", "b.txt")
    git("commit", "-m", "B")

    stub_bin.mkdir(parents=True, exist_ok=True)
    curl_stub = stub_bin / "curl"
    curl_stub.write_text(
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$@" > "$CURL_CAPTURE_FILE"\n'
        'echo \'{"number": 1}\'\n'
    )
    curl_stub.chmod(0o755)
    return repo, remote


def main() -> int:
    results = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        stub_bin = tmp / "stub_bin"
        build_installed_command(bin_dir)
        repo, remote = setup_temp_repo(tmp, stub_bin)

        base_env = os.environ.copy()
        base_env["GIT_CONFIG_NOSYSTEM"] = "1"
        base_env["GIT_CONFIG_GLOBAL"] = str(tmp / "global_gitconfig")
        base_env["PATH"] = f"{bin_dir}:{stub_bin}:{base_env.get('PATH', '')}"
        base_env.pop("GITHUB_TOKEN", None)

        # Case 1: Missing token (failure edge case)
        p1 = subprocess.run(
            ["git", "pull-request"],
            cwd=repo,
            env=base_env,
            capture_output=True,
            text=True,
        )
        ok1 = (
            p1.returncode != 0
            and "GITHUB_TOKEN or git config git-extras.github-personal-access-token required"
            in p1.stderr
        )
        results.append(
            {
                "case": "missing_token",
                "args": ["git", "pull-request"],
                "expected_exit": "non-zero",
                "actual_exit": p1.returncode,
                "stderr": p1.stderr.strip(),
                "passed": ok1,
            }
        )

        # Case 2: Local upstream '.' (failure edge case)
        subprocess.run(
            ["git", "branch", "--set-upstream-to=main"],
            cwd=repo,
            env=base_env,
            check=True,
            capture_output=True,
        )
        env2 = base_env.copy()
        env2["GITHUB_TOKEN"] = "tok-123"
        p2 = subprocess.run(
            ["git", "pull-request"],
            cwd=repo,
            env=env2,
            capture_output=True,
            text=True,
        )
        ok2 = p2.returncode != 0 and "the upstream should be a remote branch." in p2.stderr
        results.append(
            {
                "case": "local_upstream_rejected",
                "args": ["git", "pull-request"],
                "expected_exit": "non-zero",
                "actual_exit": p2.returncode,
                "stderr": p2.stderr.strip(),
                "passed": ok2,
            }
        )

        # Unset upstream for Case 3
        subprocess.run(
            ["git", "branch", "--unset-upstream"],
            cwd=repo,
            env=base_env,
            check=True,
            capture_output=True,
        )

        # Case 3: Success with default base branch
        capture_file = tmp / "curl_args.txt"
        env3 = base_env.copy()
        env3["GITHUB_TOKEN"] = "tok-123"
        env3["CURL_CAPTURE_FILE"] = str(capture_file)
        p3 = subprocess.run(
            ["git", "pull-request"],
            cwd=repo,
            env=env3,
            input="My title\nMy body\n\n\n",
            capture_output=True,
            text=True,
        )
        captured = capture_file.read_text() if capture_file.exists() else ""
        remote_heads = subprocess.run(
            ["git", "ls-remote", "--heads", str(remote), "topic"],
            capture_output=True,
            text=True,
        ).stdout
        ok3 = (
            p3.returncode == 0
            and "no upstream found, push to origin as default" in p3.stdout
            and '"base": "main"' in captured
            and '"head": "topic"' in captured
            and "refs/heads/topic" in remote_heads
        )
        results.append(
            {
                "case": "success_default_base",
                "args": ["git", "pull-request"],
                "expected_exit": 0,
                "actual_exit": p3.returncode,
                "stdout": p3.stdout.strip(),
                "remote_heads": remote_heads.strip(),
                "passed": ok3,
            }
        )

    assert len(results) >= 2, "Zero-case or insufficient-case run rejected"
    versions = {
        "python": sys.version.split()[0],
        "git": subprocess.check_output(["git", "--version"], text=True).strip(),
        "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0],
    }
    report = {"task": "R13-T056", "versions": versions, "cases": results}
    (WORK_DIR / "results.json").write_text(json.dumps(report, indent=2) + "\n")

    all_passed = all(r["passed"] for r in results)
    print(json.dumps(report, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
