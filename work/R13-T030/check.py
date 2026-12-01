#!/usr/bin/env python3
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
output_dir = Path(__file__).resolve().parent
command = ["bats", "--show-output-of-passing-tests", "tests/git-merge-into.bats"]
expected_test = "merging with only untracked files leaves an older stash alone"


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, text=True, capture_output=True, check=True
    ).stdout.strip()


def fixture(repo):
    repo.mkdir()
    git(repo, "init", "--initial-branch", "main")
    git(repo, "config", "user.name", "Test User")
    git(repo, "config", "user.email", "test@example.test")
    (repo / "tracked").write_text("base\n")
    git(repo, "add", "tracked")
    git(repo, "commit", "-m", "initial")
    git(repo, "branch", "dest")
    (repo / "tracked").write_text("base\nolder work\n")
    git(repo, "stash")
    (repo / "untracked").write_text("new\n")
    return git(repo, "stash", "list")


before = subprocess.run(
    ["git", "status", "--short"], cwd=root, text=True, capture_output=True, check=True
).stdout.strip() or "clean"
suite = subprocess.run(command, cwd=root, text=True, capture_output=True)
report = [
    f"arguments: {shlex.join(command)}",
    f"Bats exit status: {suite.returncode}",
    f"Bats output:\n{suite.stdout}{suite.stderr}",
]
if suite.returncode != 0 or expected_test not in suite.stdout:
    (output_dir / "actual.txt").write_text("\n".join(report) + "\n")
    print("\n".join(report))
    sys.exit(1)

with tempfile.TemporaryDirectory(prefix="merge-into-regression-") as temp:
    actual_repo = Path(temp) / "actual"
    expected_stash = fixture(actual_repo)
    actual = subprocess.run(
        [str(root / "bin/git-merge-into"), "dest"],
        cwd=actual_repo,
        text=True,
        capture_output=True,
    )
    actual_stash = git(actual_repo, "stash", "list")
    if actual.returncode != 0 or actual_stash != expected_stash:
        raise SystemExit("Current implementation did not preserve the older stash")
    if (actual_repo / "untracked").read_text() != "new\n":
        raise SystemExit("Current implementation changed the untracked file")

    mutant_repo = Path(temp) / "mutant"
    mutant_stash = fixture(mutant_repo)
    source = (root / "bin/git-merge-into").read_text()
    original_condition = "git status --porcelain --untracked-files=no"
    if source.count(original_condition) != 1:
        raise SystemExit("Expected merge-into condition was not found exactly once")
    mutant = source.replace(original_condition, "git status --porcelain")
    mutant_path = Path(temp) / "git-merge-into-mutant"
    mutant_path.write_text(mutant)
    mutant_path.chmod(0o755)
    mutation = subprocess.run(
        [str(mutant_path), "dest"],
        cwd=mutant_repo,
        text=True,
        capture_output=True,
    )
    mutation_stash_after = git(mutant_repo, "stash", "list")
    if mutation.returncode != 0 or mutation_stash_after == mutant_stash:
        raise SystemExit("Regression did not reject the untracked-files condition mutant")

    report.extend(
        [
            "actual state:",
            f"stash before: {expected_stash}",
            f"stash after: {actual_stash}",
            f"untracked file after: {(actual_repo / 'untracked').read_text().strip()}",
            "mutant state:",
            f"stash before: {mutant_stash}",
            f"stash after: {mutation_stash_after}",
            f"mutant exit status: {mutation.returncode}",
        ]
    )

after = subprocess.run(
    ["git", "status", "--short"], cwd=root, text=True, capture_output=True, check=True
).stdout.strip() or "clean"
report.extend([f"repository state before: {before}", f"repository state after: {after}"])
actual_report = "\n".join(report) + "\n"
(output_dir / "actual.txt").write_text(actual_report)
print(actual_report, end="")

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
