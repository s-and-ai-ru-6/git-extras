#!/usr/bin/env python3
"""Check git-pr argument boundaries with a local git-command recorder."""
import json
import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
EVIDENCE = pathlib.Path(__file__).resolve().parent
script = ROOT / "bin" / "git-pr"

with tempfile.TemporaryDirectory(prefix="git-pr-") as tmp:
    root = pathlib.Path(tmp)
    shim = root / "shim"
    shim.mkdir()
    arg_log = root / "git-args.jsonl"
    fake_git = shim / "git"
    fake_git.write_text("#!/usr/bin/env python3\nimport json,os,sys\nwith open(os.environ['GIT_ARGS_FILE'], 'a') as f: f.write(json.dumps(sys.argv[1:]) + chr(10))\n")
    fake_git.chmod(0o755)
    env = os.environ.copy()
    env.update({"GIT_ARGS_FILE": str(arg_log), "PATH": f"{shim}:{os.environ['PATH']}"})
    url = "https://github.com/course work/repo*/pull/42"
    p = subprocess.run([str(script), url], env=env, text=True, capture_output=True)
    calls = [json.loads(line) for line in arg_log.read_text().splitlines()]
    invalid_url = "https://github.com/course work/repo*"
    invalid = subprocess.run([str(script), invalid_url], env={**env, "GIT_ARGS_FILE": str(root / "invalid.jsonl")}, text=True, capture_output=True)

expected_fetch = ["fetch", "-fu", "https://github.com/course work/repo*.git", "refs/pull/42/head:pr/42"]
assert p.returncode == 0, {"args": [str(script), url], "exit_status": p.returncode, "stdout": p.stdout, "stderr": p.stderr}
assert calls[0] == expected_fetch, calls
assert calls[1] == ["checkout", "pr/42"], calls
assert invalid.returncode != 0 and "doesn't match the pr id pattern" in invalid.stdout, invalid
assert not (root / "invalid.jsonl").exists()

report = {"valid_invocation": {"args": [str(script), url], "exit_status": p.returncode, "git_calls": calls}, "invalid_invocation": {"args": [str(script), invalid_url], "exit_status": invalid.returncode, "stdout": invalid.stdout.strip()}, "expected_fetch_arguments": expected_fetch, "tool_versions": {"git": subprocess.check_output(["git", "--version"], text=True).strip(), "bash": subprocess.check_output(["bash", "--version"], text=True).splitlines()[0], "python": subprocess.check_output(["python3", "--version"], text=True, stderr=subprocess.STDOUT).strip()}}
EVIDENCE.mkdir(parents=True, exist_ok=True)
(EVIDENCE / "report.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
