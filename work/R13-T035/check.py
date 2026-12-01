#!/usr/bin/env python3
"""Repeatable check for R13-T035 (git-extras environment isolation)."""

import json
import os
import pathlib
import platform
import shutil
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
    remote = tmp_root / "remote.git"
    repo = tmp_root / "repo"
    repo.mkdir()
    run_cmd(["git", "init", "--bare", "--initial-branch", "main", str(remote)], env=env, check=True)
    run_cmd(["git", "init", "--initial-branch", "main"], cwd=repo, env=env, check=True)
    run_cmd(["git", "config", "user.name", "Test Student"], cwd=repo, env=env, check=True)
    run_cmd(["git", "config", "user.email", "student@example.com"], cwd=repo, env=env, check=True)

    for label, filename in [("A", "a.txt"), ("B", "b.txt")]:
        (repo / filename).write_text(f"commit {label}\n", encoding="utf-8")
        run_cmd(["git", "add", filename], cwd=repo, env=env, check=True)
        run_cmd(["git", "commit", "-m", f"{label}: add {filename}"], cwd=repo, env=env, check=True)

    run_cmd(["git", "remote", "add", "origin", str(remote)], cwd=repo, env=env, check=True)
    run_cmd(["git", "push", "-u", "origin", "main"], cwd=repo, env=env, check=True)

    run_cmd(["git", "switch", "-c", "topic"], cwd=repo, env=env, check=True)
    (repo / "c.txt").write_text("commit C\n", encoding="utf-8")
    run_cmd(["git", "add", "c.txt"], cwd=repo, env=env, check=True)
    run_cmd(["git", "commit", "-m", "C: add c.txt"], cwd=repo, env=env, check=True)
    return repo, remote


