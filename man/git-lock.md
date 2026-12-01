git-lock(1) -- Lock a file excluded from version control
========================================================

## SYNOPSIS

`git lock` &lt;filename&gt;

## DESCRIPTION

  Locks a single tracked file locally by setting the `--skip-worktree` bit in
  the Git index (`git update-index --skip-worktree <filename>`), so local
  working-tree edits are ignored by Git.

  A non-empty `<filename>` already tracked in the index is required. If
  `<filename>` is omitted or empty, `git lock` prints `filename required.` to
  stderr and exits with status `1`. If the target file is untracked or missing
  from the index, `git update-index` fails with a non-zero status. Use
  `git-locked(1)` to list locked files and `git-unlock(1)` to unlock them.

## OPTIONS

  &lt;filename&gt;

  The path of the tracked file to mark with `--skip-worktree`.

## EXAMPLES

    $ git lock config/database.yml

## AUTHOR

Written by Julio Napuri &lt;<julionc@gmail.com>&gt;

## REPORTING BUGS

&lt;<https://github.com/tj/git-extras/issues>&gt;

## SEE ALSO

&lt;<https://github.com/tj/git-extras>&gt;
