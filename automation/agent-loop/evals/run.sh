#!/usr/bin/env bash
# Run every eval task (evals/<task>/brief.md + check.sh) against pi's current
# default model, each in a fresh worktree. Run inside the supervisor container.
# Usage: evals/run.sh [task ...]   (default: all tasks)
set -euo pipefail
IFS=$'\n\t'

# CONFIG
REPO_DIR="${REPO_DIR:?set REPO_DIR to the repo clone path}"
WORKTREES_DIR="${WORKTREES_DIR:-/srv/agent/worktrees}"
EVAL_LOG_DIR="${EVAL_LOG_DIR:-/home/agent/eval-logs}"
EVAL_BASE="${EVAL_BASE:-main}"
KEEP_WORKTREES="${KEEP_WORKTREES:-0}"

EVALS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$EVAL_LOG_DIR/$STAMP.log"
mkdir -p "$EVAL_LOG_DIR" "$WORKTREES_DIR"

if [[ $# -gt 0 ]]; then
  tasks=("$@")
else
  mapfile -t tasks < <(find "$EVALS_DIR" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort)
fi

pass=0
total=0
times=()
for task in "${tasks[@]}"; do
  dir="$EVALS_DIR/$task"
  [[ -f "$dir/brief.md" && -x "$dir/check.sh" ]] || { echo "skip $task: needs brief.md and executable check.sh" | tee -a "$LOG"; continue; }
  total=$((total + 1))
  wt="$WORKTREES_DIR/eval-$task-$STAMP"
  branch="eval/$task-$STAMP"
  git -C "$REPO_DIR" worktree add -q "$wt" -b "$branch" "$EVAL_BASE"

  start=$SECONDS
  (cd "$wt" && pi -p "$(cat "$dir/brief.md")") >>"$LOG" 2>&1 || echo "pi exited non-zero" >>"$LOG"
  elapsed=$((SECONDS - start))
  times+=("$elapsed")

  if (cd "$wt" && "$dir/check.sh") >>"$LOG" 2>&1; then
    result=PASS; pass=$((pass + 1))
  else
    result=FAIL
  fi
  echo "$task $result ${elapsed}s" | tee -a "$LOG"

  if [[ "$KEEP_WORKTREES" != 1 ]]; then
    git -C "$REPO_DIR" worktree remove --force "$wt"
    git -C "$REPO_DIR" branch -q -D "$branch"
  fi
done

[[ $total -gt 0 ]] || { echo "no tasks run"; exit 1; }
median="$(printf '%s\n' "${times[@]}" | sort -n | awk '{a[NR]=$1} END {print (NR%2 ? a[(NR+1)/2] : int((a[NR/2]+a[NR/2+1])/2))}')"
echo "Log: $LOG"
echo "Row for results.md (fill in model and context):"
echo "| $(date +%F) | <studio-model-id> | <context / kv cache> | $pass/$total | ${median}s |  |"
