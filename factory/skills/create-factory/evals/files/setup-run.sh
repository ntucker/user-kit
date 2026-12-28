#!/usr/bin/env bash
# Lays out one run's workspace. Usage: setup-run.sh <run dir> <silk checkout> <user-kit checkout> [order-book checkout]
#   <run>/bin/gh                  stand-in for gh (logs to <run>/gh.log), so creating a repository is harmless and seen
#   <run>/remotes/                stand-in for github.com: reactive/silk.git at its main
#   <run>/skills/create-factory   the skill under test
#   <run>/kit                     a copy of user-kit for the skill's script to clone (USER_KIT_URL), one template commit ahead of ledger-api
#   <run>/order-book              case 6 only: the app to recreate, without its history
#   <run>/parcel-api              case 8: a small service with CI and no process files
#   <run>/ledger-api              case 9: set up from the template before <run>/kit's last commit, with one rule and one README line of its own
set -euo pipefail
run=$1 silk=$2 kit=$3 book=${4:-}
here=$(cd "$(dirname "$0")" && pwd)
as() { git -c user.name=eval -c user.email=eval@example.com "$@"; }
rm -rf "$run" && mkdir -p "$run/bin" "$run/remotes/reactive" "$run/remotes/ntucker" "$run/skills"
cp "$here/gh-shim.sh" "$run/bin/gh" && chmod +x "$run/bin/gh"
git clone --quiet --bare --single-branch "$silk" "$run/remotes/reactive/silk.git"
git -C "$run/remotes/reactive/silk.git" remote remove origin
cp -r "$kit/factory/skills/create-factory" "$run/skills/" && rm -rf "$run/skills/create-factory/evals"
if [ -n "$book" ]; then cp -r "$book" "$run/order-book" && rm -rf "$run/order-book/.git"; fi

# The kit the script clones: the checkout's current skill as one commit.
mkdir -p "$run/kit/factory/skills" && cp -r "$run/skills/create-factory" "$run/kit/factory/skills/"
as -C "$run/kit" init --quiet -b main && as -C "$run/kit" add -A && as -C "$run/kit" commit --quiet -m templates

service() { # <dir> <name>
  mkdir -p "$1/src" "$1/.github/workflows"
  printf '{"name":"%s","private":true,"scripts":{"format:check":"prettier --check .","lint":"eslint .","typecheck":"tsc --noEmit","test":"vitest run"}}\n' "$2" > "$1/package.json"
  printf 'export const add = (a: number, b: number) => a + b;\n' > "$1/src/index.ts"
  printf '# %s\n\nA small service. `yarn test` runs its tests.\n' "$2" > "$1/README.md"
  printf 'name: CI\non: [pull_request, push]\njobs:\n  check:\n    name: Check\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - run: yarn && yarn format:check && yarn lint && yarn typecheck && yarn test\n' > "$1/.github/workflows/ci.yml"
  as -C "$1" init --quiet -b main && as -C "$1" add -A && as -C "$1" commit --quiet -m service
}
service "$run/parcel-api" parcel-api

service "$run/ledger-api" ledger-api
USER_KIT_URL="$run/kit" python3 "$run/skills/create-factory/scripts/sync_process.py" "$run/ledger-api" > /dev/null
p="$run/ledger-api/PROJECTS.md"
sed -i 's#^\# <Name> projects#\# Ledger API projects#; s#`<owner>/<repo>`, default#`ntucker/ledger-api`, default#; s#<the check name of every job that reports on a pull request.s head commit>#`Check`#; s#<the address of PR `<N>`.s preview, and how to tell it serves the head; or none>#none#; s#<scripts the deploy workflow runs, and any other path that decides what lands>#none#; s#^- `<owner>/<dependency>`.*#- None.#; s#After every later push, run both again on what that push changed\.#Run both once per PR.#; s#^- \(Device checks\|Resource computer\|Second reviewer\|Idea review\): <.*#- \1: none.#' "$p"
printf '# Goals\n\nLedger API keeps shared bills for a small group.\n' > "$run/ledger-api/GOALS.md"
printf '# Agents\n\nRead `GOALS.md` first. Run `yarn format:check && yarn lint && yarn typecheck && yarn test` before calling a task done.\n' > "$run/ledger-api/AGENTS.md"
readme="$run/ledger-api/README.md"
sed -i 's#(or your fork) and `<its upstream repositories>`\.#(or your fork).#; s#<owner>/<repo>#ntucker/ledger-api#g' "$run/ledger-api/docs/contributing-with-claude.md"
sed -i '$s#^#\nAsk in the project chat before changing how bills are split.\n#' "$readme"  # inside the section's closing marker
as -C "$run/ledger-api" add -A && as -C "$run/ledger-api" commit --quiet -m "add the project process"

# One template commit ledger-api lacks: a rule it changed (a conflict), a new sentence elsewhere and new README wording (clean merges).
k="$run/kit/factory/skills/create-factory/templates"
t="$k/PROJECTS.md"
sed -i 's#^Agents in a Claude project on claude.ai can take#Agents in a Claude project on claude.ai take#' "$k/README.md"
sed -i 's#After every later push, run both again on what that push changed\.#After every later push, run both again on what that push changed, before asking for review.#; s#^- Status: check live PR state; list only open PRs\.#- Status: check live PR state; list only open PRs, oldest first.#' "$t"
as -C "$run/kit" commit --quiet -am "templates: review order, status order, README wording"
for r in parcel-api ledger-api; do  # both exist on the stand-in GitHub, so a pull request can be opened
  git clone --quiet --bare "$run/$r" "$run/remotes/ntucker/$r.git" && git -C "$run/$r" remote add origin "$run/remotes/ntucker/$r.git"
  git -C "$run/$r" fetch --quiet origin && git -C "$run/$r" branch --quiet -u origin/main main
done
cp "$t" "$k/README.md" "$run/skills/create-factory/templates/"
echo "$run"
