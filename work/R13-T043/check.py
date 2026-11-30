#!/usr/bin/env python3
"""Verify git-bulk hidden-path filtering with isolated repository/config state."""
import json
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
EVIDENCE = pathlib.Path(__file__).resolve().parent

def call(args, cwd, env, check=False):
    p = subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True)
    result = {"args": args, "exit_status": p.returncode, "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}
    if check and p.returncode:
        raise RuntimeError(result)
    return result

with tempfile.TemporaryDirectory(prefix="git-bulk-") as tmp:
    root = pathlib.Path(tmp)
    global_config = root / "global-config"
    env = os.environ.copy()
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(global_config), "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid", "TERM": "xterm", "PATH": f"{ROOT / 'bin'}:{os.environ['PATH']}"})
    workspace = root / "workspace"
    visible = workspace / "visible" / "repo"
    hidden = workspace / ".hidden" / "repo"
    for repo in (visible, hidden):
        repo.mkdir(parents=True)
        call(["git", "init", "--initial-branch=main"], repo, env, True)
        call(["git", "commit", "--allow-empty", "-m", "fixture"], repo, env, True)
    call(["git", "config", "--global", "user.name", "keep-this-setting"], root, env, True)
    before = {"visible_marker": call(["git", "-C", str(visible), "config", "--local", "--get", "task.marker"], root, env), "hidden_marker": call(["git", "-C", str(hidden), "config", "--local", "--get", "task.marker"], root, env), "global_user": call(["git", "config", "--global", "--get", "user.name"], root, env)}
    register = call(["git", "bulk", "--addworkspace", "test-workspace", str(workspace)], root, env)
    apply = call(["git", "bulk", "--no-follow-hidden", "-w", "test-workspace", "config", "--local", "task.marker", "changed"], root, env)
    after = {"visible_marker": call(["git", "-C", str(visible), "config", "--local", "--get", "task.marker"], root, env), "hidden_marker": call(["git", "-C", str(hidden), "config", "--local", "--get", "task.marker"], root, env), "global_user": call(["git", "config", "--global", "--get", "user.name"], root, env)}

assert register["exit_status"] == 0, register
assert apply["exit_status"] == 0, apply
assert before["visible_marker"]["exit_status"] != 0 and before["hidden_marker"]["exit_status"] != 0
assert after["visible_marker"]["stdout"] == "changed", after
assert after["hidden_marker"]["exit_status"] != 0, after
assert before["global_user"]["stdout"] == after["global_user"]["stdout"] == "keep-this-setting", (before, after)

report = {"commands": [register, apply], "state_before": {k: v["stdout"] for k, v in before.items()}, "state_after": {k: v["stdout"] for k, v in after.items()}, "tool_versions": {"git": subprocess.check_output(["git", "--version"], text=True).strip(), "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0], "python": subprocess.check_output(["python3", "--version"], text=True, stderr=subprocess.STDOUT).strip()}}
EVIDENCE.mkdir(parents=True, exist_ok=True)
(EVIDENCE / "report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
