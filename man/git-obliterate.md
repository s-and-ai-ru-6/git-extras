git-obliterate(1) -- rewrite past commits to remove some files
===============================

## SYNOPSIS

`git obliterate` &lt;files...&gt; [-- &lt;rev-list options...&gt;]

## DESCRIPTION

Completely remove some files from the repository, including past commits and tags.
WARNING! This command will rewrite the history similar to `git rebase` (though it affects more). The rewritten history will have different object names for all the objects and will not converge with the original branch. So **avoid using it on commits that you shared**.
And it will mess up stash, so **don't have stash when you run `git obliterate`**.

At least one file path must appear before `--`; otherwise `git obliterate` prints `file required.` to stderr and exits with status `1`. Without `--`, it rewrites `--all` refs and stores backup refs under `refs/original/`.

## OPTIONS

  &lt;files...&gt;

  One or more file paths to remove from the selected commits (passed before `--`).

  -- &lt;rev-list options...&gt;

  Rev-list options indicating the range of commits affected, separated from `&lt;files...&gt;` with `--`. Run `git help rev-list` to see the acceptable options.

## EXAMPLES

  Create a repository with `.secret` in commit history, obliterate it across the repository, and verify both the output and the resulting history:

    $ git init --initial-branch main
    $ echo keep > keep.txt
    $ git add keep.txt && git commit -m "A: add keep.txt"
    $ echo secret > .secret
    $ git add .secret && git commit -m "B: add .secret"
    $ echo v2 >> keep.txt
    $ git commit -am "C: update keep.txt"
    $ git log --oneline main
    ... C: update keep.txt
    ... B: add .secret
    ... A: add keep.txt
    $ git obliterate .secret
    Rewrite ... (1/3) ...
    Rewrite ... (2/3) ...    rm '.secret'
    Rewrite ... (3/3) ...    rm '.secret'
    Ref 'refs/heads/main' was rewritten
    $ git log --oneline main
    ... C: update keep.txt
    ... A: add keep.txt
    $ git log --oneline -- .secret
    $ test ! -e .secret && echo "removed"
    removed

  Remove `.secret` only from commits on `topic` that are not on `main`:

    $ git obliterate .secret -- topic ^main

## AUTHOR

Written by &lt;<brianloveswords@gmail.com>&gt;

## REPORTING BUG

&lt;<https://github.com/tj/git-extras/issues>&gt;

## SEE ALSO

&lt;<https://github.com/tj/git-extras>&gt;
