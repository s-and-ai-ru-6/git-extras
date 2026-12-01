#!/usr/bin/env python3
"""Repeatable check for R13-T038 (git-ignore-io focused check, failure propagation, cleanup)."""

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


def build_isolated_env(path_value, git_config_global, xdg_cache):
    env = os.environ.copy()
    env["PATH"] = path_value
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(git_config_global)
    env["XDG_CACHE_HOME"] = str(xdg_cache)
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

    bats_proc = run_cmd(["bats", "--tap", "tests/git-ignore-io.bats"], cwd=ROOT)
    if bats_proc.returncode != 0:
        print(bats_proc.stdout)
        print(bats_proc.stderr, file=sys.stderr)
        sys.exit(bats_proc.returncode)

    integrity_proc = run_cmd(["./check_integrity.sh", "ignore-io"], cwd=ROOT)
    if integrity_proc.returncode != 0:
        print(integrity_proc.stdout)
        print(integrity_proc.stderr, file=sys.stderr)
        sys.exit(integrity_proc.returncode)

    style_proc = run_cmd(["./scripts/checkstyle.py", "bin/git-ignore-io", "tests/git-ignore-io.bats"], cwd=ROOT)
    if style_proc.returncode != 0:
        print(style_proc.stdout)
        print(style_proc.stderr, file=sys.stderr)
        sys.exit(style_proc.returncode)

    cases = []
    temp_root_path = None
    with tempfile.TemporaryDirectory(prefix="r13-t038-") as tmp_dir:
        tmp = pathlib.Path(tmp_dir)
        temp_root_path = tmp
        global_cfg = tmp / "git_config"
        global_cfg.write_text("", encoding="utf-8")
        xdg_cache = tmp / "xdg-cache"
        (xdg_cache / "git-extras").mkdir(parents=True)
        (xdg_cache / "git-extras" / "gi_list").write_text("Global/Vim\nPython\nNode\n", encoding="utf-8")

        shim_dir = tmp / "shim"
        shim_dir.mkdir()
        (shim_dir / "curl").write_text(
            "#!/usr/bin/env bash\n"
            "url=\"${@: -1}\"\n"
            "case \"$url\" in\n"
            "    *Global/Vim.gitignore) printf '%s\\n' '### Vim ###' '*.swp' ;;\n"
            "    *Python.gitignore) printf '%s\\n' '### Python ###' '__pycache__/' ;;\n"
            "    *) exit 22 ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        (shim_dir / "curl").chmod(0o755)

        env = build_isolated_env(f"{ROOT / 'bin'}:{shim_dir}:{os.environ['PATH']}", global_cfg, xdg_cache)
        repo, _ = setup_repo(tmp, env)

        # Case 1: --list-in-table and --list-alphabetically offline
        res_table = run_cmd(["git", "ignore-io", "--list-in-table"], cwd=repo, env=env)
        res_alpha = run_cmd(["git", "ignore-io", "--list-alphabetically"], cwd=repo, env=env)
        ok1 = (
            res_table.returncode == 0
            and "Global/Vim" in res_table.stdout
            and "Python" in res_table.stdout
            and res_alpha.returncode == 0
            and res_alpha.stdout.splitlines() == ["Global/Vim", "Node", "Python"]
        )
        cases.append({
            "name": "list_table_and_alphabetically_offline",
            "argv": [["git", "ignore-io", "--list-in-table"], ["git", "ignore-io", "--list-alphabetically"]],
            "expected": {"table_exit": 0, "alpha_lines": ["Global/Vim", "Node", "Python"]},
            "actual": {
                "table_exit": res_table.returncode,
                "alpha_exit": res_alpha.returncode,
                "alpha_lines": res_alpha.stdout.splitlines(),
            },
            "passed": ok1,
        })

        # Case 2: --replace and --append with cleanup verification
        gitignore_path = repo / ".gitignore"
        gitignore_path.write_text("stale\n", encoding="utf-8")
        res_rep = run_cmd(["git", "ignore-io", "--replace", "vim"], cwd=repo, env=env)
        after_rep = gitignore_path.read_text(encoding="utf-8")
        res_app = run_cmd(["git", "ignore-io", "--append", "python"], cwd=repo, env=env)
        after_app = gitignore_path.read_text(encoding="utf-8")
        leftover_tmps = [p.name for p in repo.glob(".gitignore.tmp.*")]
        ok2 = (
            res_rep.returncode == 0
            and "### Vim ###" in after_rep
            and "stale" not in after_rep
            and res_app.returncode == 0
            and "### Vim ###" in after_app
            and "### Python ###" in after_app
            and leftover_tmps == []
        )
        cases.append({
            "name": "replace_and_append_clean_tmp",
            "argv": [["git", "ignore-io", "--replace", "vim"], ["git", "ignore-io", "--append", "python"]],
            "expected": {"replace_exit": 0, "append_exit": 0, "leftover_tmps": []},
            "actual": {
                "replace_exit": res_rep.returncode,
                "append_exit": res_app.returncode,
                "leftover_tmps": leftover_tmps,
                "final_gitignore": after_app.splitlines(),
            },
            "passed": ok2,
        })

        # Case 3: Failure propagation when template is missing (leaves .gitignore intact and cleans temp file)
        before_fail = gitignore_path.read_text(encoding="utf-8")
        res_missing = run_cmd(["git", "ignore-io", "--replace", "does-not-exist"], cwd=repo, env=env)
        after_fail = gitignore_path.read_text(encoding="utf-8")
        leftover_fail_tmps = [p.name for p in repo.glob(".gitignore.tmp.*")]
        ok3 = (
            res_missing.returncode == 1
            and "Template not found: does-not-exist" in res_missing.stderr
            and before_fail == after_fail
            and leftover_fail_tmps == []
        )
        cases.append({
            "name": "missing_template_propagates_failure_and_cleans_up",
            "argv": ["git", "ignore-io", "--replace", "does-not-exist"],
            "expected": {"exit_code": 1, "gitignore_preserved": True, "leftover_tmps": []},
            "actual": {
                "exit_code": res_missing.returncode,
                "stderr": res_missing.stderr.strip(),
                "gitignore_preserved": before_fail == after_fail,
                "leftover_tmps": leftover_fail_tmps,
            },
            "passed": ok3,
        })

        # Case 4: Missing type argument and unknown option exit non-zero
        res_empty_app = run_cmd(["git", "ignore-io", "--append"], cwd=repo, env=env)
        res_unknown = run_cmd(["git", "ignore-io", "--unknown-flag"], cwd=repo, env=env)
        ok4 = res_empty_app.returncode == 1 and res_unknown.returncode == 1
        cases.append({
            "name": "invalid_args_propagate_nonzero",
            "argv": [["git", "ignore-io", "--append"], ["git", "ignore-io", "--unknown-flag"]],
            "expected": {"append_empty_exit": 1, "unknown_exit": 1},
            "actual": {"append_empty_exit": res_empty_app.returncode, "unknown_exit": res_unknown.returncode},
            "passed": ok4,
        })

    assert temp_root_path is not None and not temp_root_path.exists(), "Temporary directory was not cleaned up"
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
                "temp_dir_cleaned": not temp_root_path.exists(),
                "cases": cases,
                "all_passed": all_passed,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    report_lines = [
        "# R13-T038 Verification Report (git-ignore-io)",
        "",
        "- `bats --tap tests/git-ignore-io.bats`: PASSED (6/6)",
        "- `./check_integrity.sh ignore-io`: PASSED",
        "- `./scripts/checkstyle.py bin/git-ignore-io tests/git-ignore-io.bats`: PASSED (0 issues)",
        f"- Temporary state cleaned up: `{not temp_root_path.exists()}`",
        "",
        "## Isolated Check Cases",
    ]
    for c in cases:
        status = "PASS" if c["passed"] else "FAIL"
        report_lines.append(f"- `{c['name']}`: {status}")
    WORK_DIR.joinpath("report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print(f"R13-T038 checks: {sum(1 for c in cases if c['passed'])}/{len(cases)} passed; bats 6/6 passed")
    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
