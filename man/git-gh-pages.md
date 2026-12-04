git-gh-pages(1) -- Create the GitHub Pages branch
=================================================

## SYNOPSIS

`git gh-pages`

## DESCRIPTION

  Create the GitHub Pages branch (gh-pages) with an initial dummy index.html file.

  The command asks for your GitHub username and repository name, then runs these steps
  in order: stash your uncommitted changes, create the gh-pages branch, write an
  index.html containing "My Page", commit it, add a remote named origin pointing to
  https://github.com/USERNAME/REPOSITORY.git, and push gh-pages to it. If any step
  fails, the remaining steps are skipped. Your stashed changes stay in the stash.

  Positional arguments are ignored; the names always come from the prompts. If git cannot be found on PATH, the command prints an error and exits with
  status 127 before asking any questions.

## EXAMPLES

    $ git gh-pages
    setting up gh-pages
    -------------------
    Tell me your github account username:
    myuser
    Now, tell me your repository name:
    myrepository
    ...
    To https://github.com/myuser/myrepository.git
     * [new branch]      gh-pages -> gh-pages
    ...
    Complete
    -------------------
    You can find your last changes in the stash!
    $

## AUTHOR

Written by Jesús Espino &lt;<jespinog@gmail.com>&gt;

## REPORTING BUGS

&lt;<https://github.com/tj/git-extras/issues>&gt;

## SEE ALSO

&lt;<https://github.com/tj/git-extras>&gt;
