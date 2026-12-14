---
name: git-release
description: Reusable git commit, push and GitHub Release tooling so a publish task does not cost a fresh script each time. Use when a task needs a signed-off commit, an annotated tag on an explicit commit, a branch push that is verified against the remote, or one or more gh releases with asset upload and digest checking. Triggers include "buat release", "publish release", "push tag", "upload aset ke GitHub", "tag rilis", "arsipkan rilis lama", "commit dan push", or any request to ship build artifacts to GitHub. Do not use for interactive rebase, history rewriting, or anything that needs destructive git operations.
---

# git-release

One CLI, `gitrel`, installed at `~/.local/bin/gitrel`, backed by
`~/.config/opencode/skills/git-release/scripts/gitrel.sh`. It exists because the
same boilerplate kept being rewritten, and because three specific mistakes were
made while writing it by hand.

## Why each guard exists

These are not hypothetical. All three happened in one session.

1. **A pipe swallowed the real push error.** `git push | tail -3` leaves the exit
   status with `tail`, and when the wrapper process is killed the pipe closes and
   the failure disappears. `gitrel push` redirects to a log file, prints the tail,
   and then checks the exit status. It finishes by comparing `git ls-remote` with
   the local SHA, so "push seemed fine" is never the verdict.
2. **`rm -rf .[!.]*` deleted `.git`.** That glob matches `.git` too. To empty a
   worktree keep the repository only as a tracked set, use:
   `git rm -rf .` for tracked files, then
   `find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +` for the rest.
   Never a brace or bracket glob when `.git` is inside the same directory.
3. **Orphan pushes.** A backgrounded push whose shell was killed left
   `ssh git-receive-pack` and `git pack-objects` alive against the same remote.
   `gitrel guard` refuses to start while those exist.
4. **`gh release create` invented a tag.** When the tag exists locally but not on
   the remote, gh creates it on the default branch, so the release ends up
   pointing at a commit that never built the asset. `gitrel publish` now pushes
   branch and tags first, and `gh release create` is always called with
   `--verify-tag`.

## Subcommands

```bash
gitrel guard                        # repo, remote, status, orphan pushes, gh auth, disk
gitrel commit msg.txt               # add all, commit -s -F, identity fallback
gitrel tag dmp-6.6.102-v1 <sha> "kernel 6.6.102 v1"
gitrel push origin main             # logged push, verified against the remote
gitrel release <tag> <title> <notes.md> [assets...]
gitrel publish spec.tsv --dry-run   # check the spec without tagging anything
gitrel publish spec.tsv             # tag, release, push branch, push tags
gitrel verify <tag>                 # read the release back from the API
```

`gitrel commit` passes `-s`, so the message file must not carry its own
`Signed-off-by` unless the trailer is intended twice. Keep the file to subject,
blank line, body.

When the repo has no `user.email`, set `GITREL_IDENTITY="Name <email>"`.

## The spec file

The reason this saves tokens: a release of several images becomes one small text
file instead of a bespoke shell script. Columns are tab separated:

```
dsp-6.6.87-mumba-v1	<sha>	Droidspace Mumba Parrot 6.6.87 v1	notes/v1.md	v1/droidspace.img	v1/stock.img
dmp-6.6.87-v3	<sha>	Droidspace Mumba Parrot 6.6.87 v3	notes/v3.md	v3/droidspace.img
```

Relative paths resolve against the spec's directory. Run `--dry-run` first.

## Rules that are not in the script

- **A tag must point at the tree that produced the artifact.** Tagging a release
  whose image was built from an older kernel line with a commit from the current
  line is a false record. If the artifacts came from another branch, keep that
  branch in the repo and tag from it.
- **Never archive a release that carries something the repo is not meant to
  hold.** A kernel repo declared as "container runtime only" must not receive
  images that embed a root manager, even as old history.
- **Score the assets before uploading.** Compare `sha256sum` with the digests the
  previous host published, then `gitrel verify` after upload.
- Note the exact kernel version string in the release body. `git describe` on a
  dirty tree and the released image diverge often enough to matter.
