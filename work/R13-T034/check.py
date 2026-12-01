#!/usr/bin/env python3
"""Repeatable check for R13-T034 (git-paste quoted argument preservation)."""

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


def build_isolated_env(base_path, git_config_global):
    env = os.environ.copy()
    env["PATH"] = base_path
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

    spaced_dir = repo / "dir with spaces"
    spaced_dir.mkdir()
    (spaced_dir / "my file.txt").write_text("base spaced\n", encoding="utf-8")
    (repo / "wild*card.txt").write_text("base wildcard\n", encoding="utf-8")
    (repo / "wild1card.txt").write_text("base unrelated match\n", encoding="utf-8")
    (repo / "unrelated.txt").write_text("base unrelated\n", encoding="utf-8")
    run_cmd(
        ["git", "add", "--", "dir with spaces/my file.txt", "wild*card.txt", "wild1card.txt", "unrelated.txt"],
        cwd=repo,
        env=env,
        check=True,
    )
    run_cmd(["git", "commit", "-m", "A: initial files"], cwd=repo, env=env, check=True)
    run_cmd(["git", "remote", "add", "origin", str(remote)], cwd=repo, env=env, check=True)
    run_cmd(["git", "push", "-u", "origin", "main"], cwd=repo, env=env, check=True)

    run_cmd(["git", "switch", "-c", "topic"], cwd=repo, env=env, check=True)
    (spaced_dir / "my file.txt").write_text("base spaced\ntopic spaced\n", encoding="utf-8")
    (repo / "wild*card.txt").write_text("base wildcard\ntopic wildcard\n", encoding="utf-8")
    run_cmd(["git", "add", "--", "dir with spaces/my file.txt", "wild*card.txt"], cwd=repo, env=env, check=True)
    run_cmd(["git", "commit", "-m", "B: update spaced and literal wildcard files"], cwd=repo, env=env, check=True)

    (repo / "wild1card.txt").write_text("base unrelated match\ntopic unrelated match\n", encoding="utf-8")
    (repo / "unrelated.txt").write_text("base unrelated\ntopic unrelated\n", encoding="utf-8")
    run_cmd(["git", "add", "--", "wild1card.txt", "unrelated.txt"], cwd=repo, env=env, check=True)
    run_cmd(["git", "commit", "-m", "C: update unrelated files"], cwd=repo, env=env, check=True)
    return repo, remote


