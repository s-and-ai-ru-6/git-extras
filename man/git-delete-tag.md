git-delete-tag(1) -- Delete tags
================================

## SYNOPSIS

`git delete-tag` &lt;tagname&gt;

## DESCRIPTION

  Deletes local and remote tag named &lt;tagname&gt;.
  If a requested tag is missing locally, the command reports the tag and exits
  before attempting remote deletion. Create the tag or pass a tag that exists.
  If remote deletion fails after the local deletion, check the configured
  remote and retry with `git push &lt;remote&gt; :refs/tags/&lt;tagname&gt;`.

## OPTIONS

  &lt;tagname&gt;

  The name of the tag to delete.
  If multiple tags are provided, then they will all be deleted.

## EXAMPLES

    $ git delete-tag 0.0.1
    $ git delete-tag 0.0.1 0.0.2

## AUTHOR

Written by Tj Holowaychuk &lt;<tj@vision-media.ca>&gt;

## REPORTING BUGS

&lt;<https://github.com/tj/git-extras/issues>&gt;

## SEE ALSO

&lt;<https://github.com/tj/git-extras>&gt;
