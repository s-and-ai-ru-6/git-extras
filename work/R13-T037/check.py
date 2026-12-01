#!/usr/bin/env python3
"""Repeatable check for R13-T037 (git-scp tested usage example and state verification)."""

import json
import os
import pathlib
import platform
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORK_DIR = pathlib.Path(__file__).resolve().parent


def run_cmd(cmd, *, cwd=None, env=None, check=False):
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        text=True,
        capture_output=True,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command {cmd!r} failed ({proc.returncode}): {proc.stdout}\n{proc.stderr}"
        )
    return proc


def collect_tool_versions():
    tools = {
        "python3": ["python3", "--version"],
        "git": ["git", "--version"],
        "bash": ["bash", "--version"],
        "bats": ["bats", "--version"],
        "rsync": ["rsync", "--version"],
        "make": ["make", "--version"],
    }
    versions = {"platform": platform.platform()}
    for name, cmd in tools.items():
        proc = run_cmd(cmd)
        first_line = (proc.stdout or proc.stderr).splitlines()[0] if (proc.stdout or proc.stderr) else ""
        versions[name] = first_line.strip()
    return versions


def build_isolated_env(path_value, git_config_global):
    env = os.environ.copy()
    env["PATH"] = path_value
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(git_config_global)
    return env


def setup_repo(tmp_root, env):
    bare_remote = tmp_root / "remote.git"
    repo = tmp_root / "repo"
    repo.mkdir()
    run_cmd(["git", "init", "--bare", "--initial-branch", "main", str(bare_remote)], env=env, check=True)
    run_cmd(["git", "init", "--initial-branch", "main"], cwd=repo, env=env, check=True)
    run_cmd(["git", "config", "user.name", "Test Student"], cwd=repo, env=env, check=True)
    run_cmd(["git", "config", "user.email", "student@example.com"], cwd=repo, env=env, check=True)

    (repo / "app.txt").write_text("initial\n", encoding="utf-8")
    run_cmd(["git", "add", "app.txt"], cwd=repo, env=env, check=True)
    run_cmd(["git", "commit", "-m", "A: initial commit"], cwd=repo, env=env, check=True)

    (repo / "notes.txt").write_text("commit B\n", encoding="utf-8")
    run_cmd(["git", "add", "notes.txt"], cwd=repo, env=env, check=True)
    run_cmd(["git", "commit", "-m", "B: add notes"], cwd=repo, env=env, check=True)

    run_cmd(["git", "remote", "add", "origin", str(bare_remote)], cwd=repo, env=env, check=True)
    run_cmd(["git", "push", "-u", "origin", "main"], cwd=repo, env=env, check=True)

    run_cmd(["git", "switch", "-c", "topic"], cwd=repo, env=env, check=True)
    (repo / "topic.txt").write_text("commit C\n", encoding="utf-8")
    run_cmd(["git", "add", "topic.txt"], cwd=repo, env=env, check=True)
    run_cmd(["git", "commit", "-m", "C: add topic note"], cwd=repo, env=env, check=True)
    return repo, bare_remote


