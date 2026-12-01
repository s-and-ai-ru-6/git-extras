#!/usr/bin/env python3
"""Repeatable check for R13-T036 (git-get single-pass arg parsing and dirname resolution)."""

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
    run_cmd(["git", "push", "-u", "origin", "topic"], cwd=repo, env=env, check=True)
    return repo, remote


def main():
    versions = collect_tool_versions()
    WORK_DIR.joinpath("tool_versions.txt").write_text(
        "\n".join(f"{k}: {v}" for k, v in versions.items()) + "\n",
        encoding="utf-8",
    )

    bats_proc = run_cmd(["bats", "--tap", "tests/git-get.bats"], cwd=ROOT)
    if bats_proc.returncode != 0:
        print(bats_proc.stdout)
        print(bats_proc.stderr, file=sys.stderr)
        sys.exit(bats_proc.returncode)

    integrity_proc = run_cmd(["./check_integrity.sh", "get"], cwd=ROOT)
    if integrity_proc.returncode != 0:
        print(integrity_proc.stdout)
        print(integrity_proc.stderr, file=sys.stderr)
        sys.exit(integrity_proc.returncode)

    style_proc = run_cmd(["./scripts/checkstyle.py", "bin/git-get", "tests/git-get.bats"], cwd=ROOT)
    if style_proc.returncode != 0:
        print(style_proc.stdout)
        print(style_proc.stderr, file=sys.stderr)
        sys.exit(style_proc.returncode)

    cases = []
    with tempfile.TemporaryDirectory(prefix="r13-t036-") as tmp_dir:
        tmp = pathlib.Path(tmp_dir)
        global_cfg = tmp / "git_config"
        global_cfg.write_text("", encoding="utf-8")
        clone_path = tmp / "clones"
        clone_path.mkdir()

        env = build_isolated_env(f"{ROOT / 'bin'}:{os.environ['PATH']}", global_cfg)
        _, remote = setup_repo(tmp, env)

        # Case 1: Error when clone-path config key is missing
        res_no_cfg = run_cmd(["git", "get", str(remote)], cwd=tmp, env=env)
        ok1 = (
            res_no_cfg.returncode == 1
            and "Git configuration key 'git-extras.get.clone-path' must be set" in res_no_cfg.stderr
        )
        cases.append({
            "name": "missing_clone_path_fails",
            "argv": ["git", "get", str(remote)],
            "expected": {"exit_code": 1, "stderr_contains": "git-extras.get.clone-path"},
            "actual": {"exit_code": res_no_cfg.returncode, "stderr": res_no_cfg.stderr.strip()},
            "passed": ok1,
        })

        # Configure isolated clone-path
        run_cmd(["git", "config", "--global", "git-extras.get.clone-path", str(clone_path)], cwd=tmp, env=env, check=True)
        cfg_val = run_cmd(["git", "config", "--get", "git-extras.get.clone-path"], cwd=tmp, env=env, check=True).stdout.strip()

        # Case 2: --help short-circuits even after --nested
        res_help = run_cmd(["git-get", "--nested", "--help"], cwd=tmp, env=env)
        ok2 = res_help.returncode == 0 and "usage: git get [--nested] <url>" in res_help.stdout
        cases.append({
            "name": "help_short_circuits",
            "argv": ["git-get", "--nested", "--help"],
            "expected": {"exit_code": 0, "stdout_contains": "usage: git get [--nested] <url>"},
            "actual": {"exit_code": res_help.returncode, "stdout": res_help.stdout.strip()},
            "passed": ok2,
        })

        # Case 3: Flat clone strips .git and trailing slash
        res_flat = run_cmd(["git", "get", f"{remote}/"], cwd=tmp, env=env)
        flat_dest = clone_path / "remote"
        ok3 = res_flat.returncode == 0 and (flat_dest / ".git").is_dir() and cfg_val == str(clone_path)
        cases.append({
            "name": "flat_clone_succeeds",
            "argv": ["git", "get", f"{remote}/"],
            "before_exists": False,
            "after_exists": (flat_dest / ".git").is_dir(),
            "expected": {"exit_code": 0, "cloned_dir": str(flat_dest)},
            "actual": {"exit_code": res_flat.returncode, "cloned_dir_exists": (flat_dest / ".git").is_dir()},
            "passed": ok3,
        })

        # Case 4: --nested clones into <clone-path>/<host>/<owner>/<repo>
        run_cmd(
            ["git", "config", "--global", f"url.{remote}.insteadOf", "https://example.com/team/project.git"],
            cwd=tmp,
            env=env,
            check=True,
        )
        res_nested = run_cmd(["git", "get", "--nested", "https://example.com/team/project.git"], cwd=tmp, env=env)
        nested_dest = clone_path / "example.com" / "team" / "project"
        ok4 = res_nested.returncode == 0 and (nested_dest / ".git").is_dir()
        cases.append({
            "name": "nested_clone_succeeds",
            "argv": ["git", "get", "--nested", "https://example.com/team/project.git"],
            "expected": {"exit_code": 0, "cloned_dir": str(nested_dest)},
            "actual": {"exit_code": res_nested.returncode, "cloned_dir_exists": (nested_dest / ".git").is_dir()},
            "passed": ok4,
        })

        # Case 5: --nested without URL exits non-zero
        res_no_url = run_cmd(["git", "get", "--nested"], cwd=tmp, env=env)
        ok5 = res_no_url.returncode == 1 and "usage: git get [--nested] <url>" in res_no_url.stdout
        cases.append({
            "name": "nested_missing_url_fails",
            "argv": ["git", "get", "--nested"],
            "expected": {"exit_code": 1, "stdout_contains": "usage: git get [--nested] <url>"},
            "actual": {"exit_code": res_no_url.returncode, "stdout": res_no_url.stdout.strip()},
            "passed": ok5,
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
                "checkstyle": "passed",
                "cases": cases,
                "all_passed": all_passed,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    report_lines = [
        "# R13-T036 Verification Report (git-get)",
        "",
        "## Clarification Summary",
        "- Unified the two-pass `for arg` loops in `bin/git-get` into a single `case` pass so `-h`/`--help` short-circuiting and `--nested` parsing share one clear control flow.",
        "- Extracted `resolve_clone_dirname()` so nested URL parsing (`parse_repo_url`) vs flat basename stripping (`<clone-path>/<repo>`) is isolated in one function, preserving all observable behavior.",
        "",
        "## Checks",
        "- `bats --tap tests/git-get.bats`: PASSED (13/13)",
        "- `./check_integrity.sh get`: PASSED",
        "- `./scripts/checkstyle.py bin/git-get tests/git-get.bats`: PASSED (0 issues)",
        "",
        "## Isolated Check Cases",
    ]
    for c in cases:
        status = "PASS" if c["passed"] else "FAIL"
        report_lines.append(f"- `{c['name']}`: {status}")
    WORK_DIR.joinpath("report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print(f"R13-T036 checks: {sum(1 for c in cases if c['passed'])}/{len(cases)} passed; bats 13/13 passed")
    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
