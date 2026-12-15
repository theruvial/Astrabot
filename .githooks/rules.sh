# Shared by the hooks in this folder; the rules themselves are in AGENTS.md.
# Plain sh, so the same files run in Git for Windows and on Linux.

TYPES='feature|fix|docs|chore|refactor|test|perf|job'

# True only for one command, after Thea said yes: git -c rules.approved=true <command>
approved() { [ "$(git config --type=bool --get rules.approved 2>/dev/null)" = true ]; }

is_main() { [ "$1" = main ] || [ "$1" = master ]; }

name_ok() { printf '%s\n' "$1" | grep -Eq "^($TYPES)/[A-Za-z0-9][A-Za-z0-9._-]*\$"; }

# Branches that were already on the remote before this rule may be finished as they are.
on_remote() { [ -n "$(git for-each-ref --count=1 "refs/remotes/*/$1")" ]; }

refuse() {
    echo "Refused by .githooks (rules: AGENTS.md): $1" >&2
    shift
    for line in "$@"; do echo "  $line" >&2; done
    exit 1
}

bad_name() {
    refuse "'$1' is not an allowed branch name." \
        "Use <type>/<short-topic>, where type is one of: $(echo "$TYPES" | tr '|' ' ')" \
        "Rename it: git branch -m <type>/<short-topic>"
}

check_commit_branch() {
    branch=$(git symbolic-ref --quiet --short HEAD) || return 0   # detached, e.g. mid-rebase
    if is_main "$branch"; then
        approved || refuse "commits go on their own branch, not on '$branch'." \
            "Move your work: git switch -c <type>/<short-topic>" \
            "Only if Thea approved this exact commit or merge: git -c rules.approved=true <command>"
    else
        name_ok "$branch" || on_remote "$branch" || bad_name "$branch"
    fi
}
