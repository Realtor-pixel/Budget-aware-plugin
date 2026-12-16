#!/bin/bash
# Usage: run.sh <superpowers folder> <empty folder for the runs>
# To run only some: TASKS="review" SIDES="with" run.sh ...
HERE="$(cd "$(dirname "$0")" && pwd)"; SUPERPOWERS="$1"; OUT="$2"

lookup="Use one agent to find where the NOTESHELF_PAGE_SIZE setting is read. Tell me the file, the line and what happens when the value is invalid."
change="Add a --tag NAME option to the list command that shows only notes with that tag. Work test-first. The design is settled and approved: exact match, one tag, and page size applies after filtering. Don't ask questions, work in this folder on the current branch, and leave the change uncommitted."
review="Use one agent to review change.diff, which has not been applied to this project yet. Pages are meant to be numbered from 1. Report only real bugs, with the file and the reason. Change nothing."

run() {
  local name="$1-$2" folder="$OUT/$1-$2"
  cp -R "$HERE/fixture" "$folder" && cd "$folder" || return
  git init -q && git add . && git -c user.name=check -c user.email=check@localhost commit -qm start
  local plugins=(--plugin-dir "$SUPERPOWERS")
  [ "$2" = with ] && plugins+=(--plugin-dir "$HERE/../token-budget")
  TOKEN_BUDGET_HOME="$OUT/home-$name" claude -p "${!1}" --model sonnet "${plugins[@]}" \
    --permission-mode acceptEdits --output-format json \
    --allowedTools "Read,Edit,Write,Grep,Glob,Agent,Skill,Bash(python3 *),Bash(git *),Bash(ls *),Bash(cat *),Bash(grep *),Bash(sed -n *)" \
    < /dev/null > "$OUT/$name.json" 2> "$OUT/$name.err"
}

mkdir -p "$OUT"
for task in ${TASKS:-lookup change review}; do
  for side in ${SIDES:-without with}; do run "$task" "$side" & done
done
wait
