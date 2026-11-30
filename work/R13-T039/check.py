#!/usr/bin/env python3
"""Prove the upstream-only regression is rejected by git-local-commits."""
import json
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
EVIDENCE = pathlib.Path(__file__).resolve().parent
source = ROOT / "bin" / "git-local-commits"

def call(args, cwd, env, check=False):
    p = subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True)
    out = {"args": args, "exit_status": p.returncode, "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}
    if check and p.returncode:
        raise RuntimeError(out)
    return out

with tempfile.TemporaryDirectory(prefix="git-local-commits-") as tmp:
    root = pathlib.Path(tmp)
    repo = root / "repo"
    repo.mkdir()
    remote = root / "upstream.git"
    env = os.environ.copy()
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(root / "global-config"), "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"})
    call(["git", "init", "--initial-branch=main", str(repo)], root, env, True)
    call(["git", "init", "--bare", "--initial-branch=main", str(remote)], root, env, True)
    call(["git", "-C", str(repo), "commit", "--allow-empty", "-m", "base"], root, env, True)
    call(["git", "-C", str(repo), "remote", "add", "origin", str(remote)], root, env, True)
    call(["git", "-C", str(repo), "push", "--set-upstream", "origin", "main"], root, env, True)
    upstream = root / "upstream-work"
    call(["git", "clone", str(remote), str(upstream)], root, env, True)
    for key, value in (("user.name", "Test"), ("user.email", "test@example.invalid")):
        call(["git", "-C", str(upstream), "config", key, value], root, env, True)
    call(["git", "-C", str(upstream), "commit", "--allow-empty", "-m", "upstream-only"], root, env, True)
    call(["git", "-C", str(upstream), "push", "origin", "main"], root, env, True)
    call(["git", "-C", str(repo), "fetch", "origin"], root, env, True)
    call(["git", "-C", str(repo), "commit", "--allow-empty", "-m", "local-only"], root, env, True)

    correct = call([str(source), "--format=%s"], repo, env)
    mutant = root / "git-local-commits-mutant"
    original_text = source.read_text()
    old, new = '"@{upstream}..@"', '"@{upstream}...@"'
    assert old in original_text
    mutant.write_text(original_text.replace(old, new, 1))
    mutant.chmod(0o755)
    mutated = call([str(mutant), "--format=%s"], repo, env)

assert correct["exit_status"] == 0 and correct["stdout"] == "local-only", correct
assert mutated["exit_status"] == 0 and set(mutated["stdout"].splitlines()) == {"local-only", "upstream-only"}, mutated
report = {"correct_condition": correct, "temporary_mutant_condition": {"change": "upstream..HEAD to upstream...HEAD", "result": mutated}, "tool_versions": {"git": subprocess.check_output(["git", "--version"], text=True).strip(), "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0], "python": subprocess.check_output(["python3", "--version"], text=True, stderr=subprocess.STDOUT).strip()}}
EVIDENCE.mkdir(parents=True, exist_ok=True)
(EVIDENCE / "report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
