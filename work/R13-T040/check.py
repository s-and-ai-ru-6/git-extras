#!/usr/bin/env python3
"""Verify missing-tag diagnostics and a corrected local-bare-remote run."""
import json
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
EVIDENCE = pathlib.Path(__file__).resolve().parent

def call(args, cwd, env, check=False):
    p = subprocess.run(args, cwd=cwd, env=env, text=True, capture_output=True)
    out = {"args": args, "exit_status": p.returncode, "stdout": p.stdout.strip(), "stderr": p.stderr.strip()}
    if check and p.returncode:
        raise RuntimeError(out)
    return out

with tempfile.TemporaryDirectory(prefix="git-delete-tag-") as tmp:
    root = pathlib.Path(tmp)
    repo = root / "repo"
    remote = root / "remote.git"
    repo.mkdir()
    env = os.environ.copy()
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(root / "global-config"), "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid", "PATH": f"{ROOT / 'bin'}:{os.environ['PATH']}"})
    call(["git", "init", "--initial-branch=main", str(repo)], root, env, True)
    call(["git", "commit", "--allow-empty", "-m", "base"], repo, env, True)
    call(["git", "init", "--bare", "--initial-branch=main", str(remote)], root, env, True)
    call(["git", "remote", "add", "origin", str(remote)], repo, env, True)
    call(["git", "push", "--set-upstream", "origin", "main"], repo, env, True)
    missing_before = {"local_tags": call(["git", "tag", "--list"], repo, env), "remote_tags": call(["git", "ls-remote", "--refs", "origin", "refs/tags/missing-tag"], repo, env)}
    failed = call(["git", "delete-tag", "missing-tag"], repo, env)
    missing_after = {"local_tags": call(["git", "tag", "--list"], repo, env), "remote_tags": call(["git", "ls-remote", "--refs", "origin", "refs/tags/missing-tag"], repo, env)}
    call(["git", "tag", "v1"], repo, env, True)
    call(["git", "push", "origin", "v1"], repo, env, True)
    successful = call(["git", "delete-tag", "v1"], repo, env)
    success_after = {"local_tags": call(["git", "tag", "--list"], repo, env), "remote_tags": call(["git", "ls-remote", "--refs", "origin", "refs/tags/v1"], repo, env)}

expected = "error: local tag 'missing-tag' does not exist; create it or pass an existing tag."
assert failed["exit_status"] == 1 and expected in failed["stderr"], failed
assert missing_before == missing_after, (missing_before, missing_after)
assert successful["exit_status"] == 0, successful
assert success_after["local_tags"]["stdout"] == "" and success_after["remote_tags"]["stdout"] == "", success_after
report = {"failed_invocation": failed, "state_before_failure": {k: v["stdout"] for k, v in missing_before.items()}, "state_after_failure": {k: v["stdout"] for k, v in missing_after.items()}, "corrected_invocation": successful, "state_after_corrected_invocation": {k: v["stdout"] for k, v in success_after.items()}, "tool_versions": {"git": subprocess.check_output(["git", "--version"], text=True).strip(), "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0], "python": subprocess.check_output(["python3", "--version"], text=True, stderr=subprocess.STDOUT).strip()}}
EVIDENCE.mkdir(parents=True, exist_ok=True)
(EVIDENCE / "report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