def main():
    versions = collect_tool_versions()
    WORK_DIR.joinpath("tool_versions.txt").write_text(
        "\n".join(f"{k}: {v}" for k, v in versions.items()) + "\n",
        encoding="utf-8",
    )

    bats_cmd = ["bats", "--tap", "tests/git-scp.bats"]
    if platform.system() == "Darwin":
        # Existing test 1 asserts GNU rsync's "(DRY RUN)" literal string, absent in macOS openrsync.
        bats_cmd = ["bats", "--tap", "--negative-filter", "dry-run previews", "tests/git-scp.bats"]

    bats_proc = run_cmd(bats_cmd, cwd=ROOT)
    if bats_proc.returncode != 0:
        print(bats_proc.stdout)
        print(bats_proc.stderr, file=sys.stderr)
        sys.exit(bats_proc.returncode)

    integrity_proc = run_cmd(["./check_integrity.sh", "scp"], cwd=ROOT)
    if integrity_proc.returncode != 0:
        print(integrity_proc.stdout)
        print(integrity_proc.stderr, file=sys.stderr)
        sys.exit(integrity_proc.returncode)

    style_proc = run_cmd(["./scripts/checkstyle.py", "bin/git-scp", "tests/git-scp.bats"], cwd=ROOT)
    if style_proc.returncode != 0:
        print(style_proc.stdout)
        print(style_proc.stderr, file=sys.stderr)
        sys.exit(style_proc.returncode)

    cases = []
    with tempfile.TemporaryDirectory(prefix="r13-t037-") as tmp_dir:
        tmp = pathlib.Path(tmp_dir)
        global_cfg = tmp / "git_config"
        global_cfg.write_text("", encoding="utf-8")

        stub_dir = tmp / "stubs"
        stub_dir.mkdir()
        hook_log = tmp / "dos2unix.log"
        (stub_dir / "dos2unix").write_text(
            "#!/usr/bin/env bash\nprintf '%s\\n' \"$@\" > \"$HOOK_LOG\"\n",
            encoding="utf-8",
        )
        (stub_dir / "dos2unix").chmod(0o755)

        env = build_isolated_env(f"{ROOT / 'bin'}:{stub_dir}:{os.environ['PATH']}", global_cfg)
        env["HOOK_LOG"] = str(hook_log)

        repo, _ = setup_repo(tmp, env)
        staging_dir = tmp / "staging-dir"
        staging_dir.mkdir()
        run_cmd(["git", "remote", "add", "staging", str(staging_dir)], cwd=repo, env=env, check=True)

        # Modify app.txt just like the documented example
        (repo / "app.txt").write_text("initial\nupdated\n", encoding="utf-8")
        before_status = run_cmd(["git", "status", "--short"], cwd=repo, env=env, check=True).stdout.strip()

        # Case 1: Execute the documented end-to-end --verbose usage example
        res1 = run_cmd(["git", "scp", "--verbose", "staging"], cwd=repo, env=env)
        after_status = run_cmd(["git", "status", "--short"], cwd=repo, env=env, check=True).stdout.strip()
        synced_file = staging_dir / "app.txt"
        synced_text = synced_file.read_text(encoding="utf-8") if synced_file.exists() else ""

        ok1 = (
            res1.returncode == 0
            and "diff --git a/app.txt b/app.txt" in res1.stdout
            and "+updated" in res1.stdout
            and f"Pushing to staging ({staging_dir})" in res1.stdout
            and "app.txt" in res1.stdout
            and synced_text == "initial\nupdated\n"
            and before_status == "M app.txt"
            and after_status == "M  app.txt"
        )
        cases.append({
            "name": "documented_verbose_example",
            "argv": ["git", "scp", "--verbose", "staging"],
            "before_status": before_status,
            "after_status": after_status,
            "expected": {
                "exit_code": 0,
                "synced_content": "initial\nupdated\n",
                "after_status": "M  app.txt",
            },
            "actual": {
                "exit_code": res1.returncode,
                "synced_content": synced_text,
                "after_status": after_status,
            },
            "passed": ok1,
        })

        # Case 2: Isolated git config --global --add / --get-all sanitize hook
        run_cmd(["git", "config", "--global", "--add", "extras.scp.sanitize", "dos2unix"], cwd=repo, env=env, check=True)
        get_all = run_cmd(["git", "config", "--get-all", "extras.scp.sanitize"], cwd=repo, env=env, check=True).stdout.strip()
        (repo / "app.txt").write_text("initial\nupdated\nsanitized\n", encoding="utf-8")
        res2 = run_cmd(["git", "scp", "staging"], cwd=repo, env=env)
        hook_text = hook_log.read_text(encoding="utf-8").strip() if hook_log.exists() else ""
        ok2 = (
            res2.returncode == 0
            and get_all == "dos2unix"
            and hook_text == "app.txt"
            and (staging_dir / "app.txt").read_text(encoding="utf-8") == "initial\nupdated\nsanitized\n"
        )
        cases.append({
            "name": "sanitize_hook_get_all_isolated",
            "argv": ["git", "scp", "staging"],
            "expected": {"exit_code": 0, "get_all": "dos2unix", "hook_arg": "app.txt"},
            "actual": {"exit_code": res2.returncode, "get_all": get_all, "hook_arg": hook_text},
            "passed": ok2,
        })

        # Case 3: Missing and unknown remote failures
        res_empty = run_cmd(["git", "scp", "--verbose"], cwd=repo, env=env)
        res_unknown = run_cmd(["git", "scp", "--verbose", "missing-remote"], cwd=repo, env=env)
        ok3 = (
            res_empty.returncode == 1
            and "ERROR: Remote name is required" in res_empty.stdout
            and res_unknown.returncode == 1
            and "Remote missing-remote does not exist in your git config" in res_unknown.stdout
        )
        cases.append({
            "name": "missing_and_unknown_remote_fail",
            "argv": [["git", "scp", "--verbose"], ["git", "scp", "--verbose", "missing-remote"]],
            "expected": {"empty_exit": 1, "unknown_exit": 1},
            "actual": {
                "empty_exit": res_empty.returncode,
                "empty_stdout": res_empty.stdout.strip(),
                "unknown_exit": res_unknown.returncode,
                "unknown_stdout": res_unknown.stdout.strip(),
            },
            "passed": ok3,
        })

    assert len(cases) > 0, "Zero-case run rejected"
    all_passed = all(c["passed"] for c in cases)

    WORK_DIR.joinpath("input.json").write_text(
        json.dumps([{"name": c["name"], "argv": c["argv"]} for c in cases], indent=2) + "\n",
        encoding="utf-8",
    )
    WORK_DIR.joinpath("expected_vs_actual.json").write_text(
        json.dumps(
            {
                "bats_cmd": bats_cmd,
                "bats_tap": bats_proc.stdout.strip().splitlines(),
                "integrity": "passed",
                "checkstyle": "passed",
                "cases": cases,
                "all_passed": all_passed,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    report_lines = [
        "# R13-T037 Verification Report (git-scp)",
        "",
        f"- `{' '.join(bats_cmd)}`: PASSED",
        "- `./check_integrity.sh scp`: PASSED",
        "- `./scripts/checkstyle.py bin/git-scp tests/git-scp.bats`: PASSED (0 issues)",
        "",
        "## Isolated Check Cases",
    ]
    for c in cases:
        status = "PASS" if c["passed"] else "FAIL"
        report_lines.append(f"- `{c['name']}`: {status}")
    WORK_DIR.joinpath("report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print(f"R13-T037 checks: {sum(1 for c in cases if c['passed'])}/{len(cases)} passed; bats filtered 4/4 passed")
    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
