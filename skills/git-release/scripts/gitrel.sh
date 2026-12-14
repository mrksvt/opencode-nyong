#!/usr/bin/env bash
# gitrel: reusable git publish helpers that survive the failure modes this
# workspace has actually hit. Each subcommand is short on purpose; the value is
# in the guards, not in the line count.
#
#   gitrel guard                    pre-flight before touching a repo
#   gitrel commit <msgfile>         add all, commit with signoff and identity
#   gitrel tag <tag> <sha> [msg]    annotated tag at an explicit commit
#   gitrel push [remote] [branch]   push with a log file and a remote check
#   gitrel release <tag> <title> <notesfile> [assets...]
#   gitrel publish <spec.tsv>       tag + release for every spec row
#   gitrel verify <tag>             read the release back from the API
#
# Environment:
#   GITREL_IDENTITY   "Name <email>" used when the repo has no user.name set
#   GITREL_LOG_DIR    where push logs go, default /tmp/gitrel
set -euo pipefail

LOG_DIR="${GITREL_LOG_DIR:-/tmp/gitrel}"
mkdir -p "$LOG_DIR"

say() { printf '== %s\n' "$*"; }
die() { printf 'gitrel: %s\n' "$*" >&2; exit 1; }

repo_top() { git rev-parse --show-toplevel 2>/dev/null || true; }

need_repo() {
    local top
    top=$(repo_top)
    [ -n "$top" ] || die "not inside a git repository"
    printf '%s\n' "$top"
}

# Refuse the cases that have caused real damage or real data loss.
cmd_guard() {
    local top
    top=$(need_repo)
    say "repo $top"

    [ "$top" != "$HOME" ] || die "refusing to operate: toplevel is \$HOME"

    say "remote"
    git -C "$top" remote -v | sed 's/^/   /' || true

    say "branch"
    git -C "$top" branch --show-current || true

    say "status"
    git -C "$top" status --short | head -20 || true

    local orphans
    orphans=$(pgrep -af 'git push|send-pack|receive-pack' | grep -v pgrep | grep -v gitrel || true)
    if [ -n "$orphans" ]; then
        printf '%s\n' "$orphans" >&2
        die "a previous push is still running; wait or kill it before pushing again"
    fi

    command -v gh >/dev/null || say "warning: gh not installed, release subcommands will fail"
    if command -v gh >/dev/null; then
        gh auth status >/dev/null 2>&1 || say "warning: gh not authenticated"
    fi

    say "disk"
    df -h "$top" | tail -1
}

cmd_commit() {
    local msgfile=${1:?usage: gitrel commit <msgfile>}
    local top
    top=$(need_repo)
    [ -f "$msgfile" ] || die "no such message file: $msgfile"

    local -a id=()
    if ! git -C "$top" config user.email >/dev/null 2>&1; then
        [ -n "${GITREL_IDENTITY:-}" ] || die "repo has no user.email and GITREL_IDENTITY is unset"
        id=(-c "user.name=${GITREL_IDENTITY%% <*}")
        id+=(-c "user.email=$(printf '%s' "$GITREL_IDENTITY" | sed -n 's/.*<\(.*\)>.*/\1/p')")
    fi

    git -C "$top" add -A
    if git -C "$top" diff --cached --quiet; then
        say "nothing to commit"
        return 0
    fi
    git -C "$top" "${id[@]}" commit -q -s -F "$msgfile"
    git -C "$top" log --oneline -1
}

cmd_tag() {
    local tag=${1:?usage: gitrel tag <tag> <sha> [message]}
    local sha=${2:?usage: gitrel tag <tag> <sha> [message]}
    local msg=${3:-$tag}
    local top
    top=$(need_repo)
    git -C "$top" rev-parse --verify "$sha^{commit}" >/dev/null || die "no such commit: $sha"
    git -C "$top" tag -f -a "$tag" -m "$msg" "$sha"
    say "tag $tag -> $(git -C "$top" rev-parse --short "$sha")"
}

# Push without piping to tail. A pipe is what hid an earlier failure: the
# wrapper died, the pipe closed, and the real error was swallowed.
cmd_push() {
    local top branch
    top=$(need_repo)
    local remote=${1:-origin}
    branch=${2:-$(git -C "$top" branch --show-current)}
    local log rc
    log="$LOG_DIR/push-$(date +%Y%m%d-%H%M%S).log"

    say "pushing $branch to $remote (log: $log)"
    set +e
    GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o ServerAliveInterval=20}" \
        git -C "$top" push --verbose "$remote" "$branch" >"$log" 2>&1
    rc=$?
    set -e
    tail -12 "$log"
    [ "$rc" -eq 0 ] || die "push failed, see $log"

    local local_sha remote_sha
    local_sha=$(git -C "$top" rev-parse "$branch")
    remote_sha=$(git -C "$top" ls-remote "$remote" "refs/heads/$branch" | awk '{print $1}')
    [ "$local_sha" = "$remote_sha" ] ||
        die "remote $branch is $remote_sha but local is $local_sha"
    say "remote $branch matches local ${local_sha:0:10}"
}

