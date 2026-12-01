#!/usr/bin/env python3
from pathlib import Path
import shlex
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
output_dir = Path(__file__).resolve().parent
command = ["bats", "--show-output-of-passing-tests", "tests/git-release.bats"]
expected_tests = [
    "rejects extra positional arguments",
    "requires a value for options",
    "accepts the minimum tag argument",
    "preserves hook argument boundaries",
]

before = subprocess.run(
    ["git", "status", "--short"], cwd=root, text=True, capture_output=True, check=True
).stdout.strip() or "clean"
result = subprocess.run(command, cwd=root, text=True, capture_output=True)
after = subprocess.run(
    ["git", "status", "--short"], cwd=root, text=True, capture_output=True, check=True
).stdout.strip() or "clean"
report = (
    f"arguments: {shlex.join(command)}\n"
    f"exit status: {result.returncode}\n"
    f"repository state before: {before}\n"
    f"repository state after: {after}\n"
    f"stdout:\n{result.stdout}"
    f"stderr:\n{result.stderr}"
)
(output_dir / "actual.txt").write_text(report)
print(report, end="")

versions = []
for name, args in (
    ("Python", [sys.executable, "--version"]),
    ("Git", ["git", "--version"]),
    ("Bats", ["bats", "--version"]),
    ("Bash", ["bash", "--version"]),
):
    version = subprocess.run(args, text=True, capture_output=True, check=True)
    versions.append(f"{name}: {(version.stdout or version.stderr).splitlines()[0]}")
(output_dir / "tool_versions.txt").write_text("\n".join(versions) + "\n")

if result.returncode != 0 or any(test not in result.stdout for test in expected_tests):
    sys.exit(1)
