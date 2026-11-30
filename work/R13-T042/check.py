#!/usr/bin/env python3
"""Exercise git-locked against isolated Git state and save reproducible evidence."""
import json
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
EVIDENCE = pathlib.Path(__file__).resolve().parent
results = []

def run(args, cwd, env):
    p = subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True)
    return {"args": args, "exit_status": p.returncode, "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}

with tempfile.TemporaryDirectory(prefix="git-locked-") as tmp:
    repo = pathlib.Path(tmp) / "repo"
    repo.mkdir()
    env = os.environ.copy()
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(pathlib.Path(tmp) / "global-config"), "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid", "PATH": f"{ROOT / 'bin'}:{os.environ['PATH']}"})
    subprocess.run(["git", "init", "--initial-branch=main"], cwd=repo, env=env, check=True, capture_output=True)
    (repo / "tracked.txt").write_text("fixture\n")
    subprocess.run(["git", "add", "tracked.txt"], cwd=repo, env=env, check=True)
    subprocess.run(["git", "commit", "-m", "fixture"], cwd=repo, env=env, check=True, capture_output=True)
    results.append(run(["git", "locked"], repo, env))
    subprocess.run(["git", "update-index", "--skip-worktree", "tracked.txt"], cwd=repo, env=env, check=True)
    before = run(["git", "ls-files", "-v"], repo, env)
    results.append(run(["git", "locked"], repo, env))
    after = run(["git", "ls-files", "-v"], repo, env)
    results.append(run(["git", "locked", "tracked.txt"], repo, env))

assert results[0]["exit_status"] == 0 and results[0]["stdout"] == "", results[0]
assert results[1]["exit_status"] == 0 and results[1]["stdout"] == "tracked.txt", results[1]
assert results[2]["exit_status"] == 2 and results[2]["stderr"] == "usage: git locked", results[2]
assert "S tracked.txt" in before["stdout"] and before["stdout"] == after["stdout"], (before, after)

report = {"checks": results, "state_before_after": {"before": before["stdout"], "after": after["stdout"]}, "tool_versions": {"git": subprocess.check_output(["git", "--version"], text=True).strip(), "python": subprocess.check_output(["python3", "--version"], text=True, stderr=subprocess.STDOUT).strip()}}
EVIDENCE.mkdir(parents=True, exist_ok=True)
(EVIDENCE / "report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