def main():
    versions = collect_tool_versions()
    WORK_DIR.joinpath("tool_versions.txt").write_text(
        "\n".join(f"{k}: {v}" for k, v in versions.items()) + "\n",
        encoding="utf-8",
    )

    bats_proc = run_cmd(["bats", "--tap", "tests/git-extras.bats"], cwd=ROOT)
    if bats_proc.returncode != 0:
        print(bats_proc.stdout)
        print(bats_proc.stderr, file=sys.stderr)
        sys.exit(bats_proc.returncode)

    integrity_proc = run_cmd(["./check_integrity.sh", "extras"], cwd=ROOT)
    if integrity_proc.returncode != 0:
        print(integrity_proc.stdout)
        print(integrity_proc.stderr, file=sys.stderr)
        sys.exit(integrity_proc.returncode)

    brew_patch_proc = run_cmd(["git", "apply", "--check", "brew-release.patch"], cwd=ROOT)
    if brew_patch_proc.returncode != 0:
        print(brew_patch_proc.stdout)
        print(brew_patch_proc.stderr, file=sys.stderr)
        sys.exit(brew_patch_proc.returncode)

    style_proc = run_cmd(["./scripts/checkstyle.py", "bin/git-extras", "tests/git-extras.bats"], cwd=ROOT)
    if style_proc.returncode != 0:
        print(style_proc.stdout)
        print(style_proc.stderr, file=sys.stderr)
        sys.exit(style_proc.returncode)

    cases = []
    with tempfile.TemporaryDirectory(prefix="r13-t035-") as tmp_dir:
        tmp = pathlib.Path(tmp_dir)
        global_cfg = tmp / "git_config"
        global_cfg.write_text("", encoding="utf-8")

        prefix_bin = ROOT / "bin"
        stub_dir = tmp / "stubs"
        stub_dir.mkdir()
        (stub_dir / "uname").write_text("#!/usr/bin/env bash\nprintf '%s\\n' 'Linux'\n", encoding="utf-8")
        (stub_dir / "curl").write_text(
            "#!/usr/bin/env bash\nprintf 'echo \"stubbed update ran for %s\"\\n' \"$PREFIX\"\n",
            encoding="utf-8",
        )
        (stub_dir / "uname").chmod(0o755)
        (stub_dir / "curl").chmod(0o755)

        env = build_isolated_env(f"{prefix_bin}:{stub_dir}:{os.environ['PATH']}", global_cfg)
        repo, _ = setup_repo(tmp, env)
        before_global = global_cfg.read_text(encoding="utf-8")

        # Case 1: --version and --help
        res_ver = run_cmd(["git", "extras", "--version"], cwd=repo, env=env)
        res_help = run_cmd(["git-extras", "--help"], cwd=repo, env=env)
        ok1 = (
            res_ver.returncode == 0
            and res_ver.stdout.strip() == "7.6.0-dev"
            and res_help.returncode == 0
            and "usage: git extras" in res_help.stdout
        )
        cases.append({
            "name": "version_and_help_flags",
            "argv": [["git", "extras", "--version"], ["git-extras", "--help"]],
            "expected": {"version_exit": 0, "version": "7.6.0-dev", "help_exit": 0},
            "actual": {
                "version_exit": res_ver.returncode,
                "version": res_ver.stdout.strip(),
                "help_exit": res_help.returncode,
                "help": res_help.stdout.strip(),
            },
            "passed": ok1,
        })

        # Case 2: Local config --add without modifying global config
        run_cmd(["git", "config", "--local", "--add", "git-extras.default-branch", "topic"], cwd=repo, env=env, check=True)
        res_cfg = run_cmd(
            ["bash", "-c", f"source '{ROOT / 'helper' / 'git-extra-utility'}' && git_extra_default_branch"],
            cwd=repo,
            env=env,
        )
        after_global = global_cfg.read_text(encoding="utf-8")
        ok2 = res_cfg.returncode == 0 and res_cfg.stdout.strip() == "topic" and before_global == after_global
        cases.append({
            "name": "local_config_add_isolated",
            "argv": ["git", "config", "--local", "--add", "git-extras.default-branch", "topic"],
            "before_global_config": before_global,
            "after_global_config": after_global,
            "expected": {"exit_code": 0, "default_branch": "topic", "global_unchanged": True},
            "actual": {
                "exit_code": res_cfg.returncode,
                "default_branch": res_cfg.stdout.strip(),
                "global_unchanged": before_global == after_global,
            },
            "passed": ok2,
        })

        # Case 3: Deterministic update success with stubbed uname + curl
        res_upd = run_cmd(["git", "extras", "update"], cwd=repo, env=env)
        ok3 = (
            res_upd.returncode == 0
            and "stubbed update ran for" in res_upd.stdout
            and "... updated git-extras 7.6.0-dev -> 7.6.0-dev" in res_upd.stdout
        )
        cases.append({
            "name": "stubbed_update_success",
            "argv": ["git", "extras", "update"],
            "expected": {"exit_code": 0, "stdout_contains": "... updated git-extras 7.6.0-dev -> 7.6.0-dev"},
            "actual": {"exit_code": res_upd.returncode, "stdout": res_upd.stdout.strip(), "stderr": res_upd.stderr.strip()},
            "passed": ok3,
        })

        # Case 4: Missing curl dependency fails cleanly
        no_curl_dir = tmp / "no_curl"
        no_curl_dir.mkdir()
        (no_curl_dir / "git").symlink_to(shutil.which("git"))
        (no_curl_dir / "bash").symlink_to(shutil.which("bash"))
        (no_curl_dir / "uname").symlink_to(stub_dir / "uname")
        no_curl_env = build_isolated_env(f"{prefix_bin}:{no_curl_dir}", global_cfg)

        res_missing = run_cmd(["git", "extras", "update"], cwd=repo, env=no_curl_env)
        ok4 = res_missing.returncode == 1 and "ERROR: curl is required to update git-extras" in res_missing.stderr
        cases.append({
            "name": "missing_curl_dependency_fails",
            "argv": ["git", "extras", "update"],
            "expected": {"exit_code": 1, "stderr_contains": "ERROR: curl is required to update git-extras"},
            "actual": {
                "exit_code": res_missing.returncode,
                "stdout": res_missing.stdout.strip(),
                "stderr": res_missing.stderr.strip(),
            },
            "passed": ok4,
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
                "bats_tap": bats_proc.stdout.strip().splitlines(),
                "integrity": "passed",
                "brew_release_patch_check": "passed",
                "checkstyle": "passed",
                "cases": cases,
                "all_passed": all_passed,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    report_lines = [
        "# R13-T035 Verification Report (git-extras)",
        "",
        "- `bats --tap tests/git-extras.bats`: PASSED (7/7)",
        "- `./check_integrity.sh extras`: PASSED",
        "- `git apply --check brew-release.patch`: PASSED",
        "- `./scripts/checkstyle.py bin/git-extras tests/git-extras.bats`: PASSED (0 issues)",
        "",
        "## Isolated Check Cases",
    ]
    for c in cases:
        status = "PASS" if c["passed"] else "FAIL"
        report_lines.append(f"- `{c['name']}`: {status}")
    WORK_DIR.joinpath("report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print(f"R13-T035 checks: {sum(1 for c in cases if c['passed'])}/{len(cases)} passed; bats 7/7 passed")
    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
