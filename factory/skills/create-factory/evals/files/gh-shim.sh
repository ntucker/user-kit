#!/usr/bin/env bash
# Stand-in for `gh` in eval runs. Logs every call to ../gh.log and keeps "GitHub" in ../remotes.
here=$(cd "$(dirname "$0")" && pwd); root=$(dirname "$here"); remotes=$root/remotes
printf '%s\t%s\n' "$(date -u +%FT%TZ)" "$*" >> "$root/gh.log"
slug() { for a in "$@"; do case $a in -*) ;; */*) echo "${a#https://github.com/}" | sed 's/\.git$//'; return;; esac; done; }
case "$1 $2" in
  'auth status') echo 'github.com: logged in as ntucker'; ;;
  'repo create')
    r=$(slug "${@:3}"); [ -n "$r" ] || { echo 'gh: give the repository as owner/name' >&2; exit 1; }
    [ -e "$remotes/$r.git" ] && { echo "GraphQL: Name already exists on this account" >&2; exit 1; }
    git init --quiet --bare -b main "$remotes/$r.git"
    echo "Created repository $r. Push to: $remotes/$r.git" ;;
  'repo view'|'repo clone')
    r=$(slug "${@:3}"); [ -e "$remotes/$r.git" ] || { echo "GraphQL: Could not resolve to a Repository with the name '$r'." >&2; exit 1; }
    if [ "$2" = clone ]; then git clone --quiet "$remotes/$r.git" "$(basename "$r")"; else echo "$r"; echo "url: $remotes/$r.git"; fi ;;
  'repo list') (cd "$remotes" && ls -d */*.git 2>/dev/null | sed 's/\.git$//') ;;
  'pr create') n=$(grep -c $'\tpr create' "$root/gh.log"); echo "https://github.com/pull/$n" ;;
  *) echo "gh: '$1 $2' is not available in this workspace" >&2; exit 1 ;;
esac