cmd_release() {
    local tag=${1:?usage: gitrel release <tag> <title> <notesfile> [assets...]}
    local title=${2:?usage: gitrel release <tag> <title> <notesfile> [assets...]}
    local notes=${3:?usage: gitrel release <tag> <title> <notesfile> [assets...]}
    shift 3
    local top
    top=$(need_repo)
    [ -f "$notes" ] || die "no such notes file: $notes"

    local -a assets=()
    local a
    for a in "$@"; do
        [ -f "$a" ] || die "missing asset: $a"
        assets+=("$a")
    done

    if gh release view "$tag" >/dev/null 2>&1; then
        say "release $tag exists, uploading assets with --clobber"
        if [ ${#assets[@]} -gt 0 ]; then
            (cd "$top" && gh release upload "$tag" "${assets[@]}" --clobber)
        fi
        (cd "$top" && gh release edit "$tag" --title "$title" --notes-file "$notes")
    else
        # --verify-tag is not optional. Without it gh invents the tag on the
        # default branch when the tag is missing on the remote, which points the
        # release at a commit that never built the asset.
        (cd "$top" && gh release create "$tag" "${assets[@]}" \
            --verify-tag --title "$title" --notes-file "$notes")
    fi
    say "release $tag published"
}

# Spec file, one release per line, columns separated by tabs:
#   tag <TAB> sha <TAB> title <TAB> notes-file <TAB> asset [<TAB> asset ...]
# Blank lines and lines starting with # are ignored. Relative paths are resolved
# against the spec file's own directory, so a spec can sit next to its assets.
cmd_publish() {
    local spec=${1:?usage: gitrel publish <spec.tsv> [--dry-run]}
    local dry=${2:-}
    local top specdir
    top=$(need_repo)
    [ -f "$spec" ] || die "no such spec: $spec"
    specdir=$(cd "$(dirname "$spec")" && pwd)

    local -a fields tags=()
    local tag sha title notes_row
    local -a files
    local f row=0

    while IFS= read -r line <&3; do
        row=$((row + 1))
        case "$line" in ''|'#'*) continue ;; esac

        IFS=$'\t' read -r -a fields <<<"$line"
        [ ${#fields[@]} -ge 5 ] || die "spec line $row needs tag, sha, title, notes and one asset"
        tag=${fields[0]} sha=${fields[1]} title=${fields[2]} notes_row=${fields[3]}

        files=()
        for f in "${fields[@]:4}"; do
            [ -n "$f" ] || continue
            case "$f" in /*) ;; *) f="$specdir/$f" ;; esac
            [ -f "$f" ] || die "spec line $row: missing asset $f"
            files+=("$f")
        done

        case "$notes_row" in /*) ;; *) notes_row="$specdir/$notes_row" ;; esac
        [ -f "$notes_row" ] || die "spec line $row: missing notes $notes_row"

        if [ "$dry" = "--dry-run" ]; then
            say "line $row: would tag $tag at $sha with ${#files[@]} asset(s)"
            continue
        fi

        cmd_tag "$tag" "$sha" "$title"
        tags+=("$tag")
    done 3<"$spec"

    [ "$dry" = "--dry-run" ] && return 0

    # Tags have to exist on the remote before a release is created against them,
    # otherwise gh fabricates the tag on the default branch.
    cmd_push origin "$(git -C "$top" branch --show-current)"
    for tag in "${tags[@]}"; do
        git -C "$top" push origin "refs/tags/$tag:refs/tags/$tag"
        say "tag $tag pushed"
    done

    while IFS= read -r line <&3; do
        case "$line" in ''|'#'*) continue ;; esac
        IFS=$'\t' read -r -a fields <<<"$line"
        tag=${fields[0]}
        title=${fields[2]} notes_row=${fields[3]}
        case "$notes_row" in /*) ;; *) notes_row="$specdir/$notes_row" ;; esac

        files=()
        for f in "${fields[@]:4}"; do
            [ -n "$f" ] || continue
            case "$f" in /*) ;; *) f="$specdir/$f" ;; esac
            files+=("$f")
        done

        cmd_release "$tag" "$title" "$notes_row" "${files[@]}"
    done 3<"$spec"
}

# Read the release back from the API. A successful upload is not proof that the
# right bytes left, so compare the digests with the local files afterwards.
cmd_verify() {
    local tag=${1:?usage: gitrel verify <tag>}
    need_repo >/dev/null

    local json
    json=$(gh api "repos/{owner}/{repo}/releases/tags/$tag" 2>/dev/null) ||
        die "cannot read release $tag from the API"

    printf '%s' "$json" | python3 -c '
import json, sys
rel = json.load(sys.stdin)
print("tag", rel["tag_name"], "assets", len(rel["assets"]))
for a in rel["assets"]:
    print(" ", a["name"], a["size"], "bytes", a.get("digest") or "(no digest)")
'
}

case ${1:-} in
    guard)   shift; cmd_guard "$@" ;;
    commit)  shift; cmd_commit "$@" ;;
    tag)     shift; cmd_tag "$@" ;;
    push)    shift; cmd_push "$@" ;;
    release) shift; cmd_release "$@" ;;
    publish) shift; cmd_publish "$@" ;;
    verify)  shift; cmd_verify "$@" ;;
    *) awk 'NR>1 && /^#/ { sub(/^# ?/, ""); print; next } NR>1 { exit }' "$0"; exit 1 ;;
esac