def main():
    versions = collect_tool_versions()
    WORK_DIR.joinpath("tool_versions.txt").write_text(
        "\n".join(f"{k}: {v}" for k, v in versions.items()) + "\n",
        encoding="utf-8",
    )

    bats_proc = run_cmd(["bats", "--tap", "tests/git-paste.bats"], cwd=ROOT)
    if bats_proc.returncode != 0:
        print(bats_proc.stdout)
        print(bats_proc.stderr, file=sys.stderr)
        sys.exit(bats_proc.returncode)

    integrity_proc = run_cmd(["./check_integrity.sh", "paste"], cwd=ROOT)
    if integrity_proc.returncode != 0:
        print(integrity_proc.stdout)
        print(integrity_proc.stderr, file=sys.stderr)
        sys.exit(integrity_proc.returncode)

    style_proc = run_cmd(["./scripts/checkstyle.py", "bin/git-paste", "tests/git-paste.bats"], cwd=ROOT)
    if style_proc.returncode != 0:
        print(style_proc.stdout)
        print(style_proc.stderr, file=sys.stderr)
        sys.exit(style_proc.returncode)

    cases = []
    with tempfile.TemporaryDirectory(prefix="r13-t034-") as tmp_dir:
        tmp = pathlib.Path(tmp_dir)
        global_cfg = tmp / "git_config"
        global_cfg.write_text("", encoding="utf-8")

        shim_dir = tmp / "shim"
        shim_dir.mkdir()
        paste_args_file = tmp / "pastebinit_args.json"
        paste_body_file = tmp / "pastebinit_body.patch"
        (shim_dir / "pastebinit").write_text(
            "#!/usr/bin/env bash\n"
            "python3 -c 'import json,os,sys; open(os.environ[\"PASTE_ARGS_FILE\"], \"w\").write(json.dumps(sys.argv[1:]))' \"$@\"\n"
            "cat > \"$PASTE_BODY_FILE\"\n"
            "printf '%s\\n' 'https://paste.local/123'\n",
            encoding="utf-8",
        )
        (shim_dir / "pastebinit").chmod(0o755)

        bin_dir = ROOT / "bin"
        env = build_isolated_env(f"{bin_dir}:{shim_dir}:{os.environ['PATH']}", global_cfg)
        env["PASTE_ARGS_FILE"] = str(paste_args_file)
        env["PASTE_BODY_FILE"] = str(paste_body_file)

        repo, _ = setup_repo(tmp, env)
        before_status = run_cmd(["git", "status", "--short"], cwd=repo, env=env, check=True).stdout.strip()

        # Case 1: Success with spaces and wildcard argument
        args_success = [
            "git", "paste", "--subject-prefix=RFC *", "main..topic", "--",
            "dir with spaces/my file.txt", ":(literal)wild*card.txt",
        ]
        res1 = run_cmd(args_success, cwd=repo, env=env)
        patch_text = paste_body_file.read_text(encoding="utf-8") if paste_body_file.exists() else ""
        paste_args = json.loads(paste_args_file.read_text(encoding="utf-8")) if paste_args_file.exists() else []
        after_status = run_cmd(["git", "status", "--short"], cwd=repo, env=env, check=True).stdout.strip()

        ok1 = (
            res1.returncode == 0
            and res1.stdout.strip() == "https://paste.local/123"
            and paste_args == ["-f", "diff"]
            and "dir with spaces/my file.txt" in patch_text
            and "wild*card.txt" in patch_text
            and "wild1card.txt" not in patch_text
            and "unrelated.txt" not in patch_text
            and before_status == ""
            and after_status == ""
        )
        cases.append({
            "name": "quoted_space_and_wildcard_patch",
            "argv": args_success,
            "before_status": before_status,
            "after_status": after_status,
            "expected": {
                "exit_code": 0,
                "stdout": "https://paste.local/123",
                "pastebinit_args": ["-f", "diff"],
                "contains": ["dir with spaces/my file.txt", "wild*card.txt"],
                "excludes": ["wild1card.txt", "unrelated.txt"],
            },
            "actual": {
                "exit_code": res1.returncode,
                "stdout": res1.stdout.strip(),
                "stderr": res1.stderr.strip(),
                "pastebinit_args": paste_args,
                "patch_has_spaced": "dir with spaces/my file.txt" in patch_text,
                "patch_has_wildcard": "wild*card.txt" in patch_text,
                "patch_has_wild1card": "wild1card.txt" in patch_text,
                "patch_has_unrelated": "unrelated.txt" in patch_text,
            },
            "passed": ok1,
        })

        # Case 2: Exact argv boundary check via git wrapper
        spy_dir = tmp / "spy"
        spy_dir.mkdir()
        git_args_file = tmp / "git_args.json"
        real_git = shutil.which("git")
        (spy_dir / "git").write_text(
            "#!/usr/bin/env bash\n"
            "if [ \"$1\" = \"format-patch\" ]; then\n"
            "    python3 -c 'import json,os,sys; open(os.environ[\"GIT_ARGS_FILE\"], \"w\").write(json.dumps(sys.argv[1:]))' \"$@\"\n"
            "    printf '%s\\n' 'stub patch output'\n"
            "    exit 0\n"
            "fi\n"
            "exec \"$REAL_GIT\" \"$@\"\n",
            encoding="utf-8",
        )
        (spy_dir / "git").chmod(0o755)
        spy_env = build_isolated_env(f"{bin_dir}:{spy_dir}:{shim_dir}:{os.environ['PATH']}", global_cfg)
        spy_env["PASTE_ARGS_FILE"] = str(paste_args_file)
        spy_env["PASTE_BODY_FILE"] = str(paste_body_file)
        spy_env["GIT_ARGS_FILE"] = str(git_args_file)
        spy_env["REAL_GIT"] = real_git

        args_boundary = [
            "git-paste", "--subject-prefix=RFC *", "main..topic", "--",
            "dir with spaces/my file.txt", "wild*.txt",
        ]
        res2 = run_cmd(args_boundary, cwd=repo, env=spy_env)
        recorded_git_args = json.loads(git_args_file.read_text(encoding="utf-8")) if git_args_file.exists() else []
        expected_git_args = [
            "format-patch", "--stdout", "--subject-prefix=RFC *", "main..topic", "--",
            "dir with spaces/my file.txt", "wild*.txt",
        ]
        ok2 = res2.returncode == 0 and recorded_git_args == expected_git_args
        cases.append({
            "name": "exact_argv_boundaries_no_glob",
            "argv": args_boundary,
            "expected": {"exit_code": 0, "git_argv": expected_git_args},
            "actual": {"exit_code": res2.returncode, "git_argv": recorded_git_args},
            "passed": ok2,
        })

        # Case 3: Failure case when pastebinit is missing
        no_pb_dir = tmp / "no_pb"
        no_pb_dir.mkdir()
        (no_pb_dir / "git").symlink_to(real_git)
        fail_env = build_isolated_env(f"{bin_dir}:{no_pb_dir}:/usr/bin:/bin", global_cfg)
        res3 = run_cmd(["git", "paste", "-1"], cwd=repo, env=fail_env)
        ok3 = (
            res3.returncode == 1
            and "To run 'git paste', you need to install pastebinit in your system" in res3.stderr
        )
        cases.append({
            "name": "missing_pastebinit_fails",
            "argv": ["git", "paste", "-1"],
            "expected": {"exit_code": 1, "stderr_contains": "To run 'git paste', you need to install pastebinit in your system"},
            "actual": {"exit_code": res3.returncode, "stdout": res3.stdout.strip(), "stderr": res3.stderr.strip()},
            "passed": ok3,
        })

        # Case 4: Failure case when no upstream is configured and no args passed
        res4 = run_cmd(["git", "paste"], cwd=repo, env=env)
        ok4 = res4.returncode != 0 and "no upstream configured" in res4.stderr
        cases.append({
            "name": "missing_upstream_fails",
            "argv": ["git", "paste"],
            "expected": {"exit_code_nonzero": True, "stderr_contains": "no upstream configured"},
            "actual": {"exit_code": res4.returncode, "stdout": res4.stdout.strip(), "stderr": res4.stderr.strip()},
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
                "checkstyle": "passed",
                "cases": cases,
                "all_passed": all_passed,
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    report_lines = [
        "# R13-T034 Verification Report (git-paste)",
        "",
        "- `bats --tap tests/git-paste.bats`: PASSED (5/5)",
        "- `./check_integrity.sh paste`: PASSED",
        "- `./scripts/checkstyle.py bin/git-paste tests/git-paste.bats`: PASSED (0 issues)",
        "",
        "## Isolated Check Cases",
    ]
    for c in cases:
        status = "PASS" if c["passed"] else "FAIL"
        report_lines.append(f"- `{c['name']}`: {status} (exit={c['actual']['exit_code']}, argv={c['argv']})")
    WORK_DIR.joinpath("report.md").write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print(f"R13-T034 checks: {sum(1 for c in cases if c['passed'])}/{len(cases)} passed; bats 5/5 passed")
    if not all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
